"""
Testes unitários e de integração do endpoint `POST /api/v1/seller/campaigns/progress`
(cálculo de progresso de campanhas, RBAC/anti-IDOR, validação e queries SQL parametrizadas).
"""
from datetime import date, timedelta
import time
import uuid

from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
import jwt
import pytest

import src.core.hub_session as hub_session
from src.api import app
from src.core.database import is_readonly_query
from src.modules.seller.api.dependencies import get_seller_service
from src.modules.seller.domain.exceptions import SellerDatabaseUnavailableError
from src.modules.seller.repository.records import SellerInfoRecord
from src.modules.seller.repository.seller_repository import SellerRepository
from src.modules.seller.repository.simulated_provider import SimulatedSellerProvider
from src.modules.seller.service.seller_service import SellerService

ISSUER = "https://api.fitoherb.example"
KID = "campaign-test-kid-1"
LOGIN_URL = "https://fitoherb.example/login"
HUB_URL = "https://fitoherb.example/admin"
PUBLIC_BASE = "https://dashboard.fitoherb.example"
FIXED_TODAY = date(2026, 12, 11)

SIGNING_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _jwks(private_key, kid=KID):
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    return {"keys": [{**jwk, "kid": kid, "use": "sig", "alg": "RS256"}]}


def _token(role="ADMIN", sub="user@fitoherb.example", cod_vendedor=None):
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": "fitoherb",
        "sub": sub,
        "name": "Teste",
        "role": role,
        "iat": now,
        "exp": now + 900,
    }
    if cod_vendedor is not None:
        claims["cod_vendedor"] = cod_vendedor
    return jwt.encode(claims, SIGNING_KEY, algorithm="RS256", headers={"kid": KID})


def _cookie(token: str) -> dict:
    return {
        "Cookie": f"fh_access={token}",
        "Accept": "application/json",
        "X-Requested-With": "XMLHttpRequest",
    }


class _FakeJwks:
    def __init__(self, doc):
        self.doc = doc

    async def __call__(self, _url):
        return self.doc


class _AlwaysUnavailableErpRepo:
    def __getattr__(self, _name):
        def _fail(*_args, **_kwargs):
            raise SellerDatabaseUnavailableError()

        return _fail


@pytest.fixture
def campaign_hub_env(monkeypatch):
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


# ------------------------------------------------------------------ RBAC & Anti-IDOR


def test_vendedor_recebe_apenas_proprio_progresso(campaign_hub_env, client):
    payload = {
        "start_date": (FIXED_TODAY - timedelta(days=90)).isoformat(),
        "end_date": FIXED_TODAY.isoformat(),
        "suppliers": ["probiotica"],
    }
    r = client.post(
        "/api/v1/seller/campaigns/progress",
        json=payload,
        headers=_cookie(_token(role="VENDEDOR", sub="carlos@fitoherb.example", cod_vendedor="v100")),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["seller_code"] == "V100"
    assert body["meta"]["data_source"] == "ERP"
    data = body["data"]
    assert data["suppliers"] == ["PROBIOTICA"]
    assert data["my_progress"] is not None
    assert data["my_progress"]["seller_code"] == "V100"
    assert data["my_progress"]["revenue"] > 0
    assert data["my_progress"]["positivation"] >= 1
    assert data["my_progress"]["units"] > 0
    assert data["sellers"] == []
    assert data["totals"] is None


def test_vendedor_sem_cod_vendedor_recebe_403(campaign_hub_env, client):
    payload = {
        "start_date": "2026-11-01",
        "end_date": "2026-12-11",
        "suppliers": ["PROBIOTICA"],
    }
    for bad_cod in (None, "", "   "):
        r = client.post(
            "/api/v1/seller/campaigns/progress",
            json=payload,
            headers=_cookie(_token(role="VENDEDOR", cod_vendedor=bad_cod)),
        )
        assert r.status_code == 403
        assert r.json()["code"] in ("AUT-002", "SLR-003")


@pytest.mark.parametrize("role", ["GERENTE", "ADMIN"])
def test_gerente_e_admin_recebem_matriz_completa_e_totais(campaign_hub_env, client, role):
    payload = {
        "start_date": (FIXED_TODAY - timedelta(days=90)).isoformat(),
        "end_date": FIXED_TODAY.isoformat(),
        "suppliers": ["PROBIOTICA"],
    }
    r = client.post(
        "/api/v1/seller/campaigns/progress",
        json=payload,
        headers=_cookie(_token(role=role, sub="gestor@fitoherb.example")),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["meta"]["seller_code"] == "ALL"
    data = body["data"]
    assert data["my_progress"] is None

    sellers = data["sellers"]
    codes = [s["seller_code"] for s in sellers]
    assert set(codes) == {"V100", "V101", "V102"}
    # Ordenado por revenue desc
    revenues = [s["revenue"] for s in sellers]
    assert revenues == sorted(revenues, reverse=True)
    # V102 não vendeu PROBIOTICA no simulado -> aparece com R$ 0
    v102 = next(s for s in sellers if s["seller_code"] == "V102")
    assert v102["revenue"] == 0.0
    assert v102["positivation"] == 0
    assert v102["units"] == 0.0

    totals = data["totals"]
    assert totals is not None
    assert totals["revenue"] == pytest.approx(round(sum(s["revenue"] for s in sellers), 2))
    assert totals["units"] == pytest.approx(round(sum(s["units"] for s in sellers), 2))
    assert totals["positivation"] > 0


def test_usuario_comum_recebe_403_no_progresso_campanha(campaign_hub_env, client):
    r = client.post(
        "/api/v1/seller/campaigns/progress",
        json={"start_date": "2026-11-01", "end_date": "2026-12-11", "suppliers": ["PROBIOTICA"]},
        headers=_cookie(_token(role="USUARIO", cod_vendedor="V100")),
    )
    assert r.status_code == 403
    assert r.json()["code"] == "AUT-002"


# ------------------------------------------------------------------ Validação de Entrada


def test_end_date_menor_que_start_date_retorna_400(campaign_hub_env, client):
    r = client.post(
        "/api/v1/seller/campaigns/progress",
        json={
            "start_date": "2026-12-10",
            "end_date": "2026-12-01",
            "suppliers": ["PROBIOTICA"],
        },
        headers=_cookie(_token(role="ADMIN")),
    )
    assert r.status_code == 400
    assert r.json()["code"] == "SLR-001"


def test_suppliers_vazio_rejeitado(campaign_hub_env, client):
    r_empty = client.post(
        "/api/v1/seller/campaigns/progress",
        json={"start_date": "2026-12-01", "end_date": "2026-12-10", "suppliers": []},
        headers=_cookie(_token(role="ADMIN")),
    )
    assert r_empty.status_code == 422

    r_blank = client.post(
        "/api/v1/seller/campaigns/progress",
        json={"start_date": "2026-12-01", "end_date": "2026-12-10", "suppliers": ["   "]},
        headers=_cookie(_token(role="ADMIN")),
    )
    assert r_blank.status_code == 400
    assert r_blank.json()["code"] == "SLR-001"


# ------------------------------------------------------------------ Repositório SQL (unitário)


def test_repository_sql_vendedor_parametrizado_e_readonly():
    captured = []

    class SpyRepo(SellerRepository):
        def _execute_readonly_sql(self, name, sql, params=()):
            assert is_readonly_query(sql)
            captured.append((name, sql, params))
            return [(1250.5, 3, 18.0)]

        def get_seller_info(self, seller_code):
            return SellerInfoRecord(code=seller_code.upper(), name="Carlos Almeida")

    repo = SpyRepo()
    res = repo.get_seller_campaign_progress(
        "v100",
        date(2026, 12, 1),
        date(2026, 12, 11),
        [" Probiotica ", "MAXINUTRI"],
    )
    assert res.seller_code == "V100"
    assert res.seller_name == "Carlos Almeida"
    assert res.revenue == 1250.5
    assert res.positivation == 3
    assert res.units == 18.0

    _, sql, params = captured[0]
    assert "v.[Cod Vendedor] = ?" in sql
    assert "v.[Data] >= ? AND v.[Data] < ?" in sql
    assert "UPPER(LTRIM(RTRIM(v.[Fornecedor]))) IN (?, ?)" in sql
    assert "v.[Qtd Venda]" in sql
    assert params == ("V100", date(2026, 12, 1), date(2026, 12, 12), "PROBIOTICA", "MAXINUTRI")


def test_repository_sql_equipe_inclui_vendedor_zerado_e_positivacao_global():
    captured = []

    class SpyRepo(SellerRepository):
        def list_sellers(self, reference_date):
            return [
                SellerInfoRecord("V100", "Carlos Almeida"),
                SellerInfoRecord("V101", "Fernanda Costa"),
                SellerInfoRecord("V102", "Rafael Nogueira"),
            ]

        def _execute_readonly_sql(self, name, sql, params=()):
            assert is_readonly_query(sql)
            captured.append((name, sql, params))
            if name == "team_campaign_progress":
                return [
                    ("V101", "Fernanda Costa", 2000.0, 4, 25.0),
                    ("V100", "Carlos Almeida", 1000.0, 3, 10.0),
                ]
            if name == "team_campaign_global_positivation":
                # 5 clientes distintos no total (menor que 4 + 3 = 7 por cliente compartilhado)
                return [(5,)]
            raise AssertionError(f"Consulta inesperada: {name}")

    repo = SpyRepo()
    sellers, totals = repo.get_team_campaign_progress(
        date(2026, 12, 1),
        date(2026, 12, 11),
        ["PROBIOTICA"],
    )
    assert [s.seller_code for s in sellers] == ["V101", "V100", "V102"]
    assert sellers[2].revenue == 0.0
    assert sellers[2].positivation == 0
    assert sellers[2].units == 0.0
    assert totals.revenue == 3000.0
    assert totals.positivation == 5
    assert totals.units == 35.0
