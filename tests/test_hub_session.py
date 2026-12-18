"""
Sessão do Hub Fitoherb no dashboard (ADR-012; P-200..P-209). Chaves RSA geradas no teste e JWKS falso:
nenhum teste usa rede. Tokens e e-mails são sintéticos.
"""
import asyncio
import base64
import json
import logging
import time
import uuid
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

import src.core.hub_session as hub_session
from src.api import app
from src.core.auth import AuthASGIMiddleware, HubSessionASGIMiddleware
from src.core.hub_session import (
    JWKS_CACHE_SECONDS,
    JWKS_MAX_AGE_SECONDS,
    JWKS_RETRY_INTERVAL_SECONDS,
    JwksKeyProvider,
)
from src.modules.dashboard.api.identity import current_user

ISSUER = "https://api.fitoherb.example"
KID = "chave-teste-1"
LOGIN_URL = "https://fitoherb.example/login"
HUB_URL = "https://fitoherb.example/admin"
PUBLIC_BASE = "https://dashboard.fitoherb.example"
PROTECTED_API = "/api/v1/pricing/config"
HTML_ACCEPT = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"}
API_ACCEPT = {"Accept": "application/json, text/plain, */*"}


def _new_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


SIGNING_KEY = _new_key()
OTHER_KEY = _new_key()


def _jwks(private_key, kid=KID):
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key(), as_dict=True)
    return {"keys": [{**jwk, "kid": kid, "use": "sig", "alg": "RS256"}]}


def _token(role="ADMIN", sub="admin@fitoherb.example", key=SIGNING_KEY, kid=KID, iss=ISSUER, aud="fitoherb", exp_delta=900, **extra):
    now = int(time.time())
    claims = {"iss": iss, "aud": aud, "sub": sub, "name": "Pessoa Teste", "role": role, "iat": now, "exp": now + exp_delta, **extra}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": kid})


class FakeJwks:
    def __init__(self, document):
        self.document, self.calls = document, 0

    async def __call__(self, url):
        self.calls += 1
        if isinstance(self.document, Exception):
            raise self.document
        return self.document


@pytest.fixture
def hub_env(monkeypatch):
    """Modo hub em produção, com JWKS falso e URL de JWKS única (o cache do app é por URL)."""
    fake = FakeJwks(_jwks(SIGNING_KEY))
    monkeypatch.setattr(hub_session, "fetch_jwks", fake)
    monkeypatch.delenv("AUTH_MODE", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    monkeypatch.setenv("AUTH_JWKS_URL", f"https://api.fitoherb.example/.well-known/jwks.json?t={uuid.uuid4()}")
    monkeypatch.setenv("AUTH_ISSUER", ISSUER)
    monkeypatch.setenv("AUTH_LOGIN_URL", LOGIN_URL)
    monkeypatch.setenv("AUTH_HUB_URL", HUB_URL)
    monkeypatch.setenv("PUBLIC_BASE_URL", PUBLIC_BASE)
    monkeypatch.delenv("PROXIES_CONFIAVEIS", raising=False)
    monkeypatch.delenv("AUTH_COOKIE_NAME", raising=False)
    return fake


@pytest.fixture
def client():
    return TestClient(app, follow_redirects=False)


def _cookie(token, name="fh_access"):
    return {"Cookie": f"{name}={token}"}


# ------------------------------------------------------------------ cargos (P-201)

def test_admin_com_cookie_recebe_200(hub_env, client):
    assert client.get(PROTECTED_API, headers={**API_ACCEPT, **_cookie(_token())}).status_code == 200


def test_admin_com_bearer_recebe_200(hub_env, client):
    r = client.get(PROTECTED_API, headers={"Authorization": f"Bearer {_token()}"})
    assert r.status_code == 200


@pytest.mark.parametrize("role", ["USER", "SELLER", "", "admin"])
def test_cargo_sem_acesso_recebe_403_json_sem_dados(hub_env, client, role):
    r = client.get(PROTECTED_API, headers={**API_ACCEPT, **_cookie(_token(role=role))})
    assert r.status_code == 403
    assert r.json() == {
        "error": "Sem acesso a este serviço. O Dashboard é exclusivo do cargo ADMIN.",
        "code": "AUT-002",
        "hubUrl": HUB_URL,
    }


@pytest.mark.parametrize("role", ["USER", "SELLER"])
def test_cargo_sem_acesso_navegando_recebe_pagina_sem_acesso(hub_env, client, role):
    r = client.get("/dashboard", headers={**HTML_ACCEPT, **_cookie(_token(role=role, cod_vendedor="V01"))})
    assert r.status_code == 403
    assert r.headers["content-type"].startswith("text/html")
    assert "Sem acesso a este serviço" in r.text and f'href="{HUB_URL}"' in r.text
    assert r.headers["cache-control"] == "no-store"


def test_admin_herdado_nao_vale_so_a_claim_role(hub_env, client):
    r = client.get(PROTECTED_API, headers=_cookie(_token(role="USER", authorities=["ROLE_ADMIN"])))
    assert r.status_code == 403


def test_helpers_de_cargo_para_admin_gerente_e_vendedor():
    admin = hub_session.AuthPrincipal(user_id="a@fitoherb.example", role=hub_session.ADMIN_ROLE, method="hub")
    gerente = hub_session.AuthPrincipal(user_id="g@fitoherb.example", role=hub_session.MANAGER_ROLE, method="hub")
    vendedor = hub_session.AuthPrincipal(
        user_id="v@fitoherb.example", role=hub_session.SELLER_ROLE, method="hub", cod_vendedor="V100"
    )
    usuario = hub_session.AuthPrincipal(user_id="u@fitoherb.example", role="USUARIO", method="hub")

    assert hub_session.is_admin(admin) is True
    assert hub_session.is_admin(gerente) is False
    assert hub_session.is_admin(vendedor) is False

    assert hub_session.is_manager_or_admin(admin) is True
    assert hub_session.is_manager_or_admin(gerente) is True
    assert hub_session.is_manager_or_admin(vendedor) is False
    assert hub_session.is_manager_or_admin(usuario) is False

    assert hub_session.is_seller_or_admin(admin) is True
    assert hub_session.is_seller_or_admin(gerente) is True
    assert hub_session.is_seller_or_admin(vendedor) is True
    assert hub_session.is_seller_or_admin(usuario) is False


# ------------------------------------------------------------------ sem sessão (P-202, P-203)

def test_api_sem_cookie_recebe_401_json_padronizado(hub_env, client):
    r = client.get(PROTECTED_API, headers=API_ACCEPT)
    assert r.status_code == 401
    assert r.json() == {"error": "Sessão ausente ou expirada. Entre pelo hub Fitoherb.", "code": "AUT-001", "loginUrl": LOGIN_URL}
    assert r.headers["www-authenticate"].lower().startswith("bearer")
    assert r.headers["cache-control"] == "no-store"


def test_navegacao_sem_cookie_redireciona_302_com_voltar_completo(hub_env, client):
    r = client.get("/financeiro?mes=2026-11&x=a b", headers=HTML_ACCEPT)
    assert r.status_code == 302
    location = r.headers["location"]
    assert location.startswith(LOGIN_URL + "?voltar=")
    assert location == LOGIN_URL + "?voltar=https%3A%2F%2Fdashboard.fitoherb.example%2Ffinanceiro%3Fmes%3D2026-11%26x%3Da%2520b"
    assert parse_qs(urlsplit(location).query)["voltar"] == [f"{PUBLIC_BASE}/financeiro?mes=2026-11&x=a%20b"]


def test_voltar_ignora_x_forwarded_sem_proxy_confiavel(hub_env, client):
    headers = {**HTML_ACCEPT, "X-Forwarded-Host": "evil.example", "X-Forwarded-Proto": "http"}
    location = client.get("/dashboard", headers=headers).headers["location"]
    assert "evil.example" not in location
    assert location.endswith("voltar=https%3A%2F%2Fdashboard.fitoherb.example%2Fdashboard")


def test_voltar_usa_x_forwarded_com_proxy_confiavel_so_sem_public_base_url(hub_env, client, monkeypatch):
    monkeypatch.setenv("PROXIES_CONFIAVEIS", "testclient")
    assert "dashboard.fitoherb.example" in client.get("/dashboard", headers={**HTML_ACCEPT, "X-Forwarded-Host": "x.example"}).headers["location"]
    monkeypatch.delenv("PUBLIC_BASE_URL")
    headers = {**HTML_ACCEPT, "X-Forwarded-Host": "dashboard.fitoherb.com.br", "X-Forwarded-Proto": "https"}
    location = client.get("/dashboard", headers=headers).headers["location"]
    assert location.endswith("voltar=https%3A%2F%2Fdashboard.fitoherb.com.br%2Fdashboard")


def test_voltar_recusa_x_forwarded_malformado_mesmo_com_proxy(hub_env, client, monkeypatch):
    monkeypatch.setenv("PROXIES_CONFIAVEIS", "*")
    headers = {**HTML_ACCEPT, "X-Forwarded-Host": "evil.example/@x", "X-Forwarded-Proto": "javascript"}
    location = client.get("/dashboard", headers=headers).headers["location"]
    assert "evil" not in location and "dashboard.fitoherb.example" in location


def test_sem_origem_publica_configurada_redireciona_sem_voltar(hub_env, client, monkeypatch):
    monkeypatch.delenv("PUBLIC_BASE_URL")
    r = client.get("/dashboard", headers=HTML_ACCEPT)
    assert r.status_code == 302 and r.headers["location"] == LOGIN_URL


def test_url_longa_volta_so_para_a_raiz(hub_env, client):
    location = client.get("/dashboard?f=" + "a" * 3000, headers=HTML_ACCEPT).headers["location"]
    assert location == LOGIN_URL + "?voltar=https%3A%2F%2Fdashboard.fitoherb.example%2F"


def test_post_e_api_nunca_redirecionam(hub_env, client):
    assert client.post("/dashboard", headers=HTML_ACCEPT).status_code == 401
    assert client.get("/api/v1/dashboard/today", headers=HTML_ACCEPT).status_code == 401


# ------------------------------------------------------------------ tokens inválidos (P-200)

def _b64(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def _alg_none_token():
    now = int(time.time())
    header = _b64({"alg": "none", "typ": "JWT", "kid": KID})
    payload = _b64({"iss": ISSUER, "aud": "fitoherb", "sub": "x@y", "role": "ADMIN", "iat": now, "exp": now + 900})
    return f"{header}.{payload}."


def _hs256_token():
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": "fitoherb", "sub": "x@y", "role": "ADMIN", "iat": now, "exp": now + 900}
    return jwt.encode(claims, "segredo-compartilhado-com-32-bytes-ou-mais", algorithm="HS256", headers={"kid": KID})


@pytest.mark.parametrize(
    "token_factory",
    [
        lambda: _token(key=OTHER_KEY),  # assinatura forjada (outra chave, mesmo kid)
        _alg_none_token,
        _hs256_token,
        lambda: _token(exp_delta=-3600),  # expirado
        lambda: _token(iss="https://api-qa.fitoherb.example"),  # token de QA em produção
        lambda: _token(aud="outro-servico"),
        lambda: _token(kid="kid-desconhecido"),
        lambda: "nao-e-um-jwt",
    ],
    ids=["forjado", "alg-none", "hs256", "expirado", "issuer-qa", "aud-errada", "kid-desconhecido", "malformado"],
)
def test_token_invalido_recebe_401(hub_env, client, token_factory):
    r = client.get(PROTECTED_API, headers={**API_ACCEPT, **_cookie(token_factory())})
    assert r.status_code == 401 and r.json()["code"] == "AUT-001"


def test_token_sem_exp_recebe_401(hub_env, client):
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": "fitoherb", "sub": "x@y", "role": "ADMIN", "iat": now}
    token = jwt.encode(claims, SIGNING_KEY, algorithm="RS256", headers={"kid": KID})
    assert client.get(PROTECTED_API, headers=_cookie(token)).status_code == 401


def test_nome_do_cookie_configuravel(hub_env, client, monkeypatch):
    monkeypatch.setenv("AUTH_COOKIE_NAME", "fh_access_qa")
    assert client.get(PROTECTED_API, headers=_cookie(_token())).status_code == 401
    assert client.get(PROTECTED_API, headers=_cookie(_token(), "fh_access_qa")).status_code == 200


def test_jwks_indisponivel_responde_503_sem_redirecionar(hub_env, client):
    hub_env.document = ConnectionError("sem rede")
    r = client.get(PROTECTED_API, headers=_cookie(_token()))
    assert r.status_code == 503 and r.json()["code"] == "AUT-003"
    assert client.get("/dashboard", headers={**HTML_ACCEPT, **_cookie(_token())}).status_code == 503


def test_jwks_nao_configurado_responde_503(hub_env, client, monkeypatch):
    monkeypatch.delenv("AUTH_JWKS_URL")
    assert client.get(PROTECTED_API, headers=_cookie(_token())).status_code == 503


# ------------------------------------------------------------------ isenções mantidas (P-205)

def test_scheduler_oidc_continua_isento_do_middleware(hub_env, client):
    r = client.post("/internal/v1/affinity-index/sync", headers={"Authorization": "Bearer token-oidc-falso"})
    assert r.status_code != 403 and r.json().get("code") != "AUT-001"
    # a rota responde pelo próprio verificador OIDC (401 próprio sem AFFINITY_SYNC_* configurado)
    assert "AUT-" not in r.text


def test_outras_rotas_internas_exigem_sessao(hub_env, client):
    assert client.get("/internal/v1/affinity-index/sync").json()["code"] == "AUT-001"
    assert client.post("/internal/v1/outra").json()["code"] == "AUT-001"


def test_options_e_health_continuam_livres(hub_env, client):
    assert client.options(PROTECTED_API).status_code != 401
    assert client.get("/api/v1/pricing/health").status_code == 200


def test_ambiente_local_sem_auth_required_continua_livre(hub_env, client, monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    assert client.get(PROTECTED_API).status_code == 200


# ------------------------------------------------------------------ modo basic por flag (P-206)

def test_modo_basic_continua_funcionando_quando_ligado(hub_env, client, monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "basic")
    monkeypatch.setenv("AUTH_USERNAME", "dev")
    monkeypatch.setenv("AUTH_PASSWORD", "senha-dev")
    assert client.get(PROTECTED_API, headers=_cookie(_token())).status_code == 401  # cookie do hub não vale no basic
    basic = base64.b64encode(b"dev:senha-dev").decode()
    assert client.get(PROTECTED_API, headers={"Authorization": f"Basic {basic}"}).status_code == 200


def test_modo_desconhecido_falha_fechado_no_hub(hub_env, client, monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "qualquer")
    monkeypatch.setenv("AUTH_USERNAME", "dev")
    monkeypatch.setenv("AUTH_PASSWORD", "senha-dev")
    basic = base64.b64encode(b"dev:senha-dev").decode()
    assert client.get(PROTECTED_API, headers={"Authorization": f"Basic {basic}"}).status_code == 401
    assert client.get(PROTECTED_API, headers=_cookie(_token())).status_code == 200


# ------------------------------------------------------------------ logs (P-207)

def test_nenhum_token_email_ou_url_em_log(hub_env, client, caplog):
    caplog.set_level(logging.DEBUG)
    tokens = [_token(), _token(role="SELLER", sub="vendedor@fitoherb.example"), _token(key=OTHER_KEY), _token(exp_delta=-3600)]
    for token in tokens:
        client.get(PROTECTED_API, headers=_cookie(token))
        client.get("/financeiro?mes=2026-11", headers={**HTML_ACCEPT, "Authorization": f"Bearer {token}"})
    # só os logs da aplicação (o httpx do TestClient registra a própria URL de teste)
    text = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("src"))
    assert "Sessão do hub" in text
    for token in tokens:
        assert token not in text and token.split(".")[2] not in text
    assert "vendedor@fitoherb.example" not in text and "admin@fitoherb.example" not in text
    assert "mes=2026-11" not in text


# ------------------------------------------------------------------ identidade e JWKS (P-204, P-200)

def _identity_app(fetcher):
    mini = FastAPI()

    @mini.get("/api/v1/quem")
    def quem(request: Request):
        return {"user": current_user(request)}

    mini.add_middleware(HubSessionASGIMiddleware, jwks_fetcher=fetcher)
    return TestClient(mini)


def test_updated_by_usa_o_email_do_token(hub_env):
    client = _identity_app(FakeJwks(_jwks(SIGNING_KEY)))
    r = client.get("/api/v1/quem", headers=_cookie(_token(sub="diretoria@fitoherb.example")))
    assert r.json() == {"user": "diretoria@fitoherb.example"}


def test_updated_by_ignora_basic_forjado_no_modo_hub(hub_env):
    client = _identity_app(FakeJwks(_jwks(SIGNING_KEY)))
    forged = base64.b64encode(b"impostor:x").decode()
    r = client.get("/api/v1/quem", headers={**_cookie(_token(sub="admin@fitoherb.example")), "Authorization": f"Basic {forged}"})
    assert r.json() == {"user": "admin@fitoherb.example"}


def test_updated_by_sem_autenticacao_local_e_local(monkeypatch):
    monkeypatch.setenv("AUTH_REQUIRED", "false")
    monkeypatch.setenv("ENVIRONMENT", "development")
    client = _identity_app(FakeJwks(_jwks(SIGNING_KEY)))
    assert client.get("/api/v1/quem").json() == {"user": "local"}


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def test_jwks_fica_em_cache_por_5_minutos_e_refaz_em_kid_novo():
    fetcher, clock = FakeJwks(_jwks(SIGNING_KEY)), FakeClock()
    provider = JwksKeyProvider("https://x/jwks", fetcher=fetcher, clock=clock)
    asyncio.run(provider.get_key(KID))
    clock.now += 60
    asyncio.run(provider.get_key(KID))
    assert fetcher.calls == 1  # dentro do cache
    fetcher.document = {"keys": _jwks(SIGNING_KEY)["keys"] + _jwks(OTHER_KEY, kid="chave-2")["keys"]}
    asyncio.run(provider.get_key("chave-2"))  # kid novo → refaz uma vez
    assert fetcher.calls == 2
    with pytest.raises(hub_session.InvalidSessionTokenError):
        asyncio.run(provider.get_key("kid-inexistente"))  # dentro de 30 s do último fetch: não refaz
    assert fetcher.calls == 2
    clock.now += JWKS_CACHE_SECONDS
    asyncio.run(provider.get_key(KID))
    assert fetcher.calls == 3  # cache expirado


def test_jwks_mantem_chaves_antigas_se_o_refetch_falhar():
    fetcher, clock = FakeJwks(_jwks(SIGNING_KEY)), FakeClock()
    provider = JwksKeyProvider("https://x/jwks", fetcher=fetcher, clock=clock)
    asyncio.run(provider.get_key(KID))
    fetcher.document = TimeoutError()
    clock.now += JWKS_CACHE_SECONDS
    assert asyncio.run(provider.get_key(KID)) is not None


def test_jwks_ignora_chaves_nao_rsa_ou_de_outro_alg():
    valid = _jwks(SIGNING_KEY)["keys"][0]
    doc = {"keys": [{"kty": "oct", "kid": "h", "k": "c2VncmVkbw"}, {**valid, "kid": "x", "alg": "RS512"}, valid]}
    provider = JwksKeyProvider("https://x/jwks", fetcher=FakeJwks(doc), clock=FakeClock())
    for kid in ("h", "x"):
        with pytest.raises(hub_session.InvalidSessionTokenError):
            asyncio.run(provider.get_key(kid))


# ------------------------------------------------------------------ parse robusto (S-01)

def test_pyjwt_fixado_na_versao_corrigida():
    assert "PyJWT[crypto]==2.15.1" in Path("requirements.txt").read_text(encoding="utf-8")


def test_header_muito_aninhado_recebe_401_e_nao_500(hub_env):
    client = TestClient(app, raise_server_exceptions=False)
    header = base64.urlsafe_b64encode(("[" * 3000 + "]" * 3000).encode()).rstrip(b"=").decode()
    token = f"{header}.{_b64({})}.c2ln"
    assert len(token) <= hub_session.MAX_TOKEN_LENGTH
    assert client.get(PROTECTED_API, headers=_cookie(token)).status_code == 401


@pytest.mark.parametrize("error", [ValueError("x"), TypeError("x"), RecursionError("x"), OverflowError("x")])
@pytest.mark.parametrize("target", ["get_unverified_header", "decode"])
def test_erros_inesperados_do_parse_viram_401(hub_env, monkeypatch, error, target):
    def boom(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(hub_session.jwt, target, boom)
    client = TestClient(app, raise_server_exceptions=False)
    r = client.get(PROTECTED_API, headers=_cookie(_token()))
    assert r.status_code == 401 and r.json()["code"] == "AUT-001"


# ------------------------------------------------------------------ JWKS em falha (B2, S-02)

class SlowFailingJwks(FakeJwks):
    """Falha depois de ceder o loop, para que as chamadas concorrentes realmente disputem o lock."""

    async def __call__(self, url):
        self.calls += 1
        await asyncio.sleep(0)
        raise ConnectionError("JWKS fora do ar")


def test_falha_do_jwks_com_chaves_em_cache_nao_refaz_fetch_por_requisicao_concorrente():
    clock = FakeClock()
    ok = FakeJwks(_jwks(SIGNING_KEY))
    provider = JwksKeyProvider("https://x/jwks", fetcher=ok, clock=clock)
    asyncio.run(provider.get_key(KID))
    failing = SlowFailingJwks(None)
    provider._fetcher = failing
    clock.now += JWKS_CACHE_SECONDS + 1

    async def many():
        return await asyncio.gather(*(provider.get_key(KID) for _ in range(20)))

    assert all(key is not None for key in asyncio.run(many()))  # chaves antigas continuam valendo
    assert failing.calls == 1
    clock.now += JWKS_RETRY_INTERVAL_SECONDS - 1
    asyncio.run(provider.get_key(KID))
    assert failing.calls == 1  # dentro de 30 s da tentativa que falhou
    clock.now += 1
    asyncio.run(provider.get_key(KID))
    assert failing.calls == 2  # passados 30 s, tenta de novo uma vez


def test_falha_no_cold_start_tenta_de_novo_so_a_cada_30_s():
    clock = FakeClock()
    failing = FakeJwks(ConnectionError("fora do ar"))
    provider = JwksKeyProvider("https://x/jwks", fetcher=failing, clock=clock)
    for _ in range(50):
        with pytest.raises(hub_session.SessionKeysUnavailableError):
            asyncio.run(provider.get_key(KID))
    assert failing.calls == 1
    clock.now += JWKS_RETRY_INTERVAL_SECONDS
    with pytest.raises(hub_session.SessionKeysUnavailableError):
        asyncio.run(provider.get_key(KID))
    assert failing.calls == 2


def test_chaves_sem_atualizacao_por_24h_deixam_de_valer_e_respondem_503():
    clock = FakeClock()
    fetcher = FakeJwks(_jwks(SIGNING_KEY))
    provider = JwksKeyProvider("https://x/jwks", fetcher=fetcher, clock=clock)
    asyncio.run(provider.get_key(KID))
    fetcher.document = ConnectionError("fora do ar")
    clock.now += JWKS_MAX_AGE_SECONDS - 1
    assert asyncio.run(provider.get_key(KID)) is not None
    clock.now += 1
    with pytest.raises(hub_session.SessionKeysUnavailableError):
        asyncio.run(provider.get_key(KID))
    fetcher.document = _jwks(SIGNING_KEY)  # o JWKS volta: as chaves voltam a valer
    clock.now += JWKS_RETRY_INTERVAL_SECONDS
    assert asyncio.run(provider.get_key(KID)) is not None


def test_chaves_vencidas_viram_503_na_api(hub_env, monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(hub_session, "_now", clock)
    client = TestClient(app)
    assert client.get(PROTECTED_API, headers=_cookie(_token())).status_code == 200
    hub_env.document = ConnectionError("fora do ar")
    clock.now += JWKS_MAX_AGE_SECONDS
    r = client.get(PROTECTED_API, headers=_cookie(_token()))
    assert r.status_code == 503 and r.json()["code"] == "AUT-003"


# ------------------------------------------------------------------ JWKS malformado (S-03)

@pytest.mark.parametrize("bad", [
    {"kty": "RSA", "kid": "ruim", "n": "!!!", "e": "AQAB"},
    {"kty": "RSA", "kid": "ruim", "n": 123, "e": "AQAB"},
    {"kty": "RSA", "kid": "ruim"},
    {"kty": "RSA", "kid": "ruim", "n": "AQAB", "e": None},
])
def test_jwk_malformado_nao_descarta_as_chaves_validas(bad):
    doc = {"keys": [bad, _jwks(SIGNING_KEY)["keys"][0]]}
    provider = JwksKeyProvider("https://x/jwks", fetcher=FakeJwks(doc), clock=FakeClock())
    assert asyncio.run(provider.get_key(KID)) is not None
    with pytest.raises(hub_session.InvalidSessionTokenError):
        asyncio.run(provider.get_key("ruim"))


@pytest.mark.parametrize("doc", [{"keys": 5}, {"keys": None}, {"keys": {"a": 1}}, ["x"], "x", {"keys": []}])
def test_documento_jwks_invalido_sem_chaves_previas_responde_503(hub_env, doc):
    hub_env.document = doc
    r = TestClient(app, raise_server_exceptions=False).get(PROTECTED_API, headers=_cookie(_token()))
    assert r.status_code == 503 and r.json()["code"] == "AUT-003"


@pytest.mark.parametrize("doc", [{"keys": []}, {"keys": 5}, {"keys": [{"kty": "RSA", "kid": "x", "n": "!"}]}])
def test_documento_jwks_vazio_ou_invalido_mantem_as_chaves_anteriores(doc):
    clock = FakeClock()
    fetcher = FakeJwks(_jwks(SIGNING_KEY))
    provider = JwksKeyProvider("https://x/jwks", fetcher=fetcher, clock=clock)
    asyncio.run(provider.get_key(KID))
    fetcher.document = doc
    clock.now += JWKS_CACHE_SECONDS
    assert asyncio.run(provider.get_key(KID)) is not None
    assert fetcher.calls == 2


# ------------------------------------------------------------------ JWKS só por https (S-04)

@pytest.mark.parametrize("url", [
    "http://api.fitoherb.com.br/.well-known/jwks.json",
    "http://169.254.169.254/x",
    "file:///etc/passwd",
    "https://user:pw@api.fitoherb.com.br/jwks.json",
    "api.fitoherb.com.br/jwks.json",
])
def test_jwks_inseguro_nao_e_buscado_e_responde_503(hub_env, monkeypatch, url):
    monkeypatch.setenv("AUTH_JWKS_URL", url)
    r = TestClient(app).get(PROTECTED_API, headers=_cookie(_token()))
    assert r.status_code == 503 and hub_env.calls == 0


def test_issuer_inseguro_responde_503(hub_env, monkeypatch):
    monkeypatch.setenv("AUTH_ISSUER", "http://api.fitoherb.com.br")
    assert TestClient(app).get(PROTECTED_API, headers=_cookie(_token(iss="http://api.fitoherb.com.br"))).status_code == 503


@pytest.mark.parametrize("url,ok", [
    ("https://api.fitoherb.com.br/.well-known/jwks.json", True),
    ("http://localhost:8080/.well-known/jwks.json", True),
    ("http://127.0.0.1:8080/.well-known/jwks.json", True),
    ("http://localhost.evil.example/jwks.json", False),
    ("ftp://api.fitoherb.com.br/jwks.json", False),
    ("", False),
])
def test_regra_de_url_segura(url, ok):
    assert hub_session.is_secure_auth_url(url) is ok


# ------------------------------------------------------------------ CSRF com cookie (S-06)

def _probe():
    inner = FastAPI()

    @inner.api_route("/api/v1/x", methods=["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE"])
    def x():
        return {"ok": True}

    return TestClient(AuthASGIMiddleware(inner, jwks_fetcher=FakeJwks(_jwks(SIGNING_KEY))), raise_server_exceptions=False)


XRW = {"X-Requested-With": "XMLHttpRequest"}


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
def test_cookie_em_metodo_que_altera_estado_exige_x_requested_with(hub_env, method):
    client = _probe()
    r = client.request(method, "/api/v1/x", headers=_cookie(_token()), content=b"{}")
    assert r.status_code == 403
    assert r.json() == {"error": "Requisição recusada: cabeçalho X-Requested-With ausente.", "code": "AUT-004"}
    assert client.request(method, "/api/v1/x", headers={**_cookie(_token()), **XRW}, content=b"{}").status_code == 200
    wrong = client.request(method, "/api/v1/x", headers={**_cookie(_token()), "X-Requested-With": "fetch"}, content=b"{}")
    assert wrong.status_code == 403


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE"])
def test_bearer_fica_isento_do_csrf(hub_env, method):
    r = _probe().request(method, "/api/v1/x", headers={"Authorization": f"Bearer {_token()}"}, content=b"{}")
    assert r.status_code == 200


def test_leitura_com_cookie_nao_exige_x_requested_with(hub_env):
    assert _probe().get("/api/v1/x", headers=_cookie(_token())).status_code == 200


def test_sem_sessao_continua_401_antes_do_csrf(hub_env):
    assert _probe().post("/api/v1/x").status_code == 401


def test_scheduler_oidc_continua_isento_mesmo_sem_x_requested_with(hub_env, client):
    r = client.post("/internal/v1/affinity-index/sync", headers=_cookie(_token()))
    assert "AUT-" not in r.text


@pytest.mark.parametrize("peer,proxies,trusted", [
    ("10.0.0.5", "10.0.0.5", True),
    ("10.0.0.5", "10.0.0.0/8", True),
    ("35.191.4.1", "35.191.0.0/16,130.211.0.0/22", True),
    ("8.8.8.8", "10.0.0.0/8", False),
    ("testclient", "testclient", True),
    ("x", "*", True),
    (None, "*", False),
    ("10.0.0.5", "", False),
    ("10.0.0.5", "lixo/99", False),
])
def test_regra_de_proxy_confiavel(peer, proxies, trusted):
    names = frozenset(p.strip() for p in proxies.split(",") if p.strip())
    assert hub_session.is_trusted_proxy(peer, names) is trusted
