"""
Testes de integração da API `/api/v1/seller/*`, contratos `{ data, meta }`,
isolamento anti-IDOR e controle de acesso por cargo (`ADMIN` vs `SELLER` vs `USER`).
"""
from datetime import date
import time
import uuid

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import jwt
import pytest

import src.core.hub_session as hub_session
from src.api import app
from src.modules.seller.api.dependencies import get_seller_service
from src.modules.seller.domain.exceptions import SellerDatabaseUnavailableError
from src.modules.seller.repository.simulated_provider import SimulatedSellerProvider
from src.modules.seller.service.seller_service import SellerService

ISSUER = "https://api.fitoherb.example"
KID = "seller-test-kid-1"
LOGIN_URL = "https://fitoherb.example/login"
HUB_URL = "https://fitoherb.example/admin"
PUBLIC_BASE = "https://dashboard.fitoherb.example"
FIXED_TODAY = date(2026, 12, 11)

SIGNING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwks(private_key, kid=KID):
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    return {"keys": [{**jwk, "kid": kid, "use": "sig", "alg": "RS256"}]}


def _token(role="ADMIN", sub="user@fitoherb.example", cod_vendedor=None, **extra):
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": "fitoherb",
        "sub": sub,
        "name": "Teste",
        "role": role,
        "iat": now,
        "exp": now + 900,
        **extra,
    }
    if cod_vendedor is not None:
        claims["cod_vendedor"] = cod_vendedor
    return jwt.encode(claims, SIGNING_KEY, algorithm="RS256", headers={"kid": KID})


def _cookie(token: str) -> dict:
    return {"Cookie": f"fh_access={token}", "Accept": "application/json"}


class _FakeJwks:
    def __init__(self, doc):
        self.doc = doc

    async def __call__(self, _url):
        return self.doc


class _AlwaysUnavailableErpRepo:
    """Simula SQL Server indisponível para testar fallback dev vs fail-closed prod."""

    def __getattr__(self, _name):
        def _fail(*_args, **_kwargs):
            raise SellerDatabaseUnavailableError()

        return _fail


@pytest.fixture
def seller_hub_env(monkeypatch):
    """Configura autenticação Hub ativa em ambiente de desenvolvimento (permite fallback simulado)."""
    fake_jwks = _FakeJwks(_jwks(SIGNING_KEY))
    monkeypatch.setattr(hub_session, "fetch_jwks", fake_jwks)
    monkeypatch.delenv("AUTH_MODE", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_JWKS_URL", f"https://api.fitoherb.example/.well-known/jwks.json?t={uuid.uuid4()}")
    monkeypatch.setenv("AUTH_ISSUER", ISSUER)
    monkeypatch.setenv("AUTH_LOGIN_URL", LOGIN_URL)
    monkeypatch.setenv("AUTH_HUB_URL", HUB_URL)
    monkeypatch.setenv("PUBLIC_BASE_URL", PUBLIC_BASE)

    test_service = SellerService(
        erp_repo=SimulatedSellerProvider(),
        simulated_provider=SimulatedSellerProvider(),
        today_fn=lambda: FIXED_TODAY,
    )
    app.dependency_overrides[get_seller_service] = lambda: test_service
    try:
        yield test_service
    finally:
        app.dependency_overrides.pop(get_seller_service, None)


@pytest.fixture
def client():
    return TestClient(app, follow_redirects=False)


# ------------------------------------------------------------------ Segurança & Anti-IDOR

def test_seller_acessa_proprio_dashboard_e_recebe_200(seller_hub_env, client):
    r = client.get(
        "/api/v1/seller/dashboard?month=2026-12",
        headers=_cookie(_token(role="VENDEDOR", sub="carlos@fitoherb.example", cod_vendedor="v100")),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["seller_code"] == "V100"
    assert body["meta"]["data_source"] == "ERP"
    assert body["data"]["seller"]["code"] == "V100"
    assert body["data"]["period"]["month"] == "2026-12"
    assert body["data"]["goal"]["target"] > 0
    assert len(body["data"]["positivation"]["by_supplier"]) > 0
    assert len(body["data"]["positivation"]["by_product"]) > 0


def test_seller_tentando_ver_outro_seller_code_recebe_403_anti_idor(seller_hub_env, client):
    headers = _cookie(_token(role="VENDEDOR", cod_vendedor="V100"))
    for path in (
        "/api/v1/seller/dashboard?seller_code=V101",
        "/api/v1/seller/customers?seller_code=V101",
        "/api/v1/seller/churn?seller_code=V101",
        "/api/v1/seller/cross-sell?seller_code=V101",
    ):
        r = client.get(path, headers=headers)
        assert r.status_code == 403, f"Esperado 403 em {path}, recebido {r.status_code}"


def test_seller_passando_proprio_codigo_case_insensitive_recebe_200(seller_hub_env, client):
    headers = _cookie(_token(role="VENDEDOR", cod_vendedor="V100"))
    r = client.get("/api/v1/seller/dashboard?seller_code=v100", headers=headers)
    assert r.status_code == 200
    assert r.json()["meta"]["seller_code"] == "V100"


def test_seller_sem_cod_vendedor_no_jwt_recebe_403_aut_002(seller_hub_env, client):
    for bad_cod in (None, "", "   "):
        r = client.get(
            "/api/v1/seller/dashboard",
            headers=_cookie(_token(role="VENDEDOR", cod_vendedor=bad_cod)),
        )
        assert r.status_code == 403
        assert r.json()["code"] == "AUT-002"


def test_seller_tentando_listar_vendedores_recebe_403(seller_hub_env, client):
    r = client.get(
        "/api/v1/seller/list",
        headers=_cookie(_token(role="VENDEDOR", cod_vendedor="V100")),
    )
    assert r.status_code == 403


def test_seller_continua_bloqueado_no_dashboard_executivo_admin(seller_hub_env, client):
    r = client.get(
        "/api/v1/dashboard/overview",
        headers=_cookie(_token(role="VENDEDOR", cod_vendedor="V100")),
    )
    assert r.status_code == 403
    assert r.json()["code"] == "AUT-002"


def test_user_comum_recebe_403_na_area_do_vendedor(seller_hub_env, client):
    r = client.get(
        "/api/v1/seller/dashboard",
        headers=_cookie(_token(role="USUARIO", cod_vendedor="V100")),
    )
    assert r.status_code == 403
    assert r.json()["code"] == "AUT-002"


def test_sem_token_recebe_401_na_area_do_vendedor(seller_hub_env, client):
    r = client.get("/api/v1/seller/dashboard", headers={"Accept": "application/json"})
    assert r.status_code == 401
    assert r.json()["code"] == "AUT-001"


def test_seller_tentando_ver_cliente_de_outro_vendedor_recebe_404_sem_confirmar_existencia(seller_hub_env, client):
    # Cliente 2010 pertence a V101; V100 não pode acessá-lo
    r = client.get(
        "/api/v1/seller/customers/2010/suggested-sale",
        headers=_cookie(_token(role="VENDEDOR", cod_vendedor="V100")),
    )
    assert r.status_code == 404
    assert r.json()["code"] == "SLR-005"
    inexistente = client.get(
        "/api/v1/seller/customers/999999/suggested-sale",
        headers=_cookie(_token(role="VENDEDOR", cod_vendedor="V100")),
    )
    assert inexistente.json()["code"] == r.json()["code"]  # indistinguível de um cliente que não existe


def test_cliente_inexistente_retorna_404(seller_hub_env, client):
    r = client.get(
        "/api/v1/seller/customers/999999/suggested-sale",
        headers=_cookie(_token(role="VENDEDOR", cod_vendedor="V100")),
    )
    assert r.status_code == 404
    assert r.json()["code"] == "SLR-005"


# ------------------------------------------------------------------ ADMIN e Contratos

def test_admin_lista_vendedores_e_seleciona_qualquer_vendedor(seller_hub_env, client):
    headers = _cookie(_token(role="ADMIN"))

    r_list = client.get("/api/v1/seller/list", headers=headers)
    assert r_list.status_code == 200
    sellers = r_list.json()["data"]["sellers"]
    assert len(sellers) >= 2
    assert {s["code"] for s in sellers} >= {"V100", "V101"}

    # Sem seller_code: seleciona o primeiro vendedor ativo (V100)
    r_default = client.get("/api/v1/seller/dashboard", headers=headers)
    assert r_default.status_code == 200
    assert r_default.json()["meta"]["seller_code"] == "V100"

    # Com seller_code explícito: seleciona V101
    r_v101 = client.get("/api/v1/seller/dashboard?seller_code=V101", headers=headers)
    assert r_v101.status_code == 200
    assert r_v101.json()["meta"]["seller_code"] == "V101"
    assert r_v101.json()["data"]["seller"]["code"] == "V101"


def test_contrato_customers_suggested_sale_churn_e_cross_sell(seller_hub_env, client):
    headers = _cookie(_token(role="VENDEDOR", cod_vendedor="V100"))

    # 1. Lista de clientes com filtro q
    r_cust = client.get("/api/v1/seller/customers?q=Vida&limit=10", headers=headers)
    assert r_cust.status_code == 200
    customers = r_cust.json()["data"]["customers"]
    assert len(customers) == 1
    assert customers[0]["code"] == "1042"

    # 2. Venda sugerida do cliente 1042
    r_sug = client.get("/api/v1/seller/customers/1042/suggested-sale", headers=headers)
    assert r_sug.status_code == 200
    sug = r_sug.json()["data"]
    assert sug["customer"]["code"] == "1042"
    assert sug["summary"]["critical_count"] >= 1
    assert sug["replenishment_items"][0]["urgency"] == "CRITICO"
    assert sug["replenishment_items"][0]["days_to_stockout"] < 0
    assert len(sug["cross_sell_items"]) >= 1

    # 3. Churn
    r_churn = client.get("/api/v1/seller/churn?status=ALL", headers=headers)
    assert r_churn.status_code == 200
    churn = r_churn.json()["data"]
    assert churn["summary"]["total"] == churn["summary"]["at_risk"] + churn["summary"]["inactive"]
    assert churn["summary"]["total"] >= 2

    r_inactive = client.get("/api/v1/seller/churn?status=INACTIVE", headers=headers)
    assert r_inactive.status_code == 200
    assert all(c["status"] == "INACTIVE" for c in r_inactive.json()["data"]["customers"])

    # 4. Cross-sell da carteira
    r_xs = client.get("/api/v1/seller/cross-sell?limit=15", headers=headers)
    assert r_xs.status_code == 200
    opps = r_xs.json()["data"]["opportunities"]
    assert len(opps) >= 1
    assert "customer_code" in opps[0] and "score" in opps[0]


def test_mes_invalido_retorna_400(seller_hub_env, client):
    r = client.get(
        "/api/v1/seller/dashboard?month=2026-13",
        headers=_cookie(_token(role="ADMIN")),
    )
    assert r.status_code == 400
    assert r.json()["code"] == "SLR-001"


def test_producao_falha_fechado_503_quando_erp_indisponivel(seller_hub_env, client, monkeypatch):
    offline_service = SellerService(
        erp_repo=_AlwaysUnavailableErpRepo(),
        simulated_provider=SimulatedSellerProvider(),
        today_fn=lambda: FIXED_TODAY,
    )
    app.dependency_overrides[get_seller_service] = lambda: offline_service
    for env in ("development", "production"):
        monkeypatch.setenv("ENVIRONMENT", env)
        r = client.get(
            "/api/v1/seller/dashboard",
            headers=_cookie(_token(role="ADMIN")),
        )
        assert r.status_code == 503
        assert r.json()["code"] == "SLR-503"


# ------------------------------------------------------------------ Carteira paginada no servidor

def _clientes_pagina(client, query):
    return client.get(
        f"/api/v1/seller/customers?{query}",
        headers=_cookie(_token(role="VENDEDOR", sub="carlos@fitoherb.example", cod_vendedor="v100")),
    )


def test_carteira_paginada_devolve_so_a_pagina_e_metadados(seller_hub_env, client):
    r = _clientes_pagina(client, "page=1&page_size=2")
    assert r.status_code == 200
    data = r.json()["data"]
    assert len(data["customers"]) <= 2
    pag = data["pagination"]
    assert pag["page"] == 1 and pag["page_size"] == 2
    assert pag["total"] >= len(data["customers"])
    assert pag["total_pages"] == max(1, -(-pag["total"] // 2))
    assert isinstance(data["cities"], list)


def test_carteira_paginada_ordena_no_servidor_asc_e_desc(seller_hub_env, client):
    asc = _clientes_pagina(client, "page=1&page_size=100&sort=name&direction=asc").json()["data"]["customers"]
    desc = _clientes_pagina(client, "page=1&page_size=100&sort=name&direction=desc").json()["data"]["customers"]
    nomes = [c["name"].casefold() for c in asc]
    assert nomes == sorted(nomes)
    assert [c["name"] for c in desc] == [c["name"] for c in reversed(asc)]


def test_carteira_paginada_filtra_por_cidade_e_pagina_alem_do_fim_vai_para_a_ultima(seller_hub_env, client):
    todas = _clientes_pagina(client, "page=1&page_size=100").json()["data"]
    cidade = todas["cities"][0]
    filtrada = _clientes_pagina(client, f"page=1&page_size=100&city={cidade}").json()["data"]
    assert filtrada["customers"] and all(c["city"] == cidade for c in filtrada["customers"])
    alem = _clientes_pagina(client, "page=999&page_size=2").json()["data"]["pagination"]
    assert alem["page"] == alem["total_pages"]


def test_carteira_sem_page_mantem_o_formato_antigo(seller_hub_env, client):
    data = _clientes_pagina(client, "limit=5").json()["data"]
    assert data["pagination"] is None and data["cities"] is None
    assert len(data["customers"]) <= 5


def _get(client, path):
    return client.get(
        path,
        headers=_cookie(_token(role="VENDEDOR", sub="carlos@fitoherb.example", cod_vendedor="v100")),
    )


def test_churn_paginado_no_servidor_ordena_e_filtra_por_cidade(seller_hub_env, client):
    base = _get(client, "/api/v1/seller/churn?page=1&page_size=100").json()["data"]
    assert base["pagination"]["total"] == len(base["customers"])
    assert isinstance(base["cities"], list)
    pequena = _get(client, "/api/v1/seller/churn?page=1&page_size=2&sort=revenue&direction=desc").json()["data"]
    assert len(pequena["customers"]) <= 2
    assert pequena["pagination"]["total_pages"] == max(1, -(-pequena["pagination"]["total"] // 2))
    receitas = [c["revenue_12m"] for c in pequena["customers"]]
    assert receitas == sorted(receitas, reverse=True)
    if base["cities"]:
        cidade = base["cities"][0]
        filtrado = _get(client, f"/api/v1/seller/churn?page=1&page_size=100&city={cidade}").json()["data"]
        assert filtrado["customers"] and all(c["city"] == cidade for c in filtrado["customers"])


def test_churn_sem_page_mantem_formato_antigo(seller_hub_env, client):
    data = _get(client, "/api/v1/seller/churn").json()["data"]
    assert data["pagination"] is None and data["cities"] is None


def test_cross_sell_paginado_no_servidor_ordena_e_filtra_por_fornecedor(seller_hub_env, client):
    base = _get(client, "/api/v1/seller/cross-sell?page=1&page_size=100").json()["data"]
    assert base["pagination"]["total"] == len(base["opportunities"])
    assert isinstance(base["suppliers"], list)
    ordenado = _get(client, "/api/v1/seller/cross-sell?page=1&page_size=100&sort=price&direction=asc").json()["data"]
    precos = [o["unit_price"] for o in ordenado["opportunities"]]
    assert precos == sorted(precos)
    if base["suppliers"]:
        fornecedor = base["suppliers"][0]
        filtrado = _get(client, f"/api/v1/seller/cross-sell?page=1&page_size=100&supplier={fornecedor}").json()["data"]
        assert filtrado["opportunities"] and all(o["supplier"] == fornecedor for o in filtrado["opportunities"])


def test_cross_sell_sem_page_mantem_formato_antigo(seller_hub_env, client):
    data = _get(client, "/api/v1/seller/cross-sell").json()["data"]
    assert data["pagination"] is None and data["suppliers"] is None


def test_cross_sell_group_by_product_global(seller_hub_env, client):
    resp = _get(client, "/api/v1/seller/cross-sell?group_by=product&page=1&page_size=20")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["opportunities"] == []
    assert data["products"]
    first = data["products"][0]
    assert first["related_products_count"] == len(first["related_products"]) > 0
    assert all(r["sku"] != first["sku"] for r in first["related_products"])


@pytest.mark.parametrize(
    "caminho",
    [
        "/api/v1/dashboard/today",
        "/api/v1/dashboard/overview?period=MES&date=2026-12-11",
        "/api/v1/dashboard/orders/open",
        "/api/v1/dashboard/orders/people?period=MES&date=2026-12-11",
        "/api/v1/seller/list",
    ],
)
def test_seller_nao_alcanca_dashboard_da_empresa_nem_lista_de_vendedores(seller_hub_env, client, caminho):
    r = client.get(caminho, headers=_cookie(_token(role="VENDEDOR", cod_vendedor="V100")))
    assert r.status_code == 403


# ------------------------------------------------------------------ GERENTE e visão ALL


def test_gerente_lista_vendedores_e_acessa_dashboard_consolidado_all(seller_hub_env, client):
    headers = _cookie(_token(role="GERENTE", sub="gerente@fitoherb.example"))

    r_list = client.get("/api/v1/seller/list", headers=headers)
    assert r_list.status_code == 200
    sellers = r_list.json()["data"]["sellers"]
    assert {s["code"] for s in sellers} >= {"V100", "V101", "V102"}

    # Aceita ALL e TODOS (case-insensitive) normalizando para ALL
    for alias in ("ALL", "todos"):
        r_dash = client.get(f"/api/v1/seller/dashboard?month=2026-12&seller_code={alias}", headers=headers)
        assert r_dash.status_code == 200
        body = r_dash.json()
        assert body["meta"]["seller_code"] == "ALL"
        assert body["data"]["seller"] == {"code": "ALL", "name": "Todos os vendedores"}
        # Soma das metas e faturamentos de V100 (120k*0.57), V101 (95k*0.64), V102 (80k*0.51)
        assert body["data"]["goal"]["target"] == 295000.0
        assert body["data"]["goal"]["invoiced"] == round(120000.0 * 0.57 + 95000.0 * 0.64 + 80000.0 * 0.51, 2)
        assert body["data"]["goal"]["gap"] == round(
            body["data"]["goal"]["target"] - body["data"]["goal"]["invoiced"], 2
        )
        assert body["data"]["positivation"]["customers_total"] == 189
        assert body["data"]["positivation"]["customers_positivated"] == 98
        assert body["data"]["highlights"]["churn_at_risk_count"] >= 1
        assert body["data"]["highlights"]["churn_inactive_count"] >= 1


def test_gerente_acessa_churn_cross_sell_customers_suggested_sale_e_purchases_com_all(seller_hub_env, client):
    headers = _cookie(_token(role="GERENTE", sub="gerente@fitoherb.example"))

    # Customers consolidado (contém clientes de V100, V101 e V102 sem duplicação)
    r_cust = client.get("/api/v1/seller/customers?seller_code=ALL&page=1&page_size=50", headers=headers)
    assert r_cust.status_code == 200
    cust_codes = [c["code"] for c in r_cust.json()["data"]["customers"]]
    assert len(cust_codes) == len(set(cust_codes))
    assert {"1042", "2010", "3001"} <= set(cust_codes)

    # Churn consolidado
    r_churn = client.get("/api/v1/seller/churn?seller_code=ALL&status=ALL", headers=headers)
    assert r_churn.status_code == 200
    churn_codes = {c["code"] for c in r_churn.json()["data"]["customers"]}
    assert "1140" in churn_codes  # V100
    assert "2045" in churn_codes  # V101

    # Cross-sell consolidado
    r_xs = client.get("/api/v1/seller/cross-sell?seller_code=ALL&limit=40", headers=headers)
    assert r_xs.status_code == 200
    opps = r_xs.json()["data"]["opportunities"]
    assert len(opps) >= 1
    assert any(o["customer_code"] == "2010" for o in opps)

    # Suggested-sale de cliente de qualquer vendedor (ex: 2010 pertence a V101)
    r_sug = client.get("/api/v1/seller/customers/2010/suggested-sale?seller_code=ALL", headers=headers)
    assert r_sug.status_code == 200
    assert r_sug.json()["meta"]["seller_code"] == "ALL"
    assert r_sug.json()["data"]["customer"]["code"] == "2010"

    # Purchases de cliente de qualquer vendedor
    r_pur = client.get("/api/v1/seller/customers/2010/purchases?seller_code=ALL", headers=headers)
    assert r_pur.status_code == 200
    assert r_pur.json()["meta"]["seller_code"] == "ALL"
    assert r_pur.json()["data"]["customer"]["code"] == "2010"


def test_gerente_recebe_403_no_dashboard_executivo(seller_hub_env, client):
    r = client.get(
        "/api/v1/dashboard/overview?period=MES&date=2026-12-11",
        headers=_cookie(_token(role="GERENTE", sub="gerente@fitoherb.example")),
    )
    assert r.status_code == 403
    assert r.json()["code"] == "AUT-002"


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/seller/dashboard?seller_code=ALL",
        "/api/v1/seller/dashboard?seller_code=todos",
        "/api/v1/seller/churn?seller_code=ALL",
        "/api/v1/seller/cross-sell?seller_code=ALL",
        "/api/v1/seller/customers?seller_code=ALL",
        "/api/v1/seller/customers/1042/suggested-sale?seller_code=ALL",
        "/api/v1/seller/customers/1042/purchases?seller_code=ALL",
    ],
)
def test_vendedor_recebe_403_slr_003_ao_tentar_seller_code_all(seller_hub_env, client, path):
    r = client.get(path, headers=_cookie(_token(role="VENDEDOR", cod_vendedor="V100")))
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "SLR-003"


def test_simulated_provider_agrega_all_sem_duplicar_clientes():
    provider = SimulatedSellerProvider()
    snap_v100 = provider.get_monthly_snapshot("V100", date(2026, 12, 1), date(2026, 12, 31), FIXED_TODAY)
    snap_v101 = provider.get_monthly_snapshot("V101", date(2026, 12, 1), date(2026, 12, 31), FIXED_TODAY)
    snap_v102 = provider.get_monthly_snapshot("V102", date(2026, 12, 1), date(2026, 12, 31), FIXED_TODAY)
    snap_all = provider.get_monthly_snapshot("ALL", date(2026, 12, 1), date(2026, 12, 31), FIXED_TODAY)

    assert snap_all is not None
    assert snap_all.seller.code == "ALL"
    assert snap_all.seller.name == "Todos os vendedores"
    assert snap_all.target == round(snap_v100.target + snap_v101.target + snap_v102.target, 2)
    assert snap_all.invoiced == round(snap_v100.invoiced + snap_v101.invoiced + snap_v102.invoiced, 2)

    customers = provider.list_customers("ALL", FIXED_TODAY)
    codes = [c.code for c in customers]
    assert len(codes) == len(set(codes)) == 8
    revs = [c.revenue_90d for c in customers]
    assert revs == sorted(revs, reverse=True)
