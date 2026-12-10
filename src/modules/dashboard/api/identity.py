"""Identidade de quem grava a meta (`updatedBy`), definida pelo middleware de autenticação (ADR-012, P-204)."""
from __future__ import annotations

from fastapi import Request

from src.core.auth import PRINCIPAL_STATE_KEY
from src.core.hub_session import MAX_PRINCIPAL_ID_LENGTH

ANONYMOUS_USER = "local"  # sem autenticação ativa (dev com AUTH_REQUIRED=false)


def current_user(request: Request) -> str:
    """
    E-mail (`sub`) da sessão do hub já validada; no modo Basic, o usuário do Basic. Cabeçalhos da requisição
    nunca são relidos aqui: só vale o que o middleware validou (um Basic forjado não altera `updatedBy`).
    """
    principal = getattr(request.state, PRINCIPAL_STATE_KEY, None)
    user_id = getattr(principal, "user_id", "") or ""
    return user_id.strip()[:MAX_PRINCIPAL_ID_LENGTH] or ANONYMOUS_USER
