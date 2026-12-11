"""CORS por allowlist (ADR-012, S-05): nada de `*` com credenciais, nada de http remoto, caminho ou userinfo."""
import pytest
from fastapi.testclient import TestClient

from src.api import app
from src.core.cors import InvalidCorsConfigurationError, parse_cors_origins


@pytest.mark.parametrize("raw,env,expected", [
    ("", "production", []),
    ("https://dashboard.fitoherb.com.br", "production", ["https://dashboard.fitoherb.com.br"]),
    ("https://a.fitoherb.com.br, https://b.fitoherb.com.br:8443", "production",
     ["https://a.fitoherb.com.br", "https://b.fitoherb.com.br:8443"]),
    ("http://localhost:4200,http://127.0.0.1:4200", "development", ["http://localhost:4200", "http://127.0.0.1:4200"]),
])
def test_origens_validas(raw, env, expected):
    assert parse_cors_origins(raw, env) == expected


@pytest.mark.parametrize("raw,env", [
    ("*", "development"),
    ("https://*.fitoherb.com.br", "production"),
    ("http://dashboard.fitoherb.com.br", "production"),
    ("http://evil.example", "development"),
    ("https://dashboard.fitoherb.com.br/", "production"),
    ("https://dashboard.fitoherb.com.br/app", "production"),
    ("https://dashboard.fitoherb.com.br?x=1", "production"),
    ("https://user:pw@dashboard.fitoherb.com.br", "production"),
    ("https://user@dashboard.fitoherb.com.br", "production"),
    ("http://localhost:4200", "production"),
    ("http://localhost:4200", ""),
    ("dashboard.fitoherb.com.br", "production"),
    ("https://dashboard.fitoherb.com.br:99999", "production"),
])
def test_origens_invalidas_falham_na_inicializacao(raw, env):
    with pytest.raises(InvalidCorsConfigurationError):
        parse_cors_origins(raw, env)


def test_app_nao_reflete_origem_hostil_com_credenciais():
    client = TestClient(app)
    r = client.get("/api/v1/pricing/health", headers={"Origin": "https://evil.example"})
    assert r.headers.get("access-control-allow-origin") is None
    pre = client.options("/api/v1/pricing/config", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "PUT"})
    assert pre.headers.get("access-control-allow-origin") not in ("https://evil.example", "*")
