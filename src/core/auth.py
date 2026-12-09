"""
Middleware ASGI de Autenticação HTTP Basic para ambiente de Produção (Regra P-033).
Parte do módulo core de segurança.
"""
import base64
from collections import deque
import os
import secrets
import time
from typing import Deque, Dict
from fastapi import Response

AUTH_MAX_FAILED_ATTEMPTS = 10
AUTH_LOCKOUT_WINDOW_SECONDS = 300.0

# Unica rota dispensada do Basic: o Cloud Scheduler envia token OIDC, validado pela propria rota (ADR-009 DA-06).
# Metodo e caminho exatos; qualquer outro /internal/* continua exigindo Basic.
OIDC_EXEMPT_METHOD = "POST"
OIDC_EXEMPT_PATH = "/internal/v1/affinity-index/sync"


def _extract_client_ip(scope: dict, headers: dict) -> str:
    forwarded = headers.get(b"x-forwarded-for", b"").decode("latin1").strip()
    if forwarded:
        return forwarded.split(",")[0].strip()
    client = scope.get("client")
    if client and len(client) >= 1 and client[0]:
        return str(client[0])
    return "unknown"


class HTTPBasicAuthASGIMiddleware:
    """
    Middleware ASGI de Autenticação HTTP Basic para ambiente de Produção (Regra P-033; ADR-009 D8).
    - Em ambiente local (AUTH_REQUIRED=false ou ENVIRONMENT!=production), o acesso é livre.
    - Em produção, solicita login e senha nativos pelo navegador (WWW-Authenticate: Basic).
    - Hardening anti-brute-force: bloqueia IP com HTTP 429 após 10 falhas em 5 minutos.
    - As credenciais são obtidas exclusivamente via variáveis de ambiente AUTH_USERNAME e AUTH_PASSWORD.
    - Suporta streaming SSE, arquivos estáticos e requisições OPTIONS pré-voo de CORS.
    """
    def __init__(self, app):
        self.app = app
        self._failed_attempts: Dict[str, Deque[float]] = {}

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

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Requisições OPTIONS (CORS preflight) sempre são liberadas
        if scope.get("method") == "OPTIONS":
            await self.app(scope, receive, send)
            return

        # Healthcheck de keep-alive e rota OIDC do Cloud Scheduler liberados do HTTP Basic
        if (
            (scope.get("method") == "GET" and scope.get("path") == "/api/v1/pricing/health")
            or (scope.get("method") == OIDC_EXEMPT_METHOD and scope.get("path") == OIDC_EXEMPT_PATH)
        ):
            await self.app(scope, receive, send)
            return

        auth_required = (
            os.getenv("AUTH_REQUIRED", "false").lower() in ("true", "1", "yes")
            or os.getenv("ENVIRONMENT", "").lower() == "production"
        )
        if not auth_required:
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        client_ip = _extract_client_ip(scope, headers)
        now = time.monotonic()

        if self._is_locked_out(client_ip, now):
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
                self._record_failure(client_ip, now)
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

        self._clear_failures(client_ip)
        await self.app(scope, receive, send)
