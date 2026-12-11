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
        erp_repo=_AlwaysUnavailableErpRepo(),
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
        headers=_cookie(_token(role="SELLER", sub="carlos@fitoherb.example", cod_vendedor="v100")),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["seller_code"] == "V100"
    assert body["meta"]["data_source"] == "SIMULATED"
    assert body["data"]["seller"]["code"] == "V100"
    assert body["data"]["period"]["month"] == "2026-12"
    assert body["data"]["goal"]["target"] > 0
    assert len(body["data"]["positivation"]["by_supplier"]) > 0
    assert len(body["data"]["positivation"]["by_product"]) > 0


def test_seller_tentando_ver_outro_seller_code_recebe_403_anti_idor(seller_hub_env, client):
    headers = _cookie(_token(role="SELLER", cod_vendedor="V100"))
    for path in (
        "/api/v1/seller/dashboard?seller_code=V101",
        "/api/v1/seller/customers?seller_code=V101",
        "/api/v1/seller/churn?seller_code=V101",
        "/api/v1/seller/cross-sell?seller_code=V101",
    ):
        r = client.get(path, headers=headers)
        assert r.status_code == 403, f"Esperado 403 em {path}, recebido {r.status_code}"


def test_seller_passando_proprio_codigo_case_insensitive_recebe_200(seller_hub_env, client):
    headers = _cookie(_token(role="SELLER", cod_vendedor="V100"))
    r = client.get("/api/v1/seller/dashboard?seller_code=v100", headers=headers)
    assert r.status_code == 200
    assert r.json()["meta"]["seller_code"] == "V100"


def test_seller_sem_cod_vendedor_no_jwt_recebe_403_aut_002(seller_hub_env, client):
    for bad_cod in (None, "", "   "):
        r = client.get(
            "/api/v1/seller/dashboard",
            headers=_cookie(_token(role="SELLER", cod_vendedor=bad_cod)),
        )
        assert r.status_code == 403
        assert r.json()["code"] == "AUT-002"


def test_seller_tentando_listar_vendedores_recebe_403(seller_hub_env, client):
    r = client.get(
        "/api/v1/seller/list",
        headers=_cookie(_token(role="SELLER", cod_vendedor="V100")),
    )
    assert r.status_code == 403


def test_seller_continua_bloqueado_no_dashboard_executivo_admin(seller_hub_env, client):
    r = client.get(
        "/api/v1/dashboard/overview",
        headers=_cookie(_token(role="SELLER", cod_vendedor="V100")),
    )
    assert r.status_code == 403
    assert r.json()["code"] == "AUT-002"


def test_user_comum_recebe_403_na_area_do_vendedor(seller_hub_env, client):
    r = client.get(
        "/api/v1/seller/dashboard",
        headers=_cookie(_token(role="USER", cod_vendedor="V100")),
    )
    assert r.status_code == 403
    assert r.json()["code"] == "AUT-002"


def test_sem_token_recebe_401_na_area_do_vendedor(seller_hub_env, client):
    r = client.get("/api/v1/seller/dashboard", headers={"Accept": "application/json"})
    assert r.status_code == 401
    assert r.json()["code"] == "AUT-001"


def test_seller_tentando_ver_cliente_de_outro_vendedor_recebe_403(seller_hub_env, client):
    # Cliente 2010 pertence a V101; V100 não pode acessá-lo
    r = client.get(
        "/api/v1/seller/customers/2010/suggested-sale",
        headers=_cookie(_token(role="SELLER", cod_vendedor="V100")),
    )
    assert r.status_code == 403
    assert r.json()["code"] == "SLR-003"


def test_cliente_inexistente_retorna_404(seller_hub_env, client):
    r = client.get(
        "/api/v1/seller/customers/999999/suggested-sale",
        headers=_cookie(_token(role="SELLER", cod_vendedor="V100")),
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
    headers = _cookie(_token(role="SELLER", cod_vendedor="V100"))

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
    monkeypatch.setenv("ENVIRONMENT", "production")
    r = client.get(
        "/api/v1/seller/dashboard",
        headers=_cookie(_token(role="ADMIN")),
    )
    assert r.status_code == 503
    assert r.json()["code"] == "SLR-503"
