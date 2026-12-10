"""Identidade do usuário autenticado por HTTP Basic (o middleware ASGI já validou as credenciais)."""
from __future__ import annotations

import base64
import binascii

from fastapi import Request

ANONYMOUS_USER = "local"  # sem Authorization (dev com AUTH_REQUIRED=false)
MAX_USERNAME_LENGTH = 60


def current_user(request: Request) -> str:
    """Usuário do cabeçalho Authorization Basic; apenas o nome (nunca a senha) é usado em `updatedBy`."""
    header = request.headers.get("authorization", "")
    if not header.startswith("Basic "):
        return ANONYMOUS_USER
    try:
        decoded = base64.b64decode(header.split(" ", 1)[1]).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        return ANONYMOUS_USER
    username = decoded.split(":", 1)[0].strip()
    return username[:MAX_USERNAME_LENGTH] or ANONYMOUS_USER
