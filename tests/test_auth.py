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

import src.core.auth as auth_module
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

    # S-08b: no Cloud Run (K_SERVICE) a chave é o último IP do XFF, acrescentado pelo Google
    monkeypatch.delenv("PROXIES_CONFIAVEIS", raising=False)
    monkeypatch.setenv("K_SERVICE", "fitoherb-dashboard")
    wrong_auth = base64.b64encode(b"attacker:wrong").decode("utf-8")
    headers = {"Authorization": f"Basic {wrong_auth}", "X-Forwarded-For": "198.18.0.1, 203.0.113.55"}
    client = TestClient(app)
    for _ in range(10):
        resp = client.get("/api/v1/pricing/config", headers=headers)
        assert resp.status_code == 401

    blocked = client.get("/api/v1/pricing/config", headers=headers)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers



# ------------------------------------------------------------------ chave do lockout (S-08, S-08b)

def _basic_prod(monkeypatch, k_service=None, proxies=None):
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_USERNAME", "testuser")
    monkeypatch.setenv("AUTH_PASSWORD", "testpass")
    for name, value in (("K_SERVICE", k_service), ("PROXIES_CONFIAVEIS", proxies)):
        if value is None:
            monkeypatch.delenv(name, raising=False)
        else:
            monkeypatch.setenv(name, value)


WRONG = {"Authorization": "Basic " + base64.b64encode(b"attacker:wrong").decode()}
RIGHT = {"Authorization": "Basic " + base64.b64encode(b"testuser:testpass").decode()}
CONFIG = "/api/v1/pricing/config"
CLOUD_RUN_FRONTEND = ("169.254.1.1", 40000)  # par direto compartilhado por todos os clientes


@pytest.fixture
def delays(monkeypatch):
    recorded = []

    async def fake_sleep(seconds):
        recorded.append(seconds)

    monkeypatch.setattr(auth_module, "_sleep", fake_sleep)
    return recorded


def test_cloud_run_admin_legitimo_nao_e_bloqueado_pelas_falhas_de_outro_cliente(monkeypatch, delays):
    _basic_prod(monkeypatch, k_service="fitoherb-dashboard")
    client = TestClient(app, client=CLOUD_RUN_FRONTEND)
    attacker = {**WRONG, "X-Forwarded-For": "198.51.100.66"}
    for _ in range(10):
        assert client.get(CONFIG, headers=attacker).status_code == 401
    assert client.get(CONFIG, headers=attacker).status_code == 429
    assert client.get(CONFIG, headers={**RIGHT, "X-Forwarded-For": "203.0.113.10"}).status_code == 200
    assert delays == []  # cliente identificado: lockout por chave, sem atraso


def test_cloud_run_xff_forjado_no_inicio_nao_escapa_do_lockout(monkeypatch, delays):
    _basic_prod(monkeypatch, k_service="fitoherb-dashboard")
    client = TestClient(app, client=CLOUD_RUN_FRONTEND)
    for i in range(10):
        forged = {**WRONG, "X-Forwarded-For": f"10.0.0.{i}, 198.51.100.77"}
        assert client.get(CONFIG, headers=forged).status_code == 401
    assert client.get(CONFIG, headers={**WRONG, "X-Forwarded-For": "1.2.3.4, 198.51.100.77"}).status_code == 429
    assert client.get(CONFIG, headers={**RIGHT, "X-Forwarded-For": "1.2.3.4, 198.51.100.77"}).status_code == 429


def test_cloud_run_sem_xff_nao_gera_429_global(monkeypatch, delays):
    _basic_prod(monkeypatch, k_service="fitoherb-dashboard")
    client = TestClient(app, client=CLOUD_RUN_FRONTEND)
    for _ in range(15):
        assert client.get(CONFIG, headers=WRONG).status_code == 401
    assert client.get(CONFIG, headers=RIGHT).status_code == 200
    assert delays and max(delays) <= 2.0


def test_sem_k_service_e_sem_proxy_nunca_ha_429_global_so_atraso_progressivo(monkeypatch, delays):
    _basic_prod(monkeypatch)
    client = TestClient(app, client=("198.51.100.30", 40000))
    assert client.get(CONFIG, headers=RIGHT).status_code == 200  # zera falhas deixadas por outros testes no app
    for i in range(25):
        assert client.get(CONFIG, headers={**WRONG, "X-Forwarded-For": f"10.0.0.{i}"}).status_code == 401
    assert delays[:3] == [0.25, 0.5, 0.75]  # a partir da 3ª falha seguida
    assert max(delays) == 2.0 and len(delays) == 23
    assert client.get(CONFIG, headers=RIGHT).status_code == 200  # nunca bloqueia o login de todos
    delays.clear()
    client.get(CONFIG, headers=WRONG)
    assert delays == []  # o sucesso zera a sequência


def test_com_proxy_confiavel_a_chave_e_o_ultimo_ip_do_xff(monkeypatch, delays):
    """O proxy acrescenta o IP real no fim do XFF; o início é controlado pelo cliente."""
    _basic_prod(monkeypatch, proxies="198.51.100.0/24")
    client = TestClient(app, client=("198.51.100.20", 40000))
    for i in range(10):
        headers = {**WRONG, "X-Forwarded-For": f"1.1.1.{i}, 203.0.113.77"}
        assert client.get(CONFIG, headers=headers).status_code == 401
    assert client.get(CONFIG, headers={**WRONG, "X-Forwarded-For": "9.9.9.9, 203.0.113.77"}).status_code == 429
    other = client.get(CONFIG, headers={**WRONG, "X-Forwarded-For": "203.0.113.77, 203.0.113.78"})
    assert other.status_code == 401  # outro cliente real não é bloqueado


def test_com_proxies_configurados_e_par_direto_fora_deles_a_chave_e_o_par(monkeypatch, delays):
    _basic_prod(monkeypatch, proxies="10.0.0.0/8")
    client = TestClient(app, client=("198.51.100.40", 40000))
    for i in range(10):
        assert client.get(CONFIG, headers={**WRONG, "X-Forwarded-For": f"10.1.1.{i}"}).status_code == 401
    assert client.get(CONFIG, headers={**WRONG, "X-Forwarded-For": "10.9.9.9"}).status_code == 429
