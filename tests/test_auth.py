"""
Testes automatizados para Autenticação HTTP Basic em Produção (Regra P-033).
Valida que:
1. No ambiente local (AUTH_REQUIRED=false), nenhuma credencial é solicitada.
2. No ambiente de produção (AUTH_REQUIRED=true / ENVIRONMENT=production), credenciais válidas do .env são exigidas.
3. Tentativas sem autenticação ou com credenciais inválidas recebem HTTP 401 com cabeçalho WWW-Authenticate.
"""
import base64
import os
import pytest
from fastapi.testclient import TestClient

from src.api import app


@pytest.fixture(autouse=True)
def _modo_basic(monkeypatch):
    """Este arquivo cobre o modo Basic (P-033), que desde o ADR-012 só vale com AUTH_MODE=basic."""
    monkeypatch.setenv("AUTH_MODE", "basic")


@pytest.fixture
def client():
    return TestClient(app)


def test_auth_bypassed_in_local_environment(client, monkeypatch):
    """Garante que em ambiente de desenvolvimento local não há bloqueio ou pedido de login."""
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    monkeypatch.setenv("ENVIRONMENT", "development")

    response = client.get("/api/v1/pricing/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_auth_enforced_in_production_unauthorized(client, monkeypatch):
    """Garante que em produção requisição sem cabeçalho Authorization recebe 401 com WWW-Authenticate."""
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_USERNAME", "testuser")
    monkeypatch.setenv("AUTH_PASSWORD", "testpass")

    response = client.get("/api/v1/pricing/config")
    assert response.status_code == 401
    assert "WWW-Authenticate" in response.headers
    assert 'Basic realm="Fitoherb Pricing Predictor"' in response.headers["WWW-Authenticate"]


def test_auth_enforced_in_production_wrong_credentials(client, monkeypatch):
    """Garante que em produção credenciais incorretas recebem 401."""
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_USERNAME", "testuser")
    monkeypatch.setenv("AUTH_PASSWORD", "testpass")

    wrong_auth = base64.b64encode(b"wronguser:wrongpass").decode("utf-8")
    response = client.get(
        "/api/v1/pricing/config",
        headers={"Authorization": f"Basic {wrong_auth}"}
    )
    assert response.status_code == 401
    assert "WWW-Authenticate" in response.headers


def test_auth_enforced_in_production_success(client, monkeypatch):
    """Garante que em produção credenciais corretas são aceitas com 200 OK."""
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_USERNAME", "testuser")
    monkeypatch.setenv("AUTH_PASSWORD", "testpass")

    valid_auth = base64.b64encode(b"testuser:testpass").decode("utf-8")
    response = client.get(
        "/api/v1/pricing/config",
        headers={"Authorization": f"Basic {valid_auth}"}
    )
    assert response.status_code == 200


def test_auth_health_endpoint_always_allowed(client, monkeypatch):
    """Garante que GET /api/v1/pricing/health passe sem 401 mesmo em produção para probes/keep-alive."""
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_USERNAME", "testuser")
    monkeypatch.setenv("AUTH_PASSWORD", "testpass")

    response = client.get("/api/v1/pricing/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_auth_options_preflight_always_allowed(client, monkeypatch):
    """Garante que requisições CORS OPTIONS passem sem 401 mesmo em produção."""
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")

    response = client.options("/api/v1/pricing/predict")
    # OPTIONS não deve ser bloqueado com 401
    assert response.status_code != 401


def test_auth_bruteforce_rate_limit_blocks_after_threshold(monkeypatch):
    """Hardening ADR-009 D8: bloqueia IP com HTTP 429 após exceder tentativas inválidas."""
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_USERNAME", "testuser")
    monkeypatch.setenv("AUTH_PASSWORD", "testpass")

    # S-08: a chave do lockout é o par direto (o XFF do cliente não conta sem proxy confiável)
    monkeypatch.delenv("PROXIES_CONFIAVEIS", raising=False)
    client = TestClient(app, client=("203.0.113.55", 50000))
    wrong_auth = base64.b64encode(b"attacker:wrong").decode("utf-8")
    headers = {"Authorization": f"Basic {wrong_auth}", "X-Forwarded-For": "198.18.0.1"}
    for _ in range(10):
        resp = client.get("/api/v1/pricing/config", headers=headers)
        assert resp.status_code == 401

    blocked = client.get("/api/v1/pricing/config", headers=headers)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers



# ------------------------------------------------------------------ chave do lockout (S-08)

def _basic_prod(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_USERNAME", "testuser")
    monkeypatch.setenv("AUTH_PASSWORD", "testpass")
    monkeypatch.delenv("PROXIES_CONFIAVEIS", raising=False)


WRONG = {"Authorization": "Basic " + base64.b64encode(b"attacker:wrong").decode()}


def test_trocar_x_forwarded_for_nao_contorna_o_lockout(monkeypatch):
    """Sem proxy confiável, a chave é o par direto (scope["client"]); o XFF do cliente é ignorado."""
    _basic_prod(monkeypatch)
    client = TestClient(app, client=("198.51.100.10", 40000))
    for i in range(10):
        assert client.get("/api/v1/pricing/config", headers={**WRONG, "X-Forwarded-For": f"10.0.0.{i}"}).status_code == 401
    assert client.get("/api/v1/pricing/config", headers={**WRONG, "X-Forwarded-For": "10.9.9.9"}).status_code == 429


def test_com_proxy_confiavel_a_chave_e_o_ultimo_ip_do_xff(monkeypatch):
    """O GFE acrescenta o IP real no fim do XFF; o início é controlado pelo cliente."""
    _basic_prod(monkeypatch)
    monkeypatch.setenv("PROXIES_CONFIAVEIS", "198.51.100.0/24")
    client = TestClient(app, client=("198.51.100.20", 40000))
    for i in range(10):
        headers = {**WRONG, "X-Forwarded-For": f"1.1.1.{i}, 203.0.113.77"}
        assert client.get("/api/v1/pricing/config", headers=headers).status_code == 401
    assert client.get("/api/v1/pricing/config", headers={**WRONG, "X-Forwarded-For": "9.9.9.9, 203.0.113.77"}).status_code == 429
    other = client.get("/api/v1/pricing/config", headers={**WRONG, "X-Forwarded-For": "203.0.113.77, 203.0.113.78"})
    assert other.status_code == 401  # outro cliente real não é bloqueado
