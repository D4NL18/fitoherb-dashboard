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
