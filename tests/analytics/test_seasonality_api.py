"""
Testes de API para as Rotas de Sazonalidade por Produto (contrato v2.0.0; P-106 a P-116, P-166 a P-172).

Testa (incluindo T-09):
- GET /api/v1/analytics/seasonality/{sku} (200 v2 retrocompatível, 404 SEA-001, 400 SEA-002, sem acionar IA).
- GET /api/v1/analytics/seasonality/ranking?order=most|least (200, 400 SEA-002).
- POST /api/v1/analytics/seasonality/{sku}/ai-insights (200 FORTE/MODERADA + cache, 400 FRACA/INSUFICIENTE/sku<=0, 404 SEA-001, 429 SEA-005, 503 SEA-004).
- Envelope de resposta padronizado { data: ..., meta: ... }.
"""
from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from src.api import app
from src.modules.analytics.api.schemas import SEASONALITY_CONTRACT_VERSION
from src.modules.analytics.domain.exceptions import SeasonalityAiUnavailableError
from src.modules.analytics.service import (
    analytics_service,
    seasonality_ai_client,
    seasonality_ai_service,
)
from tests.analytics.test_seasonality_domain import _build_synthetic_monthly_sales


def _mock_ai_client_result() -> seasonality_ai_client.AiClientResult:
    payload = seasonality_ai_client.SeasonalityAiPayloadSchema.model_validate(
        {
            "perfilProduto": {
                "resumo": "Extrato de própolis verde 30ml.",
                "principioAtivoOuComposicao": "Extrato de própolis",
                "finalidade": "Auxílio à imunidade e garganta.",
                "perfilConsumo": "Demanda elevada em períodos de queda de temperatura.",
            },
            "resumoSazonal": "Sazonalidade forte com pico em março e vale em setembro.",
            "fatoresExplicativos": [
                {
                    "categoria": "CLIMA",
                    "titulo": "Transição climática",
                    "descricao": "Mudanças de temperatura elevam procura por fitoterápicos respiratórios.",
                    "mesesImpactados": [3],
                    "confiancaHipoteses": "ALTA",
                }
            ],
            "recomendacoes": ["Antecipar compras em fevereiro."],
            "avisoMetodologico": "Índices medidos internamente; hipóteses externas geradas por IA.",
        }
    )
    return seasonality_ai_client.AiClientResult(
        payload=payload,
        fontes=[seasonality_ai_client.AiSourceItem(titulo="Fiocruz", url="https://info.gripe.fiocruz.br/")],
        modelo="gemini-4-hydrogen",
    )


@pytest.fixture(autouse=True)
def _setup_seasonality_cache(monkeypatch):
    """Configura massa sintética realista (com lastro plano) para testes de API de sazonalidade v2."""
    seasonality_ai_service.reset_ai_cache()

    sku_forte = 1042
    sku_moderado = 1043
    sku_fraco = 1044
    sku_curto = 2050

    df_forte = _build_synthetic_monthly_sales(
        sku=sku_forte,
        start_year=2025,
        start_month=1,
        months_count=22,
        base_qty=100.0,
        peak_month=3,
        peak_factor=1.8,
        valley_month=9,
        valley_factor=0.5,
    )
    df_moderado = _build_synthetic_monthly_sales(
        sku=sku_moderado,
        start_year=2025,
        start_month=1,
        months_count=22,
        base_qty=100.0,
        peak_month=5,
        peak_factor=1.22,
        valley_month=10,
        valley_factor=0.88,
    )
    df_fraco = _build_synthetic_monthly_sales(
        sku=sku_fraco,
        start_year=2025,
        start_month=1,
        months_count=22,
        base_qty=100.0,
    )
    df_curto = _build_synthetic_monthly_sales(
        sku=sku_curto,
        start_year=2026,
        start_month=1,
        months_count=8,
        base_qty=50.0,
    )
    # Lastro de 5 SKUs planos para estabilizar baseline da empresa e compor pares de categoria
    ballast_dfs = [
        _build_synthetic_monthly_sales(sku=9000 + i, start_year=2025, start_month=1, months_count=22, base_qty=2000.0)
        for i in range(5)
    ]
    combined_sales = pd.concat([df_forte, df_moderado, df_fraco, df_curto, *ballast_dfs], ignore_index=True)

    catalog = {
        sku_forte: {
            "Codigo": sku_forte,
            "Descricao": "EXTRATO DE PROPOLIS 30ML",
            "Fornecedor": "APIS FLORA",
            "Tipo": "FITOTERAPICOS",
            "Estoque": 120,
            "Pc.Ultimo Custo": 15.0,
            "Pc.Venda": 28.50,
        },
        sku_moderado: {
            "Codigo": sku_moderado,
            "Descricao": "CHA DE CAMOMILA 50G",
            "Fornecedor": "APIS FLORA",
            "Tipo": "FITOTERAPICOS",
            "Estoque": 80,
            "Pc.Ultimo Custo": 8.0,
            "Pc.Venda": 16.00,
        },
        sku_fraco: {
            "Codigo": sku_fraco,
            "Descricao": "VITAMINA C 60 CAPS",
            "Fornecedor": "HERBARIUM",
            "Tipo": "FITOTERAPICOS",
            "Estoque": 200,
            "Pc.Ultimo Custo": 12.0,
            "Pc.Venda": 25.00,
        },
        sku_curto: {
            "Codigo": sku_curto,
            "Descricao": "PRODUTO NOVO 8 MESES",
            "Fornecedor": "HERBARIUM",
            "Tipo": "FITOTERAPICOS",
            "Estoque": 10,
            "Pc.Ultimo Custo": 10.0,
            "Pc.Venda": 20.0,
        },
        **{
            9000 + i: {
                "Codigo": 9000 + i,
                "Descricao": f"LASTRO FITO {i}",
                "Fornecedor": "APIS FLORA",
                "Tipo": "FITOTERAPICOS",
                "Estoque": 500,
                "Pc.Ultimo Custo": 10.0,
                "Pc.Venda": 20.0,
            }
            for i in range(5)
        },
    }

    monkeypatch.setattr(analytics_service, "_get_monthly_sales_df", lambda: combined_sales)
    monkeypatch.setattr(analytics_service, "_get_catalog_dict", lambda: catalog)


def test_get_seasonality_by_sku_success_v2_without_triggering_ai(monkeypatch):
    """T-09 (C-15): GET /api/v1/analytics/seasonality/1042 -> 200 OK v2.0.0 sem acionar IA."""
    async def forbidden_ai_call(*args, **kwargs):
        raise AssertionError("GET /seasonality/{sku} nunca pode acionar o serviço de IA (P-170)")

    monkeypatch.setattr(seasonality_ai_service, "get_or_generate_ai_insights", forbidden_ai_call)

    client = TestClient(app)
    response = client.get("/api/v1/analytics/seasonality/1042")
    assert response.status_code == 200

    payload = response.json()
    assert "data" in payload
    assert "meta" in payload
    assert payload["meta"]["version"] == SEASONALITY_CONTRACT_VERSION == "2.0.0"

    data = payload["data"]
    assert data["produto"]["codigo"] == 1042
    assert data["produto"]["descricao"] == "EXTRATO DE PROPOLIS 30ML"
    assert data["produto"]["tipo"] == "FITOTERAPICOS"
    assert data["elegivel"] is True
    assert data["forca"] == "FORTE"
    assert data["pico"]["mesInicio"] == 3
    assert data["pico"]["confianca"] == "ALTA"
    assert data["correlacaoComEmpresa"] is not None
    assert data["percentilSazonalidade"] is not None
    assert data["anosObservados"] == [2025, 2026]
    assert data["benchmarkPares"]["escopo"] == "CATEGORIA"
    assert len(data["benchmarkPares"]["curvaMensal"]) == 12
    assert len(data["serieMensal"]) == 12

    jan = data["serieMensal"][0]
    assert "indiceBrutoProduto" in jan
    assert "indiceEmpresa" in jan
    assert "razoesPorAno" in jan
    assert "2025" in jan["razoesPorAno"]
    assert "razaoProduto" in jan["razoesPorAno"]["2025"]
    assert "razaoEmpresa" in jan["razoesPorAno"]["2025"]
    assert "razaoRelativa" in jan["razoesPorAno"]["2025"]


def test_get_seasonality_by_sku_not_found():
    """GET /api/v1/analytics/seasonality/999999 -> 404 Not Found com SEA-001."""
    client = TestClient(app)
    response = client.get("/api/v1/analytics/seasonality/999999")
    assert response.status_code == 404

    payload = response.json()
    assert "error" in payload
    assert payload["error"]["code"] == "SEA-001"
    assert "não encontrado" in payload["error"]["message"].lower()


def test_get_seasonality_by_sku_invalid_parameter():
    """GET /api/v1/analytics/seasonality/0 ou negativo -> 400 Bad Request com SEA-002."""
    client = TestClient(app)
    response = client.get("/api/v1/analytics/seasonality/0")
    assert response.status_code == 400

    payload = response.json()
    assert payload["error"]["code"] == "SEA-002"
    assert "sku" in payload["error"]["fields"]


def test_get_seasonality_ranking_most_success():
    """GET /api/v1/analytics/seasonality/ranking?order=most -> 200 OK paginado."""
    client = TestClient(app)
    response = client.get("/api/v1/analytics/seasonality/ranking?order=most&limit=10&offset=0")
    assert response.status_code == 200

    payload = response.json()
    assert "data" in payload
    assert "meta" in payload
    assert payload["meta"]["limit"] == 10
    assert payload["meta"]["page"] == 1
    assert isinstance(payload["data"], list)
    assert len(payload["data"]) >= 1
    item = payload["data"][0]
    assert "sku" in item
    assert "forca" in item
    assert "amplitude" in item
    assert "mesPico" in item
    assert "mesVale" in item


def test_get_seasonality_ranking_least_success():
    """GET /api/v1/analytics/seasonality/ranking?order=least -> 200 OK com pouco mensuráveis."""
    client = TestClient(app)
    response = client.get("/api/v1/analytics/seasonality/ranking?order=least&limit=10&offset=0")
    assert response.status_code == 200

    payload = response.json()
    data = payload["data"]
    assert isinstance(data, list)
    assert len(data) >= 1
    item = data[0]
    assert item["forca"] == "INSUFICIENTE"
    assert item["motivoInsuficiencia"] in ("HISTORICO_CURTO", "VENDA_ESPORADICA")


def test_get_seasonality_ranking_invalid_order():
    """GET /api/v1/analytics/seasonality/ranking?order=xyz -> 400 Bad Request com SEA-002."""
    client = TestClient(app)
    response = client.get("/api/v1/analytics/seasonality/ranking?order=xyz")
    assert response.status_code == 400

    payload = response.json()
    assert payload["error"]["code"] == "SEA-002"
    assert "order" in payload["error"]["fields"]


# ---------------------------------------------------------------------------
# T-09: POST /api/v1/analytics/seasonality/{sku}/ai-insights
# ---------------------------------------------------------------------------

def test_post_seasonality_ai_insights_success_and_cache_and_cooldown(monkeypatch):
    """T-09 (C-16, C-18): 200 OK em FORTE, 2ª chamada cached=True, forceRefresh<60s -> 429 SEA-005."""
    async def fake_generate(self, system_prompt: str, user_prompt: str):
        return _mock_ai_client_result()

    monkeypatch.setattr(seasonality_ai_client.SeasonalityAiClient, "generate_insights", fake_generate)
    client = TestClient(app)

    # 1ª chamada
    r1 = client.post("/api/v1/analytics/seasonality/1042/ai-insights", json={"forceRefresh": False})
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["meta"]["version"] == "2.0.0"
    assert body1["data"]["sku"] == 1042
    assert body1["data"]["cached"] is False
    assert body1["data"]["modelo"] == "gemini-4-hydrogen"
    assert body1["data"]["perfilProduto"]["resumo"]
    assert len(body1["data"]["fatoresExplicativos"]) == 1
    assert len(body1["data"]["fontes"]) == 1

    # 2ª chamada -> cache hit
    r2 = client.post("/api/v1/analytics/seasonality/1042/ai-insights")
    assert r2.status_code == 200
    assert r2.json()["data"]["cached"] is True

    # 3ª chamada com forceRefresh imediato -> 429 SEA-005
    r3 = client.post("/api/v1/analytics/seasonality/1042/ai-insights", json={"forceRefresh": True})
    assert r3.status_code == 429
    assert r3.json()["error"]["code"] == "SEA-005"


def test_post_seasonality_ai_insights_allows_moderate(monkeypatch):
    """T-09: Produto com força MODERADA também é elegível para IA (200 OK)."""
    async def fake_generate(self, system_prompt: str, user_prompt: str):
        return _mock_ai_client_result()

    monkeypatch.setattr(seasonality_ai_client.SeasonalityAiClient, "generate_insights", fake_generate)
    client = TestClient(app)

    resp = client.post("/api/v1/analytics/seasonality/1043/ai-insights")
    assert resp.status_code == 200
    assert resp.json()["data"]["sku"] == 1043


@pytest.mark.parametrize("sku", [1044, 2050])
def test_post_seasonality_ai_insights_rejects_weak_and_insufficient_with_400_sea002(sku):
    """T-09 (Checkpoint): Produto FRACA (1044) ou INSUFICIENTE (2050) retorna 400 SEA-002."""
    client = TestClient(app)
    resp = client.post(f"/api/v1/analytics/seasonality/{sku}/ai-insights")
    assert resp.status_code == 400
    body = resp.json()
    assert body["error"]["code"] == "SEA-002"
    assert "moderada ou forte" in body["error"]["message"].lower()


def test_post_seasonality_ai_insights_not_found_and_invalid_sku():
    """T-09: SKU inexistente -> 404 SEA-001; SKU inválido -> 400 SEA-002."""
    client = TestClient(app)

    r_nf = client.post("/api/v1/analytics/seasonality/999999/ai-insights")
    assert r_nf.status_code == 404
    assert r_nf.json()["error"]["code"] == "SEA-001"

    r_inv = client.post("/api/v1/analytics/seasonality/0/ai-insights")
    assert r_inv.status_code == 400
    assert r_inv.json()["error"]["code"] == "SEA-002"


def test_post_seasonality_ai_insights_provider_unavailable_returns_503_sea004(monkeypatch):
    """T-09 (C-17): Provedor LLM indisponível ou sem chave -> 503 SEA-004."""
    async def fail_generate(self, system_prompt: str, user_prompt: str):
        raise SeasonalityAiUnavailableError()

    monkeypatch.setattr(seasonality_ai_client.SeasonalityAiClient, "generate_insights", fail_generate)
    client = TestClient(app)

    resp = client.post("/api/v1/analytics/seasonality/1042/ai-insights")
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "SEA-004"
