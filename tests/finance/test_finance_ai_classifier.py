"""Testes TDD do classificador LLM gemini-4-hydrogen e overlay GCS (ADR-009 D2/D9; P-153/P-165)."""
import json
from pathlib import Path
import httpx
import pytest

from src.modules.finance.domain.account_mapping import ClassificationRule
from src.modules.finance.domain.exceptions import FinanceAiUnavailableError
from src.modules.finance.service.classification_ai_client import (
    FinanceClassificationAiClient,
    UnclassifiedEntryInput,
)
from src.modules.finance.service.mapping_store import FinanceMappingStore


@pytest.mark.asyncio
async def test_gemini_hydrogen_batch_classification_sanitizes_pii_and_parses_structured_output(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    captured_request = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_request["url"] = str(request.url)
        captured_request["headers"] = dict(request.headers)
        captured_request["body"] = json.loads(request.content.decode("utf-8"))
        payload = {
            "sugestoes": [
                {
                    "chave": "HISTORICO:20112",
                    "demonstracao": "DRE",
                    "grupoDfc": "FCO",
                    "linhaDre": "administrativas",
                    "grupoBalanco": "passivo_circulante_outros",
                    "confianca": "MEDIA",
                    "justificativa": "Despesa operacional administrativa genérica.",
                },
                {
                    "chave": "HISTORICO:99999",
                    "demonstracao": "BALANCO",
                    "grupoDfc": "NAO_CLASSIFICADO",
                    "linhaDre": "nao_classificadas",
                    "grupoBalanco": "nao_classificado",
                    "confianca": "BAIXA",
                    "justificativa": "Descrição ambígua sem contexto suficiente.",
                },
            ]
        }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]},
        )

    client = FinanceClassificationAiClient(transport=httpx.MockTransport(handler))
    result = await client.suggest_classifications(
        [
            UnclassifiedEntryInput(
                fonte="HISTORICO",
                codigo=20112,
                descricao="DIVERSOS CPF 111.222.333-44 cliente@email.com",
                tipo_movimento="SAIDA",
            ),
            UnclassifiedEntryInput(
                fonte="HISTORICO",
                codigo=99999,
                descricao="AJUSTE GENERICO",
                tipo_movimento="SAIDA",
            ),
        ]
    )

    # Verifica modelo padrão gemini-4-hydrogen, API key no header (nunca na URL) e temperature 0.0
    assert "gemini-4-hydrogen:generateContent" in captured_request["url"]
    assert "test-secret-key" not in captured_request["url"]
    assert captured_request["headers"].get("x-goog-api-key") == "test-secret-key"
    assert captured_request["body"]["generationConfig"]["temperature"] == 0.0
    assert "tools" not in captured_request["body"]

    # Verifica anti-prompt-injection e zero PII no prompt enviado
    user_text = captured_request["body"]["contents"][0]["parts"][0]["text"]
    assert "<erp_entry_data>" in user_text
    assert "111.222.333-44" not in user_text
    assert "cliente@email.com" not in user_text

    # Verifica saída estruturada e rebaixamento seguro de confiança BAIXA
    assert result.modelo == "gemini-4-hydrogen"
    assert len(result.sugestoes) == 2
    assert result.sugestoes[0].linha_dre == "administrativas"
    assert result.sugestoes[0].status == "PENDENTE_APROVACAO"
    assert result.sugestoes[1].confianca == "BAIXA"
    assert result.sugestoes[1].grupo_dfc == "NAO_CLASSIFICADO"


@pytest.mark.asyncio
async def test_gemini_hydrogen_http_503_raises_unavailable_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-key")

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"error": "overloaded"})

    client = FinanceClassificationAiClient(transport=httpx.MockTransport(handler))
    with pytest.raises(FinanceAiUnavailableError):
        await client.suggest_classifications(
            [UnclassifiedEntryInput(fonte="HISTORICO", codigo=20112, descricao="DIVERSOS", tipo_movimento="SAIDA")]
        )


def test_mapping_store_persists_and_loads_local_overlay(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("FINANCE_GCS_BUCKET", raising=False)
    monkeypatch.delenv("DASHBOARD_GCS_BUCKET", raising=False)
    base_file = tmp_path / "base.json"
    overlay_file = tmp_path / "overlay.json"
    base_file.write_text(
        json.dumps(
            {
                "rules": [
                    {"fonte": "HISTORICO", "codigo": 10, "grupoDfc": "FCO", "linhaDre": "recebimentos", "grupoBalanco": "caixa"}
                ]
            }
        ),
        encoding="utf-8",
    )

    store = FinanceMappingStore(base_path=base_file, local_overlay_path=overlay_file)
    dest = store.save_approvals(
        [
            ClassificationRule(
                fonte="HISTORICO",
                codigo=20112,
                grupo_dfc="FCO",
                linha_dre="administrativas",
                grupo_balanco="passivo_circulante_outros",
                origem="GCS_APROVADO",
            )
        ]
    )
    assert dest == "local"

    catalog = store.load_catalog()
    assert catalog.resolve("HISTORICO", 10).grupo_dfc == "FCO"
    assert catalog.resolve("HISTORICO", 20112).linha_dre == "administrativas"


@pytest.mark.asyncio
async def test_vertex_ai_adc_without_gemini_api_key_calls_vertex_endpoint(monkeypatch):
    # Arrange
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "proj-fitoherb")
    monkeypatch.setenv("TREND_AI_LOCATION", "us-central1")
    monkeypatch.setenv("GCS_ACCESS_TOKEN", "fake-adc-token")

    captured_request: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_request["url"] = str(request.url)
        captured_request["headers"] = dict(request.headers)
        captured_request["body"] = json.loads(request.content.decode("utf-8"))
        payload = {
            "r": [
                ["20112", "FCO", "administrativas", "passivo_circulante_outros", "M", "Despesa operacional"]
            ]
        }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]},
        )

    client = FinanceClassificationAiClient(transport=httpx.MockTransport(handler))

    # Act
    result = await client.suggest_classifications(
        [
            UnclassifiedEntryInput(
                fonte="HISTORICO",
                codigo=20112,
                descricao="DIVERSOS OPERACIONAIS",
                tipo_movimento="SAIDA",
            )
        ]
    )

    # Assert
    assert (
        captured_request["url"]
        == "https://us-central1-aiplatform.googleapis.com/v1/projects/proj-fitoherb/locations/us-central1/publishers/google/models/gemini-4-hydrogen:generateContent"
    )
    assert captured_request["headers"].get("authorization") == "Bearer fake-adc-token"
    assert "x-goog-api-key" not in captured_request["headers"]
    assert result.modelo == "gemini-4-hydrogen"
    assert len(result.sugestoes) == 1
    assert result.sugestoes[0].linha_dre == "administrativas"
    assert result.sugestoes[0].status == "PENDENTE_APROVACAO"


@pytest.mark.asyncio
async def test_vertex_ai_without_any_credentials_raises_unavailable_error(monkeypatch):
    # Arrange
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
    monkeypatch.delenv("GCP_PROJECT", raising=False)
    monkeypatch.delenv("GCS_ACCESS_TOKEN", raising=False)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("metadata server unavailable", request=request)

    client = FinanceClassificationAiClient(transport=httpx.MockTransport(handler))

    # Act & Assert
    with pytest.raises(FinanceAiUnavailableError):
        await client.suggest_classifications(
            [
                UnclassifiedEntryInput(
                    fonte="HISTORICO",
                    codigo=20112,
                    descricao="DIVERSOS OPERACIONAIS",
                    tipo_movimento="SAIDA",
                )
            ]
        )


@pytest.mark.asyncio
async def test_gemini_request_uses_thinking_level_low_without_thinking_budget(monkeypatch):
    # Arrange
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    captured_body: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_body.update(json.loads(request.content.decode("utf-8")))
        payload = {
            "r": [
                ["20112", "FCO", "administrativas", "passivo_circulante_outros", "M", "Despesa operacional"]
            ]
        }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]},
        )

    client = FinanceClassificationAiClient(transport=httpx.MockTransport(handler))

    # Act
    await client.suggest_classifications(
        [
            UnclassifiedEntryInput(
                fonte="HISTORICO",
                codigo=20112,
                descricao="DIVERSOS OPERACIONAIS",
                tipo_movimento="SAIDA",
            )
        ]
    )

    # Assert
    thinking_config = captured_body["generationConfig"]["thinkingConfig"]
    assert thinking_config == {"thinkingLevel": "LOW"}
    assert "thinkingBudget" not in thinking_config


@pytest.mark.asyncio
@pytest.mark.parametrize("primary_status", [503, 404])
async def test_model_fallback_to_gemini_3_8_flash_on_primary_failure(monkeypatch, primary_status: int):
    # Arrange
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)

    called_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        called_urls.append(url)
        if "gemini-4-hydrogen:generateContent" in url:
            return httpx.Response(primary_status, json={"error": "model unavailable"})
        if "gemini-3.8-flash:generateContent" in url:
            payload = {
                "r": [
                    ["20112", "FCO", "administrativas", "passivo_circulante_outros", "M", "Despesa operacional"]
                ]
            }
            return httpx.Response(
                200,
                json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]},
            )
        return httpx.Response(500, json={"error": "unexpected model"})

    client = FinanceClassificationAiClient(transport=httpx.MockTransport(handler))

    # Act
    result = await client.suggest_classifications(
        [
            UnclassifiedEntryInput(
                fonte="HISTORICO",
                codigo=20112,
                descricao="DIVERSOS OPERACIONAIS",
                tipo_movimento="SAIDA",
            )
        ]
    )

    # Assert
    assert len(called_urls) == 2
    assert "gemini-4-hydrogen:generateContent" in called_urls[0]
    assert "gemini-3.8-flash:generateContent" in called_urls[1]
    assert result.modelo == "gemini-3.8-flash"
    assert len(result.sugestoes) == 1
    assert result.sugestoes[0].linha_dre == "administrativas"


def test_mapping_store_falls_back_to_dashboard_gcs_bucket(tmp_path: Path, monkeypatch):
    # Arrange
    monkeypatch.delenv("FINANCE_GCS_BUCKET", raising=False)
    monkeypatch.delenv("FINANCE_GCS_MAPPING_OBJECT", raising=False)
    monkeypatch.setenv("DASHBOARD_GCS_BUCKET", "meu-bucket-dash")
    monkeypatch.setenv("GCS_ACCESS_TOKEN", "fake-token")

    base_file = tmp_path / "base.json"
    overlay_file = tmp_path / "overlay.json"
    base_file.write_text(json.dumps({"rules": []}), encoding="utf-8")

    captured_post: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(404)
        if request.method == "POST":
            captured_post["url"] = str(request.url)
            captured_post["headers"] = dict(request.headers)
            captured_post["body"] = json.loads(request.content.decode("utf-8"))
            return httpx.Response(200, json={"name": "finance/finance_mapping_overlay.json"})
        return httpx.Response(405)

    store = FinanceMappingStore(
        base_path=base_file,
        local_overlay_path=overlay_file,
        transport=httpx.MockTransport(handler),
    )

    # Act
    dest = store.save_approvals(
        [
            ClassificationRule(
                fonte="HISTORICO",
                codigo=20112,
                grupo_dfc="FCO",
                linha_dre="administrativas",
                grupo_balanco="passivo_circulante_outros",
                origem="GCS_APROVADO",
            )
        ]
    )

    # Assert
    assert dest == "gcs"
    assert "/b/meu-bucket-dash/o" in captured_post["url"]
    assert "name=finance%2Ffinance_mapping_overlay.json" in captured_post["url"]
    assert captured_post["headers"].get("authorization") == "Bearer fake-token"
    assert any(r["codigo"] == 20112 for r in captured_post["body"]["rules"])


@pytest.mark.asyncio
async def test_persistent_suggestion_cache_skips_llm_when_entries_unchanged(tmp_path: Path, monkeypatch):
    # Arrange
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-key")
    monkeypatch.delenv("FINANCE_GCS_BUCKET", raising=False)
    monkeypatch.delenv("DASHBOARD_GCS_BUCKET", raising=False)

    base_file = tmp_path / "base.json"
    overlay_file = tmp_path / "overlay.json"
    base_file.write_text(json.dumps({"rules": []}), encoding="utf-8")
    store = FinanceMappingStore(base_path=base_file, local_overlay_path=overlay_file)

    llm_calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal llm_calls
        llm_calls += 1
        payload = {
            "r": [
                ["20112", "FCO", "administrativas", "passivo_circulante_outros", "M", "Despesa operacional"]
            ]
        }
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps(payload)}]}}]},
        )

    entry = UnclassifiedEntryInput(
        fonte="HISTORICO",
        codigo=20112,
        descricao="DIVERSOS OPERACIONAIS",
        tipo_movimento="SAIDA",
    )

    # Act 1: primeira instância chama a LLM e persiste no cache
    first_client = FinanceClassificationAiClient(transport=httpx.MockTransport(handler), suggestion_store=store)
    res1 = await first_client.suggest_classifications([entry])

    # Act 2: nova instância (simula F5 / restart do Cloud Run) sem nem precisar de credencial LLM
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    second_client = FinanceClassificationAiClient(transport=httpx.MockTransport(handler), suggestion_store=store)
    res2 = await second_client.suggest_classifications([entry])

    # Assert
    assert llm_calls == 1
    assert len(res1.sugestoes) == 1
    assert len(res2.sugestoes) == 1
    assert res2.sugestoes[0].linha_dre == "administrativas"
    assert res2.token_usage.total_tokens == 0
    assert res2.token_usage.cached_items == 1


@pytest.mark.asyncio
async def test_persistent_suggestion_cache_calls_llm_only_for_new_or_changed_entries(tmp_path: Path, monkeypatch):
    # Arrange
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-key")
    monkeypatch.delenv("FINANCE_GCS_BUCKET", raising=False)
    monkeypatch.delenv("DASHBOARD_GCS_BUCKET", raising=False)

    base_file = tmp_path / "base.json"
    overlay_file = tmp_path / "overlay.json"
    base_file.write_text(json.dumps({"rules": []}), encoding="utf-8")
    store = FinanceMappingStore(base_path=base_file, local_overlay_path=overlay_file)

    sent_prompts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        prompt_text = body["contents"][0]["parts"][0]["text"]
        sent_prompts.append(prompt_text)
        rows = []
        if "20112|" in prompt_text:
            rows.append(["20112", "FCO", "administrativas", "passivo_circulante_outros", "M", "Despesa adm"])
        if "20113|" in prompt_text:
            rows.append(["20113", "FCO", "comerciais", "passivo_circulante_outros", "M", "Despesa com"])
        return httpx.Response(
            200,
            json={"candidates": [{"content": {"parts": [{"text": json.dumps({"r": rows})}]}}]},
        )

    client1 = FinanceClassificationAiClient(transport=httpx.MockTransport(handler), suggestion_store=store)
    await client1.suggest_classifications(
        [UnclassifiedEntryInput(fonte="HISTORICO", codigo=20112, descricao="DIVERSOS A", tipo_movimento="SAIDA")]
    )

    # Act: nova instância com 20112 inalterado + 20113 novo
    client2 = FinanceClassificationAiClient(transport=httpx.MockTransport(handler), suggestion_store=store)
    res2 = await client2.suggest_classifications(
        [
            UnclassifiedEntryInput(fonte="HISTORICO", codigo=20112, descricao="DIVERSOS A", tipo_movimento="SAIDA"),
            UnclassifiedEntryInput(fonte="HISTORICO", codigo=20113, descricao="DIVERSOS B", tipo_movimento="SAIDA"),
        ]
    )

    # Assert: na segunda chamada, apenas 20113 foi enviado à LLM
    assert len(sent_prompts) == 2
    assert "20112|" not in sent_prompts[1]
    assert "20113|" in sent_prompts[1]
    assert len(res2.sugestoes) == 2
    assert res2.token_usage.cached_items == 1

    # Act 3: se a descrição de 20112 mudar, deve reenviar 20112
    client3 = FinanceClassificationAiClient(transport=httpx.MockTransport(handler), suggestion_store=store)
    await client3.suggest_classifications(
        [UnclassifiedEntryInput(fonte="HISTORICO", codigo=20112, descricao="DIVERSOS ALTERADO", tipo_movimento="SAIDA")]
    )
    assert len(sent_prompts) == 3
    assert "20112|" in sent_prompts[2]


def test_mapping_store_remove_ai_suggestions_prunes_approved_keys(tmp_path: Path, monkeypatch):
    # Arrange
    monkeypatch.delenv("FINANCE_GCS_BUCKET", raising=False)
    monkeypatch.delenv("DASHBOARD_GCS_BUCKET", raising=False)

    base_file = tmp_path / "base.json"
    overlay_file = tmp_path / "overlay.json"
    base_file.write_text(json.dumps({"rules": []}), encoding="utf-8")
    store = FinanceMappingStore(base_path=base_file, local_overlay_path=overlay_file)

    store.save_ai_suggestions_cache(
        {
            "version": "1.0.0",
            "modelo": "gemini-4-hydrogen",
            "items": {
                "HISTORICO:20112": {"fingerprint": "DIVERSOS|S", "codigo": 20112},
                "HISTORICO:20113": {"fingerprint": "OUTRO|S", "codigo": 20113},
            },
        }
    )

    # Act
    store.remove_ai_suggestions(["HISTORICO:20112"])
    loaded = store.load_ai_suggestions_cache()

    # Assert
    assert "HISTORICO:20112" not in loaded.get("items", {})
    assert "HISTORICO:20113" in loaded.get("items", {})
