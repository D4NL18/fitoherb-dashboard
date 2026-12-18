"""
Sessão do Hub Fitoherb (ADR-012; regras P-200..P-209): validação do JWT RS256 emitido por `api.fitoherb.com.br`.

O serviço só tem a chave pública (JWKS); nunca emite tokens. O token chega no cookie `AUTH_COOKIE_NAME`
(padrão `fh_access`) ou em `Authorization: Bearer`. Nada aqui registra o token, o e-mail ou a URL pedida em log.
"""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, FrozenSet, Optional
from urllib.parse import quote, urlsplit

import httpx
import jwt
from jwt import PyJWK

logger = logging.getLogger(__name__)

TOKEN_ALGORITHM = "RS256"
TOKEN_AUDIENCE = "fitoherb"
REQUIRED_CLAIMS = ("exp", "iat", "iss", "aud", "sub")
CLOCK_SKEW_SECONDS = 30
JWKS_CACHE_SECONDS = 300.0
JWKS_RETRY_INTERVAL_SECONDS = 30.0  # intervalo mínimo entre tentativas de fetch (sucesso ou falha)
JWKS_MAX_AGE_SECONDS = 24 * 3600.0  # chaves sem atualização há 24 h deixam de valer (revogação no hub)
JWKS_FETCH_TIMEOUT_SECONDS = 3.0
MAX_TOKEN_LENGTH = 8192
MAX_RETURN_URL_LENGTH = 2048
MAX_PRINCIPAL_ID_LENGTH = 254
ADMIN_ROLE = "ADMIN"
MANAGER_ROLE = "GERENTE"
SELLER_ROLE = "VENDEDOR"

DEFAULT_COOKIE_NAME = "fh_access"
DEFAULT_LOGIN_URL = "https://fitoherb.com.br/login"
DEFAULT_HUB_URL = "https://fitoherb.com.br/admin"
TRUST_ALL_PROXIES = "*"
ENCODE_URI_COMPONENT_SAFE = "-_.!~*'()"
_FORWARDED_HOST = re.compile(r"^[A-Za-z0-9.-]{1,253}(:\d{1,5})?$")
_ALLOWED_SCHEMES = ("http", "https")
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1"})
# Erros que o parse de um token forjado pode lançar fora da hierarquia do PyJWT (header aninhado, números enormes…)
TOKEN_PARSE_ERRORS = (jwt.PyJWTError, ValueError, TypeError, RecursionError, OverflowError)

JwksFetcher = Callable[[str], Awaitable[Dict[str, Any]]]


class InvalidSessionTokenError(Exception):
    """Token ausente, malformado, com assinatura/alg/iss/aud inválidos ou expirado (HTTP 401, AUT-001)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class SessionKeysUnavailableError(Exception):
    """JWKS não configurado ou inacessível: não dá para validar nenhum token (HTTP 503, AUT-003)."""


@dataclass(frozen=True)
class AuthPrincipal:
    """Quem fez a requisição. `user_id` é o `sub` (e-mail) no modo hub ou o usuário no modo Basic."""

    user_id: str
    role: str
    method: str  # "hub" | "basic"
    cod_vendedor: Optional[str] = None


@dataclass(frozen=True)
class HubAuthSettings:
    """Configuração lida do ambiente a cada requisição (permite troca por env sem reiniciar nos testes)."""

    jwks_url: str
    issuer: str
    cookie_name: str
    login_url: str
    hub_url: str
    public_base_url: str
    trusted_proxies: FrozenSet[str]

    @property
    def keys_configured(self) -> bool:
        """JWKS e issuer presentes e seguros; senão nenhum token é validado (503 AUT-003)."""
        return is_secure_auth_url(self.jwks_url) and is_secure_auth_url(self.issuer)

    @classmethod
    def from_env(cls) -> "HubAuthSettings":
        proxies = os.getenv("PROXIES_CONFIAVEIS", "")
        return cls(
            jwks_url=os.getenv("AUTH_JWKS_URL", "").strip(),
            issuer=os.getenv("AUTH_ISSUER", "").strip(),
            cookie_name=os.getenv("AUTH_COOKIE_NAME", "").strip() or DEFAULT_COOKIE_NAME,
            login_url=os.getenv("AUTH_LOGIN_URL", "").strip() or DEFAULT_LOGIN_URL,
            hub_url=os.getenv("AUTH_HUB_URL", "").strip() or DEFAULT_HUB_URL,
            public_base_url=os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/"),
            trusted_proxies=frozenset(p.strip() for p in proxies.split(",") if p.strip()),
        )


async def fetch_jwks(url: str) -> Dict[str, Any]:
    """Busca o JWKS publicado pelo backend (sem cookies, sem seguir redirect, timeout curto)."""
    async with httpx.AsyncClient(timeout=JWKS_FETCH_TIMEOUT_SECONDS, follow_redirects=False) as client:
        response = await client.get(url, headers={"Accept": "application/json"})
        response.raise_for_status()
        return response.json()


def _now() -> float:
    """Relógio monotônico do cache (substituível nos testes)."""
    return time.monotonic()


class JwksKeyProvider:
    """
    Cache em memória das chaves públicas por `kid` (P-209):
    - atualiza a cada 5 min; `kid` desconhecido também força atualização;
    - no máximo 1 tentativa de fetch a cada 30 s, com sucesso ou falha (queda do JWKS ou `kid` aleatório
      não viram uma tentativa por requisição);
    - falha mantém as chaves anteriores, mas só por até 24 h desde a última atualização; depois, 503.
    """

    def __init__(self, url: str, fetcher: Optional[JwksFetcher] = None, clock: Optional[Callable[[], float]] = None):
        self._url = url
        self._fetcher = fetcher
        self._clock = clock
        self._keys: Dict[str, Any] = {}
        self._fetched_at: Optional[float] = None  # último fetch bem-sucedido
        self._last_attempt: Optional[float] = None
        self._lock = asyncio.Lock()

    def _time(self) -> float:
        return self._clock() if self._clock else _now()

    async def get_key(self, kid: str) -> Any:
        now = self._time()
        if self._needs_refresh(now, kid):
            await self._refresh(now)
        if self._fetched_at is None or now - self._fetched_at >= JWKS_MAX_AGE_SECONDS:
            self._keys = {}
            raise SessionKeysUnavailableError()
        key = self._keys.get(kid)
        if key is None:
            raise InvalidSessionTokenError("kid_desconhecido")
        return key

    def _needs_refresh(self, now: float, kid: str) -> bool:
        if self._last_attempt is not None and now - self._last_attempt < JWKS_RETRY_INTERVAL_SECONDS:
            return False
        return self._fetched_at is None or now - self._fetched_at >= JWKS_CACHE_SECONDS or kid not in self._keys

    async def _refresh(self, now: float) -> None:
        async with self._lock:
            if self._last_attempt is not None and now - self._last_attempt < JWKS_RETRY_INTERVAL_SECONDS:
                return  # outra corrotina acabou de tentar
            self._last_attempt = now
            fetcher = self._fetcher or fetch_jwks
            try:
                keys = _parse_jwks(await fetcher(self._url))
            except Exception as exc:  # rede, HTTP != 2xx, JSON inválido ou documento fora do formato
                logger.warning("JWKS do hub indisponível (%s)", type(exc).__name__)
                return  # mantém as chaves anteriores
            if not keys:
                logger.warning("JWKS do hub sem nenhuma chave RS256 válida; chaves anteriores mantidas")
                return
            self._keys = keys
            self._fetched_at = self._time()


class InvalidJwksDocumentError(ValueError):
    """Documento JWKS sem a lista `keys`."""


def _parse_jwks(document: Any) -> Dict[str, Any]:
    """Chaves RSA de assinatura RS256 por `kid`. Um JWK malformado é ignorado sem descartar os demais."""
    jwks = document.get("keys") if isinstance(document, dict) else None
    if not isinstance(jwks, list):
        raise InvalidJwksDocumentError("JWKS sem lista 'keys'")
    keys: Dict[str, Any] = {}
    for jwk in jwks:
        if not isinstance(jwk, dict) or jwk.get("kty") != "RSA" or not isinstance(jwk.get("kid"), str) or not jwk["kid"]:
            continue
        if jwk.get("alg", TOKEN_ALGORITHM) != TOKEN_ALGORITHM or jwk.get("use", "sig") != "sig":
            continue
        try:
            keys[jwk["kid"]] = PyJWK(jwk, algorithm=TOKEN_ALGORITHM).key
        except Exception as exc:  # PyJWK lança PyJWTError, ValueError, TypeError… conforme o campo inválido
            logger.warning("Chave do JWKS ignorada por formato inválido (kid=%s, %s)", jwk["kid"][:16], type(exc).__name__)
    return keys


async def verify_session_token(token: str, settings: HubAuthSettings, provider: JwksKeyProvider) -> AuthPrincipal:
    """Valida assinatura RS256, `iss`, `aud`, `exp` e `sub`. Qualquer outro `alg` (none, HS256…) é recusado."""
    if not token or len(token) > MAX_TOKEN_LENGTH:
        raise InvalidSessionTokenError("token_ausente_ou_grande")
    try:
        header = jwt.get_unverified_header(token)  # NOSONAR S5659: só lê o header (kid/alg) para escolher a chave; a assinatura é verificada no jwt.decode abaixo
    except TOKEN_PARSE_ERRORS as exc:
        raise InvalidSessionTokenError("token_malformado") from exc
    if not isinstance(header, dict) or header.get("alg") != TOKEN_ALGORITHM:
        raise InvalidSessionTokenError("alg_recusado")
    kid = header.get("kid")
    if not isinstance(kid, str) or not kid:
        raise InvalidSessionTokenError("kid_ausente")
    key = await provider.get_key(kid)
    try:
        claims = jwt.decode(
            token,
            key=key,
            algorithms=[TOKEN_ALGORITHM],
            audience=TOKEN_AUDIENCE,
            issuer=settings.issuer,
            leeway=CLOCK_SKEW_SECONDS,
            options={"require": list(REQUIRED_CLAIMS)},
        )
    except jwt.ExpiredSignatureError as exc:
        raise InvalidSessionTokenError("expirado") from exc
    except TOKEN_PARSE_ERRORS as exc:
        raise InvalidSessionTokenError("assinatura_ou_claims_invalidos") from exc
    subject, role = claims.get("sub"), claims.get("role")
    if not isinstance(subject, str) or not subject.strip() or len(subject) > MAX_PRINCIPAL_ID_LENGTH:
        raise InvalidSessionTokenError("sub_invalido")
    raw_seller_code = claims.get("cod_vendedor")
    cod_vendedor: Optional[str] = None
    if isinstance(raw_seller_code, str):
        normalized = raw_seller_code.strip().upper()
        cod_vendedor = normalized or None
    elif isinstance(raw_seller_code, int) and not isinstance(raw_seller_code, bool):
        cod_vendedor = str(raw_seller_code).strip().upper() or None
    return AuthPrincipal(
        user_id=subject.strip(),
        role=role if isinstance(role, str) else "",
        method="hub",
        cod_vendedor=cod_vendedor,
    )


def is_admin(principal: AuthPrincipal) -> bool:
    """Só a claim `role` decide (contrato §1): o dashboard é exclusivo do cargo ADMIN (P-201)."""
    return principal.role == ADMIN_ROLE


def is_seller_or_admin(principal: AuthPrincipal) -> bool:
    """Autoriza ADMIN, GERENTE ou VENDEDOR exclusivamente nas rotas da Área do Vendedor (/api/v1/seller/*)."""
    return principal.role in (ADMIN_ROLE, MANAGER_ROLE, SELLER_ROLE)


def is_manager_or_admin(principal: AuthPrincipal) -> bool:
    """Autoriza ADMIN ou GERENTE (visão gerencial/consolidada na Área do Vendedor)."""
    return principal.role in (ADMIN_ROLE, MANAGER_ROLE)


def is_secure_auth_url(url: str) -> bool:
    """`https://` com host e sem userinfo; `http://` só para localhost/127.0.0.1 (S-04: MITM injetaria chave)."""
    try:
        parts = urlsplit(url)
        hostname = parts.hostname
    except ValueError:
        return False
    if not hostname or parts.username is not None or parts.password is not None:
        return False
    return parts.scheme == "https" or (parts.scheme == "http" and hostname in LOCAL_HOSTS)


def encode_uri_component(value: str) -> str:
    """Equivalente ao `encodeURIComponent` do JavaScript."""
    return quote(value, safe=ENCODE_URI_COMPONENT_SAFE)


def is_trusted_proxy(peer: Optional[str], trusted_proxies: FrozenSet[str]) -> bool:
    """
    O par direto da conexão está em `PROXIES_CONFIAVEIS`? Aceita IP/nome exato, rede CIDR (ex.: faixas do
    front-end do Google) ou `*`. Entradas inválidas são ignoradas.
    """
    if not peer or not trusted_proxies:
        return False
    if TRUST_ALL_PROXIES in trusted_proxies or peer in trusted_proxies:
        return True
    try:
        address = ipaddress.ip_address(peer)
    except ValueError:
        return False
    for entry in trusted_proxies:
        if "/" not in entry:
            continue
        try:
            if address in ipaddress.ip_network(entry, strict=False):
                return True
        except ValueError:
            continue
    return False


def public_origin(settings: HubAuthSettings, client_ip: Optional[str], headers: Dict[bytes, bytes]) -> Optional[str]:
    """
    Origem pública do serviço (P-203). `PUBLIC_BASE_URL` tem prioridade; `X-Forwarded-Proto/Host` só valem
    sem ela e quando o par direto é um proxy de `PROXIES_CONFIAVEIS` (que também serve à chave do lockout do
    Basic: confiar no proxy para o IP não abre o `voltar`). Sem nenhuma das duas: `None`.
    """
    base = settings.public_base_url
    parts = urlsplit(base) if base else None
    if parts and parts.scheme in _ALLOWED_SCHEMES and parts.netloc and "@" not in parts.netloc:
        return f"{parts.scheme}://{parts.netloc}"
    if is_trusted_proxy(client_ip, settings.trusted_proxies):
        proto = headers.get(b"x-forwarded-proto", b"").decode("latin1").split(",")[0].strip().lower()
        host = headers.get(b"x-forwarded-host", b"").decode("latin1").split(",")[0].strip()
        if proto in _ALLOWED_SCHEMES and _FORWARDED_HOST.match(host):
            return f"{proto}://{host}"
    return None


def requested_url(origin: str, scope: dict) -> str:
    """URL completa pedida (caminho e query como chegaram). Acima de 2.048 caracteres, volta só à raiz."""
    raw_path = scope.get("raw_path") or quote(scope.get("path", "/")).encode("latin1")
    path = raw_path.decode("latin1")
    if not path.startswith("/") or path.startswith("//"):
        path = "/"
    query = (scope.get("query_string") or b"").decode("latin1")
    url = f"{origin}{path}" + (f"?{query}" if query else "")
    return url if len(url) <= MAX_RETURN_URL_LENGTH else f"{origin}/"


def login_redirect_url(settings: HubAuthSettings, return_url: Optional[str]) -> str:
    """`{AUTH_LOGIN_URL}?voltar=<encodeURIComponent(url)>`; sem origem pública confiável, sem `voltar`."""
    if not return_url:
        return settings.login_url
    separator = "&" if "?" in settings.login_url else "?"
    return f"{settings.login_url}{separator}voltar={encode_uri_component(return_url)}"
