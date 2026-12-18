"""A autenticação do app cobre as rotas do dashboard: sessão do hub só ADMIN (ADR-012) e Basic por flag (P-033)."""
import base64

from fastapi.testclient import TestClient

from src.api import app
from tests.test_hub_session import _cookie, _token, hub_env  # noqa: F401 (fixture)

DASHBOARD_GETS = ("/api/v1/dashboard/today", "/api/v1/dashboard/overview", "/api/v1/dashboard/abc/customers", "/api/v1/dashboard/goals")


def test_rotas_do_dashboard_exigem_sessao_admin_do_hub(hub_env):  # noqa: F811
    client = TestClient(app)
    for path in DASHBOARD_GETS:
        assert client.get(path).status_code == 401, path
        assert client.get(path, headers=_cookie(_token(role="USUARIO"))).status_code == 403, path
        assert client.get(path, headers=_cookie(_token(role="VENDEDOR"))).status_code == 403, path
        assert client.get(path, headers=_cookie(_token(role="GERENTE"))).status_code == 403, path
    assert client.put("/api/v1/dashboard/goals/2026-12", json={"value": 1}).status_code == 401
    assert client.put("/api/v1/dashboard/goals/2026-12", json={"value": 1}, headers=_cookie(_token(role="USUARIO"))).status_code == 403
    ok = client.get("/api/v1/dashboard/overview?period=XX", headers=_cookie(_token()))
    assert ok.status_code == 400 and ok.json()["code"] == "DSH-001"  # autenticado, rejeitado na validação (sem tocar no banco)


def test_rotas_do_dashboard_exigem_basic_em_producao_no_modo_basic(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "basic")
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_USERNAME", "diretoria")
    monkeypatch.setenv("AUTH_PASSWORD", "senha-de-teste")
    client = TestClient(app)
    for path in DASHBOARD_GETS:
        assert client.get(path).status_code == 401, path
    assert client.put("/api/v1/dashboard/goals/2026-12", json={"value": 1}).status_code == 401
    token = base64.b64encode(b"diretoria:senha-de-teste").decode()
    ok = client.get("/api/v1/dashboard/overview?period=XX", headers={"Authorization": f"Basic {token}"})
    assert ok.status_code == 400 and ok.json()["code"] == "DSH-001"  # autenticado, rejeitado na validação (sem tocar no banco)
