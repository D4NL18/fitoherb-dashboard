"""Pseudonimização por HMAC-SHA256 (condição C-1 do parecer LGPD): código de cliente (Curva ABC) e de vendedor (ranking).
A chave vem de DASHBOARD_PSEUDONYM_KEY (Secret Manager em produção). Sem ela, a chave fixa de desenvolvimento só vale
quando ENVIRONMENT está EXPLICITAMENTE em DEV_ENVIRONMENTS (fail-closed); em qualquer outro caso (produção, ausente ou
digitado errado) usa-se uma chave efêmera por processo. A chave é resolvida uma vez (cache) com aviso único."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
from functools import lru_cache

logger = logging.getLogger(__name__)

ENV_KEY_NAME = "DASHBOARD_PSEUDONYM_KEY"
ENV_NAME_VARIABLE = "ENVIRONMENT"
DEV_FALLBACK_KEY = b"fitoherb-dashboard-dev-only-key"  # NÃO usar em produção: definir DASHBOARD_PSEUDONYM_KEY
DEV_ENVIRONMENTS = frozenset({"development", "dev", "test", "local"})
PSEUDONYM_LENGTH = 16
SELLER_DOMAIN = "seller:"  # prefixo de domínio: o mesmo código numérico de vendedor e de cliente gera pseudônimos distintos
CUSTOMER_DOMAIN = ""


@lru_cache(maxsize=1)
def _ephemeral_key() -> bytes:
    return secrets.token_bytes(32)


@lru_cache(maxsize=8)
def _key_for(configured: str, environment: str) -> bytes:
    """Resolve a chave para a configuração dada; o cache garante um único aviso por configuração (e não um por item)."""
    if configured:
        return configured.encode("utf-8")
    if environment in DEV_ENVIRONMENTS:
        return DEV_FALLBACK_KEY
    logger.warning(
        "%s ausente fora de ambiente de desenvolvimento: usando chave efêmera (pseudônimos mudam a cada reinício).",
        ENV_KEY_NAME,
    )
    return _ephemeral_key()


def _resolve_key() -> bytes:
    configured = os.getenv(ENV_KEY_NAME, "").strip()
    environment = os.getenv(ENV_NAME_VARIABLE, "").strip().lower()
    return _key_for(configured, environment)


def pseudonymize(code: object, domain: str = CUSTOMER_DOMAIN) -> str:
    """Hash HMAC-SHA256 truncado de `domain + code`; estável com a mesma chave, irreversível sem ela."""
    digest = hmac.new(_resolve_key(), f"{domain}{code}".encode("utf-8"), hashlib.sha256).hexdigest()
    return digest[:PSEUDONYM_LENGTH]


def pseudonymize_seller(seller_code: object) -> str:
    """Pseudônimo do código de vendedor (domínio `seller:`), usado como `RankingItem.key`."""
    return pseudonymize(seller_code, SELLER_DOMAIN)
