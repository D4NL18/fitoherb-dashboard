"""Testes de contrato da API (TestClient + repositório falso): envelope data/meta, HTTP, camelCase e ausência de PII."""
import base64

import httpx
import pytest

from src.modules.dashboard.domain.exceptions import (
    DatabaseUnavailableError,
    GoalStoreUnavailableError,
    QueryTimeoutError,
)
from src.modules.dashboard.service.goals_store import GoalsStore

BASE = "/api/v1/dashboard"
PII_KEYS = {"cpf", "cnpj", "email", "telefone", "endereco", "codcliente", "cod_cliente", "customercode", "customer_code"}


def _all_keys(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _all_keys(value)
    elif isinstance(node, list):
        for item in node:
            yield from _all_keys(item)


def _assert_envelope(body):
    assert set(body) == {"data", "meta"}
    assert "generatedAt" in body["meta"] and "cacheAgeSeconds" in body["meta"]


def _assert_camel_case(body):
    for key in _all_keys(body):
        assert "_" not in key, f"chave fora de camelCase: {key}"


def _assert_no_pii(body):
    assert not {k.lower() for k in _all_keys(body)} & PII_KEYS


def test_today_contrato_envelope_no_store_e_valores(client):
    r = client.get(f"{BASE}/today")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    _assert_envelope(body)
    assert body["meta"]["businessHours"] == {"start": "08:00", "end": "18:00"}
    data = body["data"]
    assert data["forecast"]["invoiced"] == 10_000.0  # linha de hoje do histórico falso
    assert data["forecast"]["toInvoice"] == 70_000.0  # status 1 + 2 (C e 5 fora)
    assert data["forecast"]["status"] in {"ON_TRACK", "ATTENTION", "BELOW", "NO_GOAL"}
    assert data["openOrders"]["count"] == 14
    assert [s["stage"] for s in data["openOrders"]["byStage"]] == ["ANALISE", "SEPARACAO"]
    assert data["composition"]["grossSales"] == 330_000.0
    assert data["composition"]["spread"] == 0.0
    assert [s["seller"] for s in data["discountBySeller"]] == ["VENDEDOR 2", "VENDEDOR 1"]  # ordenado por desconto R$ decrescente
    assert data["discountBySeller"][1]["discount"] == 5_000.0 and data["discountBySeller"][1]["discountPct"] == 0.1111
    _assert_camel_case(body)
    _assert_no_pii(body)


def test_today_usa_fonte_erp_quando_nao_ha_meta_do_dashboard(client):
    data = client.get(f"{BASE}/today").json()["data"]["forecast"]
    assert data["dayGoal"] is not None and data["dayGoal"] > 0  # meta ERP de dezembro


def test_today_sem_n_mais_1_poucas_consultas_agregadas(repo, make_client):
    client, _ = make_client(repo)
    client.get(f"{BASE}/today")
    assert max(repo.calls.values()) <= 2 and sum(repo.calls.values()) <= 10


def test_today_segunda_chamada_vem_do_cache(repo, make_client):
    client, _ = make_client(repo)
    client.get(f"{BASE}/today")
    first = dict(repo.calls)
    client.get(f"{BASE}/today")
    assert repo.calls == first


@pytest.mark.parametrize("period", ["DIA", "SEMANA", "MES", "ANO"])
def test_overview_todos_os_periodos(client, period):
    r = client.get(f"{BASE}/overview?period={period}&date=2026-12-09")
    assert r.status_code == 200
    body = r.json()
    _assert_envelope(body)
    ref = body["meta"]["reference"]
    assert ref["period"] == period and ref["date"] == "2026-12-09" and ref["end"] == "2026-12-09"
    kpis = body["data"]["kpis"]
    assert set(kpis) == {
        "revenue", "grossMargin", "grossMarginPct",
        "supplierBonuses", "grossMarginWithBonuses", "grossMarginWithBonusesPct",
        "avgTicket", "customers", "ordersPerCustomer", "skusPerOrder", "orders",
    }
    assert len(body["data"]["monthly"]) == 12
    _assert_camel_case(body)
    _assert_no_pii(body)


def test_overview_mes_comparacoes_e_serie(client):
    body = client.get(f"{BASE}/overview?period=MES&date=2026-12-09").json()["data"]
    revenue = body["kpis"]["revenue"]
    # 01–09/12/2026: 7 dias úteis seg–sex (fake não conhece feriados) x 10.000
    assert revenue["value"] == 70_000.0
    assert revenue["previous"]["start"] == "2026-11-01" and revenue["previous"]["end"] == "2026-11-09"
    assert revenue["lastYear"]["start"] == "2025-12-01" and revenue["lastYear"]["end"] == "2025-12-09"
    assert body["kpis"]["grossMarginPct"]["value"] == 0.4
    assert body["kpis"]["grossMarginPct"]["previous"]["deltaAbs"] == 0.0 and body["kpis"]["grossMarginPct"]["previous"]["deltaPct"] is None
    assert len(body["series"]) == 9
    assert body["series"][0]["label"] == "2026-12-01"


def test_overview_ano_nao_tem_periodo_anterior(client):
    kpis = client.get(f"{BASE}/overview?period=ANO&date=2026-12-09").json()["data"]["kpis"]
    assert kpis["revenue"]["previous"] is None and kpis["revenue"]["lastYear"] is not None


def test_overview_meses_futuros_com_receita_nula(client):
    monthly = client.get(f"{BASE}/overview?period=MES&date=2026-06-15").json()["data"]["monthly"]
    assert monthly[5]["revenue"] is not None and monthly[6]["revenue"] is None


def test_overview_meta_erp_aparece_no_bloco_goal(client):
    goal = client.get(f"{BASE}/overview?period=MES&date=2026-12-09").json()["data"]["goal"]
    assert goal["source"] == "ERP_SELLERS" and goal["value"] == 3_300_000.0
    assert goal["achievedPct"] is not None


@pytest.mark.parametrize("query", [
    "period=QUINZENA", "date=2099-01-01", "date=2025-01-06", "date=ontem", "period=mes",
])
def test_overview_parametros_invalidos_dsh_001(client, query):
    r = client.get(f"{BASE}/overview?{query}")
    assert r.status_code == 400
    body = r.json()
    assert body["code"] == "DSH-001" and isinstance(body["error"], str) and isinstance(body["fields"], list) and body["fields"]


def test_erro_nao_ecoa_valor_recebido(client):
    body = client.get(f"{BASE}/overview?period=<script>alert(1)</script>").json()
    assert "script" not in str(body)


@pytest.mark.parametrize("metric", ["revenue", "grossMargin", "avgTicket", "customers", "ordersPerCustomer", "skusPerOrder"])
@pytest.mark.parametrize("period", ["DIA", "SEMANA", "MES", "ANO"])
def test_series_todas_as_metricas_e_periodos(client, metric, period):
    r = client.get(f"{BASE}/series/{metric}?period={period}&date=2026-12-09")
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["metric"] == metric and data["granularity"] in {"HOUR", "DAY", "MONTH"}
    assert data["points"] and set(data["points"][0]) == {"label", "value", "previous", "lastYear"}


def test_series_dia_receita_por_hora_e_metrica_invalida(client):
    data = client.get(f"{BASE}/series/revenue?period=DIA&date=2026-12-09").json()["data"]
    assert data["granularity"] == "HOUR" and data["points"][0]["label"] == "09:00"
    bad = client.get(f"{BASE}/series/lucro?period=MES")
    assert bad.status_code == 400 and bad.json()["code"] == "DSH-001" and bad.json()["fields"] == ["metric"]


def test_series_mes_grafico_por_semana_e_tabela_por_dia(client):
    data = client.get(f"{BASE}/series/revenue?period=MES&date=2026-12-09").json()["data"]
    assert data["granularity"] == "DAY"
    assert len(data["points"]) == 9
    assert data["chartGranularity"] == "WEEK"
    weeks = [(p["label"], p["end"]) for p in data["chartPoints"]]
    assert weeks == [("2026-12-01", "2026-12-06"), ("2026-12-07", "2026-12-09")]
    total_days = sum(p["value"] or 0 for p in data["points"])
    assert round(sum(p["value"] or 0 for p in data["chartPoints"]), 2) == round(total_days, 2)


@pytest.mark.parametrize("period", ["DIA", "SEMANA", "ANO"])
def test_series_sem_grafico_semanal_fora_do_mes(client, period):
    data = client.get(f"{BASE}/series/revenue?period={period}&date=2026-12-09").json()["data"]
    assert data["chartGranularity"] is None
    assert data["chartPoints"] is None


def test_rankings_vendedor_top_e_demais(client):
    body = client.get(f"{BASE}/rankings?period=MES&date=2026-12-09&dimension=SELLER&limit=2").json()
    _assert_envelope(body)
    data = body["data"]
    assert [i["name"] for i in data["items"]] == ["VENDEDOR 1", "VENDEDOR 2"]
    assert data["items"][0]["share"] == 0.6 and data["items"][0]["lastYearDeltaPct"] == 0.0
    assert data["others"] == {"revenue": 10_000.0, "share": 0.1, "count": 1}
    assert data["total"] == 100_000.0


def test_rankings_fornecedor_e_dimensao_invalida(client):
    ok = client.get(f"{BASE}/rankings?dimension=SUPPLIER")
    assert ok.status_code == 200 and ok.json()["data"]["items"][0]["name"] == "LAB X"
    assert client.get(f"{BASE}/rankings?dimension=X").status_code == 400
    assert client.get(f"{BASE}/rankings?limit=0").status_code == 400


def test_cidades_geocodificadas_e_sem_coordenadas(client):
    body = client.get(f"{BASE}/cities?period=MES&date=2026-12-09").json()
    data = body["data"]
    by_city = {i["city"]: i for i in data["items"]}
    assert by_city["SALVADOR"]["lat"] is not None and by_city["Feira de Santana"]["lng"] is not None
    assert by_city["CIDADE FANTASMA"]["lat"] is None and by_city["CIDADE FANTASMA"]["lng"] is None
    assert data["totals"] == {"cities": 3, "ufs": 1, "withoutCoords": 1}
    assert data["topCity"]["city"] == "SALVADOR" and data["ufs"] == [{"uf": "BA", "share": 1.0}]
    _assert_camel_case(body)


def test_cidades_filtro_uf_invalido(client):
    assert client.get(f"{BASE}/cities?uf=BAHIA").status_code == 400
    assert client.get(f"{BASE}/cities?uf=SP").json()["data"]["items"] == []


def test_abc_produtos_paginacao_e_contagens(client):
    body = client.get(f"{BASE}/abc/products?period=MES&date=2026-12-09&limit=10&offset=10").json()
    _assert_envelope(body)
    assert len(body["data"]["items"]) == 10 and body["data"]["items"][0]["rank"] == 11
    assert body["data"]["items"][0]["supplier"] == "Fornecedor 3"
    assert set(body["data"]["counts"]) == {"A", "B", "C"}  # chaves em maiúsculo, como o frontend lê (counts()[cls])
    assert sum(body["data"]["counts"].values()) == 60 == body["data"]["total"]
    assert body["meta"]["page"] == 2 and body["meta"]["limit"] == 10 and body["meta"]["totalItems"] == 60
    assert client.get(f"{BASE}/abc/products").headers.get("cache-control") != "no-store"


def test_abc_busca_e_filtro_de_classe(client):
    body = client.get(f"{BASE}/abc/products?q=produto 5&cls=A").json()
    assert all(i["cls"] == "A" and "5" in i["name"] for i in body["data"]["items"])
    assert body["data"]["items"] and body["meta"]["totalItems"] == len(body["data"]["items"])
    by_supplier = client.get(f"{BASE}/abc/products?q=fornecedor 2").json()
    assert by_supplier["data"]["items"] and all(i["supplier"] == "Fornecedor 2" for i in by_supplier["data"]["items"])


@pytest.mark.parametrize("query", ["limit=201", "limit=0", "offset=-1", "q=a", "q=" + "x" * 61, "cls=D"])
def test_abc_validacoes_dsh_001(client, query):
    r = client.get(f"{BASE}/abc/products?{query}")
    assert r.status_code == 400 and r.json()["code"] == "DSH-001"


def test_abc_clientes_pseudonimiza_no_store_e_sem_pii(client):
    r = client.get(f"{BASE}/abc/customers?limit=5")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    body = r.json()
    codes = [i["code"] for i in body["data"]["items"]]
    assert all(len(c) == 16 and not c.startswith("9000") for c in codes)
    assert "900001" not in r.text
    _assert_no_pii(body)
    _assert_camel_case(body)


def test_abc_tipo_desconhecido_404_ou_400(client):
    assert client.get(f"{BASE}/abc/fornecedores").status_code == 400


def test_goals_ciclo_completo_put_get_e_conflito(client):
    empty = client.get(f"{BASE}/goals?year=2026").json()
    assert empty["data"]["items"] == [] and empty["meta"]["version"] == "0"
    auth = {"Authorization": "Basic " + base64.b64encode(b"diretoria:segredo").decode()}
    put = client.put(f"{BASE}/goals/2026-12", json={"value": 4_800_000.0, "expectedVersion": "0"}, headers=auth)
    assert put.status_code == 200
    assert put.json()["data"]["month"] == "2026-12" and put.json()["meta"]["version"] == "1"
    listed = client.get(f"{BASE}/goals?year=2026").json()
    # ADR-012: `updatedBy` vem só da identidade validada pelo middleware; um Basic avulso não é confiável
    assert listed["data"]["items"][0]["updatedBy"] == "local" and listed["data"]["items"][0]["value"] == 4_800_000.0
    assert "segredo" not in str(listed)
    stale = client.put(f"{BASE}/goals/2026-12", json={"value": 5_000_000.0, "expectedVersion": "0"})
    assert stale.status_code == 409 and stale.json()["code"] == "DSH-003"


def test_goals_meta_cadastrada_vira_fonte_dashboard(client):
    client.put(f"{BASE}/goals/2026-12", json={"value": 2_100_000.0, "expectedVersion": "0"})
    goal = client.get(f"{BASE}/overview?period=MES&date=2026-12-09").json()["data"]["goal"]
    assert goal["source"] == "DASHBOARD" and goal["value"] == 2_100_000.0


@pytest.mark.parametrize("payload", [{"value": 0}, {"value": -5}, {"value": 100_000_001}])
def test_goals_valor_fora_dos_limites_dsh_002(client, payload):
    r = client.put(f"{BASE}/goals/2026-12", json=payload)
    assert r.status_code == 400 and r.json()["code"] == "DSH-002" and "value" in r.json()["fields"]


def test_goals_mes_fora_da_janela_dsh_002(client):
    for month in ("2026-10", "2028-01"):
        r = client.put(f"{BASE}/goals/{month}", json={"value": 1000})
        assert r.status_code == 400 and r.json()["code"] == "DSH-002" and "month" in r.json()["fields"]


def test_goals_corpo_e_mes_malformados_dsh_001(client):
    assert client.put(f"{BASE}/goals/2026-12", json={"value": "abc"}).json()["code"] == "DSH-001"
    assert client.put(f"{BASE}/goals/2026-12", json={}).status_code == 400
    assert client.put(f"{BASE}/goals/2026-13", json={"value": 10}).json()["code"] == "DSH-001"
    assert client.put(f"{BASE}/goals/2026-12", json={"value": 10, "expectedVersion": "x"}).status_code == 400


def test_sugestoes_de_meta(client):
    body = client.get(f"{BASE}/goals/2027-01/suggestions").json()
    _assert_envelope(body)
    data = body["data"]
    assert data["month"] == "2027-01"
    assert data["workdays"] == 20  # jan/2027: 21 dias seg–sex menos 01/01 (feriado)
    assert [p["month"] for p in data["history"]["previousMonths"]] == ["2026-12", "2026-11", "2026-10"]
    assert data["history"]["previousMonths"][0]["isPartial"] is True
    assert {s["id"] for s in data["suggestions"]} >= {"LY_PLUS", "AVG3_PLUS"}
    assert [y["year"] for y in data["history"]["sameMonthPreviousYears"]] == [2025, 2026]
    _assert_camel_case(body)


def test_sugestoes_percentual_editavel_e_validacao(client):
    data = client.get(f"{BASE}/goals/2027-01/suggestions?lyPct=0.15").json()["data"]
    ly = next(s for s in data["suggestions"] if s["id"] == "LY_PLUS")
    assert ly["pct"] == 0.15 and ly["label"] == "Ano anterior +15%"
    assert client.get(f"{BASE}/goals/2027-01/suggestions?lyPct=2").json()["code"] == "DSH-001"
    assert client.get(f"{BASE}/goals/janeiro/suggestions").json()["code"] == "DSH-001"


@pytest.mark.parametrize("error,status,code", [
    (DatabaseUnavailableError(), 503, "DSH-004"),
    (QueryTimeoutError(), 504, "DSH-006"),
])
def test_erros_de_infraestrutura_mapeados(repo, make_client, error, status, code):
    repo.fail_with = error
    client, _ = make_client(repo)
    for path in ("/today", "/overview", "/rankings", "/cities", "/abc/products"):
        r = client.get(BASE + path)
        assert r.status_code == status and r.json()["code"] == code, path
        assert set(r.json()) == {"error", "code", "fields"}


def test_falha_do_gcs_na_gravacao_dsh_005_sem_vazar_detalhe(repo, make_client, tmp_path, monkeypatch):
    monkeypatch.setenv("DASHBOARD_GCS_BUCKET", "bucket-teste")
    monkeypatch.setenv("GCS_ACCESS_TOKEN", "token")

    def boom(request):
        raise httpx.ConnectError("falha em 10.1.2.3")

    store = GoalsStore(local_path=tmp_path / "x.json", transport=httpx.MockTransport(boom))
    client, _ = make_client(repo, store)
    r = client.put(f"{BASE}/goals/2026-12", json={"value": 1000})
    assert r.status_code == 503 and r.json()["code"] == "DSH-005" and "10.1.2.3" not in r.text
    assert client.get(f"{BASE}/goals").json()["code"] == "DSH-005"


def test_leitura_de_metas_indisponivel_nao_derruba_o_overview(repo, make_client, tmp_path, monkeypatch):
    monkeypatch.setenv("DASHBOARD_GCS_BUCKET", "bucket-teste")
    monkeypatch.setenv("GCS_ACCESS_TOKEN", "token")
    store = GoalsStore(local_path=tmp_path / "x.json", transport=httpx.MockTransport(lambda request: httpx.Response(500)))
    client, _ = make_client(repo, store)
    r = client.get(f"{BASE}/overview?period=MES&date=2026-12-09")
    assert r.status_code == 200 and r.json()["data"]["goal"]["source"] == "ERP_SELLERS"


def test_nenhuma_resposta_contem_stacktrace(repo, make_client):
    repo.fail_with = RuntimeError("segredo interno /etc/passwd")
    client, _ = make_client(repo)
    r = client.get(f"{BASE}/overview")
    assert r.status_code == 500 and "passwd" not in r.text and "Traceback" not in r.text


def test_composicao_do_dia_formula_de_aceite_com_numeros_sinteticos(repo, make_client):
    """Aceite do T1 com números sintéticos equivalentes à conciliação real (líquido 243 mil; tabela 270 mil; CMV 150 mil)."""
    from src.modules.dashboard.repository.records import CompositionRow

    repo.order_composition = lambda day: [CompositionRow("5", 270_000.0, 243_000.0, 150_000.0, 100_000.0)]
    client, _ = make_client(repo)
    comp = client.get(f"{BASE}/today").json()["data"]["composition"]
    assert comp["netSales"] == 243_000.0 and comp["grossSales"] == 270_000.0
    assert comp["discounts"] == 27_000.0 and comp["cmv"] == 150_000.0
    assert comp["grossMargin"] == 93_000.0 and comp["grossMarginPct"] == 0.3827
    assert comp["icmsCost"] == 15_000.0  # informativo, não subtraído da margem


def test_overview_series_valores_por_ponto_e_meta_acumulada(client):
    series = client.get(f"{BASE}/overview?period=MES&date=2026-12-09").json()["data"]["series"]
    assert max(p["revenue"] for p in series) == 10_000.0  # por ponto, não acumulado
    assert all(p["previous"] in (0.0, 10_000.0) for p in series)
    goal = [p["goalCumulative"] for p in series]
    assert goal == sorted(goal) and goal[-1] > goal[0]


def _client_at(repo, tmp_path, moment):
    """Cliente cujo relógio comercial está fixado em `moment` (datetime com fuso America/Bahia)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from src.modules.dashboard.api.router import dashboard_router, get_dashboard_service
    from src.modules.dashboard.service.dashboard_service import DashboardService, ServiceDependencies

    service = DashboardService(ServiceDependencies(repository=repo, goals_store=GoalsStore(local_path=tmp_path / "g.json"), clock=lambda: moment))
    app = FastAPI()
    app.include_router(dashboard_router, prefix="/api/v1")
    app.dependency_overrides[get_dashboard_service] = lambda: service
    return TestClient(app, raise_server_exceptions=False), service


def test_today_antes_das_8h_ritmo_e_projecao_nulos(repo, tmp_path):
    from datetime import datetime

    from src.modules.dashboard.domain.constants import business_tz

    client, _ = _client_at(repo, tmp_path, datetime(2026, 12, 10, 7, 30, tzinfo=business_tz()))
    forecast = client.get(f"{BASE}/today").json()["data"]["forecast"]
    assert forecast["pacePerHour"] is None and forecast["projection18h"] is None and forecast["projection18hGoalPct"] is None
    assert forecast["hoursLeft"] == 10.0 and forecast["total"] is not None  # NOT_STARTED


def test_today_em_dia_nao_util_tudo_nulo_e_sem_meta(repo, tmp_path):
    from datetime import datetime

    from src.modules.dashboard.domain.constants import business_tz

    client, _ = _client_at(repo, tmp_path, datetime(2026, 12, 12, 12, 0, tzinfo=business_tz()))  # sábado
    forecast = client.get(f"{BASE}/today").json()["data"]["forecast"]
    assert forecast["pacePerHour"] is None and forecast["projection18h"] is None and forecast["projection18hGoalPct"] is None
    assert forecast["hoursLeft"] is None and forecast["dayGoal"] is None and forecast["status"] == "NO_GOAL"  # NO_WORKDAY


def test_today_em_expediente_mantem_ritmo_e_projecao_numericos(client):
    forecast = client.get(f"{BASE}/today").json()["data"]["forecast"]  # 10/12/2026 16:00, quinta
    assert forecast["pacePerHour"] > 0 and forecast["projection18h"] >= forecast["total"] and forecast["hoursLeft"] == 2.0


def test_goals_sem_ano_usa_o_ano_do_relogio_comercial(repo, tmp_path):
    from datetime import datetime

    from src.modules.dashboard.domain.constants import business_tz

    # 31/12 22:00 em Bahia = 01/01 01:00 UTC: um servidor em UTC erraria o ano padrão
    client, _ = _client_at(repo, tmp_path, datetime(2026, 12, 31, 22, 0, tzinfo=business_tz()))
    assert client.put(f"{BASE}/goals/2026-12", json={"value": 1_000_000}).status_code == 200
    items = client.get(f"{BASE}/goals").json()["data"]["items"]
    assert [i["month"] for i in items] == ["2026-12"]


def test_cidades_devolvem_a_idade_real_do_cache(repo, make_client):
    client, service = make_client(repo)
    first = client.get(f"{BASE}/cities?period=MES&date=2026-12-09").json()["meta"]["cacheAgeSeconds"]
    assert first == 0
    for entry in service._data._data._entries.values():
        entry.loaded_at -= 42  # envelhece o cache em 42 s
    second = client.get(f"{BASE}/cities?period=MES&date=2026-12-09").json()["meta"]["cacheAgeSeconds"]
    assert second >= 42 and repo.calls["cities"] == 1
