"""
Allowlist de CORS vinda de `CORS_ORIGINS` (ADR-012, S-05). Com o cookie `fh_access` no domínio-pai, refletir
qualquer origem com credenciais deixaria um subdomínio irmão ler os dados do ADMIN. Configuração inválida
falha na inicialização. Em produção o SPA é servido na mesma origem, então a lista pode ficar vazia.
"""
from __future__ import annotations

import os
from typing import List
from urllib.parse import urlsplit

DEV_ENVIRONMENTS = frozenset({"development", "dev", "test", "local"})
LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1"})


class InvalidCorsConfigurationError(ValueError):
    """`CORS_ORIGINS` com curinga, http remoto, caminho, query, fragmento ou userinfo."""


def _validate_origin(origin: str, environment: str) -> str:
    if origin == "*" or "*" in origin:
        raise InvalidCorsConfigurationError("CORS_ORIGINS não aceita curinga")
    try:
        parts = urlsplit(origin)
        hostname, _port = parts.hostname, parts.port
    except ValueError as exc:
        raise InvalidCorsConfigurationError(f"origem CORS inválida: {origin[:80]}") from exc
    if not hostname or parts.username is not None or parts.password is not None:
        raise InvalidCorsConfigurationError(f"origem CORS sem host ou com userinfo: {origin[:80]}")
    if parts.path or parts.query or parts.fragment or origin.endswith("?") or origin.endswith("#"):
        raise InvalidCorsConfigurationError(f"origem CORS não pode ter caminho, query ou fragmento: {origin[:80]}")
    is_local = hostname in LOCAL_HOSTS
    if is_local and environment not in DEV_ENVIRONMENTS:
        raise InvalidCorsConfigurationError("origem localhost só é aceita com ENVIRONMENT de desenvolvimento")
    if parts.scheme != "https" and not (parts.scheme == "http" and is_local):
        raise InvalidCorsConfigurationError(f"origem CORS precisa ser https: {origin[:80]}")
    return origin


def parse_cors_origins(raw: str, environment: str) -> List[str]:
    """Lista separada por vírgula; vazia = nenhuma origem cruzada (mesma origem continua funcionando)."""
    env = (environment or "").strip().lower()
    origins = [item.strip() for item in (raw or "").split(",") if item.strip()]
    return [_validate_origin(origin, env) for origin in origins]


def cors_origins_from_env() -> List[str]:
    return parse_cors_origins(os.getenv("CORS_ORIGINS", ""), os.getenv("ENVIRONMENT", ""))
