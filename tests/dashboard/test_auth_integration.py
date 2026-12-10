"""A autenticação HTTP Basic do app cobre as rotas do dashboard (sem relaxar o middleware existente)."""
import base64

from fastapi.testclient import TestClient

from src.api import app


def test_rotas_do_dashboard_exigem_basic_em_producao(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_USERNAME", "diretoria")
    monkeypatch.setenv("AUTH_PASSWORD", "senha-de-teste")
    client = TestClient(app)
    for path in ("/api/v1/dashboard/today", "/api/v1/dashboard/overview", "/api/v1/dashboard/abc/customers", "/api/v1/dashboard/goals"):
        assert client.get(path).status_code == 401, path
    assert client.put("/api/v1/dashboard/goals/2026-12", json={"value": 1}).status_code == 401
    token = base64.b64encode(b"diretoria:senha-de-teste").decode()
    ok = client.get("/api/v1/dashboard/overview?period=XX", headers={"Authorization": f"Basic {token}"})
    assert ok.status_code == 400 and ok.json()["code"] == "DSH-001"  # autenticado, rejeitado na validação (sem tocar no banco)
