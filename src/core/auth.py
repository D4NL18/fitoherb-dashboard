"""
Middlewares ASGI de autenticação (módulo core de segurança).

- `AuthASGIMiddleware` (usado pelo app): escolhe o modo por `AUTH_MODE` a cada requisição.
  `hub` (padrão, ADR-012, P-200..P-209): sessão do Hub Fitoherb (JWT RS256 via JWKS), só cargo ADMIN.
  `basic` (só desenvolvimento local/rollback, P-033): HTTP Basic com usuário/senha únicos do ambiente.
- Os dois modos só atuam com `AUTH_REQUIRED=true` ou `ENVIRONMENT=production` e mantêm as mesmas isenções:
  `OPTIONS` (CORS), `GET /api/v1/pricing/health` e `POST /internal/v1/affinity-index/sync` (OIDC, ADR-009 DA-06).
"""
import asyncio
import base64
from collections import deque
import html
import ipaddress
import logging
import os
import secrets
import time
from typing import Deque, Dict, Optional, Tuple
from fastapi import Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.requests import cookie_parser

from src.core.hub_session import (
    AuthPrincipal,
    HubAuthSettings,
    InvalidSessionTokenError,
    JwksKeyProvider,
    SELLER_ROLE,
    SessionKeysUnavailableError,
    is_admin,
    is_seller_or_admin,
    is_trusted_proxy,
    login_redirect_url,
    public_origin,
    requested_url,
    verify_session_token,
)

logger = logging.getLogger(__name__)

AUTH_MAX_FAILED_ATTEMPTS = 10
AUTH_LOCKOUT_WINDOW_SECONDS = 300.0
AUTH_DELAY_AFTER_FAILURES = 3
AUTH_DELAY_STEP_SECONDS = 0.25
AUTH_MAX_PROGRESSIVE_DELAY_SECONDS = 2.0

# Rotas de máquina dispensadas do Basic/Hub: o Cloud Scheduler envia token OIDC, validado pela própria rota (ADR-009 DA-06).
# Método e caminhos exatos; qualquer outro /internal/* continua exigindo autenticação de usuário.
OIDC_EXEMPT_METHOD = "POST"
OIDC_EXEMPT_PATH = "/internal/v1/affinity-index/sync"
WARM_SNAPSHOTS_EXEMPT_PATH = "/internal/v1/cache/warm-snapshots"
OIDC_EXEMPT_PATHS = frozenset({OIDC_EXEMPT_PATH, WARM_SNAPSHOTS_EXEMPT_PATH})
HEALTH_METHOD = "GET"
HEALTH_PATH = "/api/v1/pricing/health"
SELLER_API_PREFIX = "/api/v1/seller/"
PRINCIPAL_STATE_KEY = "auth_principal"

AUTH_MODE_HUB = "hub"
AUTH_MODE_BASIC = "basic"
BEARER_PREFIX = "bearer "
NAVIGATION_METHODS = ("GET", "HEAD")
NON_NAVIGATION_PREFIXES = ("/api/", "/internal/")
NO_STORE_HEADERS = {"Cache-Control": "no-store"}

SESSION_REQUIRED_CODE = "AUT-001"
FORBIDDEN_ROLE_CODE = "AUT-002"
KEYS_UNAVAILABLE_CODE = "AUT-003"
CSRF_HEADER_CODE = "AUT-004"
CSRF_HEADER_MESSAGE = "Requisição recusada: cabeçalho X-Requested-With ausente."
CSRF_HEADER_VALUE = "XMLHttpRequest"
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
TOKEN_FROM_COOKIE = "cookie"
TOKEN_FROM_BEARER = "bearer"
SESSION_REQUIRED_MESSAGE = "Sessão ausente ou expirada. Entre pelo hub Fitoherb."
FORBIDDEN_ROLE_MESSAGE = "Sem acesso a este serviço. O Dashboard é exclusivo do cargo ADMIN."
KEYS_UNAVAILABLE_MESSAGE = "Não foi possível validar a sessão agora. Tente novamente em instantes."


def _auth_required() -> bool:
    return (
        os.getenv("AUTH_REQUIRED", "false").lower() in ("true", "1", "yes")
        or os.getenv("ENVIRONMENT", "").lower() == "production"
    )


def _is_exempt(scope: dict) -> bool:
    """OPTIONS de CORS, health de keep-alive e as rotas OIDC do Scheduler (método e caminhos exatos)."""
    method, path = scope.get("method"), scope.get("path")
    return (
        method == "OPTIONS"
        or (method == HEALTH_METHOD and path == HEALTH_PATH)
        or (method == OIDC_EXEMPT_METHOD and path in OIDC_EXEMPT_PATHS)
    )


def _set_principal(scope: dict, principal: AuthPrincipal) -> None:
    """Exposto às rotas como `request.state.auth_principal` (lido por `dashboard/api/identity.py`)."""
    scope.setdefault("state", {})[PRINCIPAL_STATE_KEY] = principal


def _last_forwarded_ip(headers: dict) -> Optional[str]:
    """Último salto do `X-Forwarded-For` (o que o proxy confiável acrescentou), se for um IP válido."""
    hops = [hop.strip() for hop in headers.get(b"x-forwarded-for", b"").decode("latin1").split(",") if hop.strip()]
    if not hops:
        return None
    try:
        return str(ipaddress.ip_address(hops[-1]))
    except ValueError:
        return None


def _lockout_key(scope: dict, headers: dict) -> Optional[str]:
    """
    Chave do lockout do Basic (S-08/S-08b). O início do `X-Forwarded-For` é do cliente; o proxy acrescenta o IP
    real no fim. `None` = não há como identificar o cliente com segurança (sem lockout por chave; só atraso).
    - par direto em `PROXIES_CONFIAVEIS`: último IP do XFF (ou o próprio par, se faltar);
    - Cloud Run (`K_SERVICE`): o par direto é o front-end do Google, compartilhado por todos; vale o último IP do XFF;
    - `PROXIES_CONFIAVEIS` configurada e par fora dela: conexão direta, vale o par;
    - fora do Cloud Run e sem `PROXIES_CONFIAVEIS`: `None` (o par pode ser um proxy desconhecido e compartilhado).
    Se um load balancer for colocado na frente do Cloud Run, o último IP passa a ser o do LB (ver ADR-012).
    """
    client = scope.get("client")
    peer = str(client[0]) if client and len(client) >= 1 and client[0] else None
    trusted_proxies = HubAuthSettings.from_env().trusted_proxies
    if is_trusted_proxy(peer, trusted_proxies):
        return _last_forwarded_ip(headers) or peer
    if os.getenv("K_SERVICE"):
        return _last_forwarded_ip(headers)
    if trusted_proxies and peer:
        return peer
    return None


async def _sleep(seconds: float) -> None:
    """Atraso progressivo (substituível nos testes)."""
    await asyncio.sleep(seconds)


def _progressive_delay(consecutive_failures: int) -> float:
    """Sem chave por cliente: nunca 429 global; a partir da 3ª falha seguida, atraso crescente até 2 s."""
    if consecutive_failures < AUTH_DELAY_AFTER_FAILURES:
        return 0.0
    steps = consecutive_failures - AUTH_DELAY_AFTER_FAILURES + 1
    return min(AUTH_MAX_PROGRESSIVE_DELAY_SECONDS, AUTH_DELAY_STEP_SECONDS * steps)


class HTTPBasicAuthASGIMiddleware:
    """
    Middleware ASGI de Autenticação HTTP Basic para ambiente de Produção (Regra P-033; ADR-009 D8).
    - Em ambiente local (AUTH_REQUIRED=false ou ENVIRONMENT!=production), o acesso é livre.
    - Em produção, solicita login e senha nativos pelo navegador (WWW-Authenticate: Basic).
    - Hardening anti-brute-force: bloqueia o cliente com HTTP 429 após 10 falhas em 5 minutos, quando ele pode
      ser identificado com segurança (`_lockout_key`); senão, nunca 429 global, só atraso progressivo até 2 s.
    - As credenciais são obtidas exclusivamente via variáveis de ambiente AUTH_USERNAME e AUTH_PASSWORD.
    - Suporta streaming SSE, arquivos estáticos e requisições OPTIONS pré-voo de CORS.
    """
    def __init__(self, app):
        self.app = app
        self._failed_attempts: Dict[str, Deque[float]] = {}
        self._unidentified_consecutive_failures = 0

    def _is_locked_out(self, client_ip: str, now: float) -> bool:
        attempts = self._failed_attempts.get(client_ip)
        if not attempts:
            return False
        cutoff = now - AUTH_LOCKOUT_WINDOW_SECONDS
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        return len(attempts) >= AUTH_MAX_FAILED_ATTEMPTS

    def _record_failure(self, client_ip: str, now: float) -> None:
        attempts = self._failed_attempts.setdefault(client_ip, deque())
        attempts.append(now)

    def _clear_failures(self, client_ip: str) -> None:
        self._failed_attempts.pop(client_ip, None)

    async def _register_failure(self, client_ip: Optional[str], now: float) -> None:
        if client_ip is not None:
            self._record_failure(client_ip, now)
            return
        self._unidentified_consecutive_failures += 1
        delay = _progressive_delay(self._unidentified_consecutive_failures)
        if delay > 0:
            await _sleep(delay)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Requisições OPTIONS (CORS preflight) sempre são liberadas
        # Healthcheck de keep-alive e rota OIDC do Cloud Scheduler liberados do HTTP Basic
        if _is_exempt(scope):
            await self.app(scope, receive, send)
            return

        if not _auth_required():
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        client_ip = _lockout_key(scope, headers)
        now = time.monotonic()

        if client_ip is not None and self._is_locked_out(client_ip, now):
            response = Response(
                content="Muitas tentativas de autenticação inválidas. Tente novamente em alguns minutos.",
                status_code=429,
                headers={"Retry-After": str(int(AUTH_LOCKOUT_WINDOW_SECONDS))},
                media_type="text/plain; charset=utf-8",
            )
            await response(scope, receive, send)
            return

        auth_header = headers.get(b"authorization", b"").decode("latin1")

        authorized = False
        username = ""
        if auth_header.startswith("Basic "):
            try:
                encoded = auth_header.split(" ", 1)[1]
                decoded = base64.b64decode(encoded).decode("utf-8")
                username, password = decoded.split(":", 1)
                expected_user = os.getenv("AUTH_USERNAME", "")
                expected_pass = os.getenv("AUTH_PASSWORD", "")
                if expected_user and expected_pass:
                    authorized = (
                        secrets.compare_digest(username, expected_user)
                        and secrets.compare_digest(password, expected_pass)
                    )
            except Exception:
                authorized = False

        if not authorized:
            if auth_header:
                await self._register_failure(client_ip, now)
            response = Response(
                content="Autenticação necessária. Insira o usuário e senha da Fitoherb.",
                status_code=401,
                headers={
                    "WWW-Authenticate": 'Basic realm="Fitoherb Pricing Predictor"',
                    "Access-Control-Expose-Headers": "WWW-Authenticate"
                },
                media_type="text/plain; charset=utf-8",
            )
            await response(scope, receive, send)
            return

        if client_ip is None:
            self._unidentified_consecutive_failures = 0
        else:
            self._clear_failures(client_ip)
        _set_principal(scope, AuthPrincipal(user_id=username, role="", method=AUTH_MODE_BASIC))
        await self.app(scope, receive, send)


_FORBIDDEN_PAGE = """<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sem acesso a este serviço</title></head>
<body style="font-family: system-ui, sans-serif; max-width: 32rem; margin: 4rem auto; padding: 0 1rem;">
<h1>Sem acesso a este serviço</h1>
<p>Seu cargo não tem permissão para abrir o Dashboard Fitoherb.</p>
<p><a href="{hub_url}">Voltar ao hub</a></p>
</body>
</html>"""

_UNAVAILABLE_PAGE = """<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8"><title>Sessão indisponível</title></head>
<body style="font-family: system-ui, sans-serif; max-width: 32rem; margin: 4rem auto; padding: 0 1rem;">
<h1>Não foi possível validar a sessão</h1>
<p>Tente novamente em instantes.</p>
</body>
</html>"""


def _is_html_navigation(scope: dict, headers: Dict[bytes, bytes]) -> bool:
    """Navegação do navegador (GET/HEAD pedindo HTML) fora de `/api/` e `/internal/`; o resto é chamada de API."""
    path = scope.get("path", "")
    accept = headers.get(b"accept", b"").decode("latin1").lower()
    return (
        scope.get("method") in NAVIGATION_METHODS
        and "text/html" in accept
        and not path.startswith(NON_NAVIGATION_PREFIXES)
    )


def _extract_session_token(headers: Dict[bytes, bytes], cookie_name: str) -> Tuple[Optional[str], Optional[str]]:
    """(token, origem). Cookie `AUTH_COOKIE_NAME` primeiro; depois `Authorization: Bearer` (servidor-a-servidor)."""
    cookie_header = headers.get(b"cookie", b"").decode("latin1")
    if cookie_header:
        token = cookie_parser(cookie_header).get(cookie_name, "").strip()
        if token:
            return token, TOKEN_FROM_COOKIE
    authorization = headers.get(b"authorization", b"").decode("latin1")
    if authorization.lower().startswith(BEARER_PREFIX):
        token = authorization[len(BEARER_PREFIX):].strip()
        return (token, TOKEN_FROM_BEARER) if token else (None, None)
    return None, None


def _violates_csrf_header(scope: dict, headers: Dict[bytes, bytes], token_source: Optional[str]) -> bool:
    """
    Contrato auth-hub §5 (S-06): com o cookie de domínio-pai `SameSite=Lax`, um subdomínio irmão consegue
    enviar POST com o cookie do ADMIN. Métodos que alteram estado exigem `X-Requested-With: XMLHttpRequest`
    (que um formulário cruzado não envia e que o CORS só libera para a allowlist). Bearer é isento.
    """
    if token_source != TOKEN_FROM_COOKIE or scope.get("method") in SAFE_METHODS:
        return False
    return headers.get(b"x-requested-with", b"").decode("latin1") != CSRF_HEADER_VALUE


class HubSessionASGIMiddleware:
    """
    Sessão do Hub Fitoherb (ADR-012; P-200..P-209). Valida o JWT RS256 via JWKS e exige `role = ADMIN`.
    - Sem token ou token inválido: navegação HTML → 302 para o login do hub com `voltar`; API → 401 JSON (AUT-001).
    - Token válido de outro cargo: 403 (página "Sem acesso a este serviço" ou JSON AUT-002), sem dados de negócio.
    - JWKS indisponível sem chave em cache: 503 (AUT-003), sem redirecionar (evita loop login ↔ serviço).
    Não lê o corpo nem embrulha `send`: streaming SSE e arquivos estáticos passam intactos.
    """

    def __init__(self, app, jwks_fetcher=None):
        self.app = app
        self._jwks_fetcher = jwks_fetcher
        self._providers: Dict[str, JwksKeyProvider] = {}

    def _provider(self, url: str) -> JwksKeyProvider:
        provider = self._providers.get(url)
        if provider is None:
            provider = JwksKeyProvider(url, fetcher=self._jwks_fetcher)
            self._providers[url] = provider
        return provider

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or _is_exempt(scope) or not _auth_required():
            await self.app(scope, receive, send)
            return

        settings = HubAuthSettings.from_env()
        headers = dict(scope.get("headers", []))
        navigation = _is_html_navigation(scope, headers)
        token, token_source = _extract_session_token(headers, settings.cookie_name)
        if token is None:
            await self._reject_unauthenticated(scope, receive, send, settings, headers, navigation, "token_ausente")
            return
        try:
            if not settings.keys_configured:
                logger.error("AUTH_JWKS_URL/AUTH_ISSUER ausentes ou inseguros (exigido https; http só em localhost)")
                raise SessionKeysUnavailableError()
            principal = await verify_session_token(token, settings, self._provider(settings.jwks_url))
        except InvalidSessionTokenError as error:
            await self._reject_unauthenticated(scope, receive, send, settings, headers, navigation, error.reason)
            return
        except SessionKeysUnavailableError:
            logger.error("Sessão do hub não validada: JWKS indisponível ou configuração inválida")
            await self._respond_unavailable(scope, receive, send, navigation)
            return

        path = scope.get("path", "")
        if path.startswith(SELLER_API_PREFIX):
            if not is_seller_or_admin(principal) or (principal.role == SELLER_ROLE and not principal.cod_vendedor):
                logger.info("Sessão do hub recusada: cargo ou vínculo de vendedor inválido na área do vendedor")
                await self._respond_forbidden(scope, receive, send, settings, navigation)
                return
        elif not is_admin(principal):
            logger.info("Sessão do hub recusada: cargo sem acesso ao dashboard")
            await self._respond_forbidden(scope, receive, send, settings, navigation)
            return

        if _violates_csrf_header(scope, headers, token_source):
            logger.info("Sessão do hub recusada: método de escrita com cookie sem X-Requested-With")
            response = JSONResponse(
                status_code=403,
                content={"error": CSRF_HEADER_MESSAGE, "code": CSRF_HEADER_CODE},
                headers=NO_STORE_HEADERS,
            )
            await response(scope, receive, send)
            return

        _set_principal(scope, principal)
        await self.app(scope, receive, send)

    async def _reject_unauthenticated(self, scope, receive, send, settings, headers, navigation, reason: str) -> None:
        logger.info("Sessão do hub ausente ou inválida (motivo=%s)", reason)
        if navigation:
            client = scope.get("client")
            origin = public_origin(settings, client[0] if client else None, headers)
            target = login_redirect_url(settings, requested_url(origin, scope) if origin else None)
            response: Response = RedirectResponse(target, status_code=302, headers=NO_STORE_HEADERS)
        else:
            response = JSONResponse(
                status_code=401,
                content={"error": SESSION_REQUIRED_MESSAGE, "code": SESSION_REQUIRED_CODE, "loginUrl": settings.login_url},
                headers={**NO_STORE_HEADERS, "WWW-Authenticate": 'Bearer realm="fitoherb"'},
            )
        await response(scope, receive, send)

    @staticmethod
    async def _respond_forbidden(scope, receive, send, settings, navigation: bool) -> None:
        if navigation:
            page = _FORBIDDEN_PAGE.format(hub_url=html.escape(settings.hub_url, quote=True))
            response: Response = HTMLResponse(page, status_code=403, headers=NO_STORE_HEADERS)
        else:
            response = JSONResponse(
                status_code=403,
                content={"error": FORBIDDEN_ROLE_MESSAGE, "code": FORBIDDEN_ROLE_CODE, "hubUrl": settings.hub_url},
                headers=NO_STORE_HEADERS,
            )
        await response(scope, receive, send)

    @staticmethod
    async def _respond_unavailable(scope, receive, send, navigation: bool) -> None:
        if navigation:
            response: Response = HTMLResponse(_UNAVAILABLE_PAGE, status_code=503, headers=NO_STORE_HEADERS)
        else:
            response = JSONResponse(
                status_code=503,
                content={"error": KEYS_UNAVAILABLE_MESSAGE, "code": KEYS_UNAVAILABLE_CODE},
                headers=NO_STORE_HEADERS,
            )
        await response(scope, receive, send)


class AuthASGIMiddleware:
    """
    Seleciona o modo de autenticação por `AUTH_MODE` a cada requisição (P-206):
    `hub` (padrão e qualquer valor desconhecido: falha fechada) ou `basic` (desenvolvimento local/rollback).
    """

    def __init__(self, app, jwks_fetcher=None):
        self._hub = HubSessionASGIMiddleware(app, jwks_fetcher=jwks_fetcher)
        self._basic = HTTPBasicAuthASGIMiddleware(app)
        self._warned_basic_in_production = False

    async def __call__(self, scope, receive, send):
        if os.getenv("AUTH_MODE", AUTH_MODE_HUB).strip().lower() == AUTH_MODE_BASIC:
            self._warn_basic_in_production()
            await self._basic(scope, receive, send)
            return
        await self._hub(scope, receive, send)

    def _warn_basic_in_production(self) -> None:
        if not self._warned_basic_in_production and os.getenv("ENVIRONMENT", "").lower() == "production":
            logger.warning("AUTH_MODE=basic em produção: use só como rollback temporário (ADR-012)")
            self._warned_basic_in_production = True
