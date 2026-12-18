"""Dependências de autorização e injeção de serviço do Dashboard Mensal de Vendedores."""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from fastapi import HTTPException, Request

from src.core.auth import AUTH_MODE_BASIC, PRINCIPAL_STATE_KEY
from src.core.hub_session import ADMIN_ROLE, AuthPrincipal, MANAGER_ROLE, is_seller_or_admin
from src.modules.seller_report.service.report_service import SellerReportService

try:
    from src.core.hub_session import is_manager_or_admin
except ImportError:  # pragma: no cover - fallback defensivo
    def is_manager_or_admin(principal: Optional[AuthPrincipal]) -> bool:
        return principal is not None and principal.role in (ADMIN_ROLE, MANAGER_ROLE)


@lru_cache(maxsize=1)
def _default_report_service() -> SellerReportService:
    return SellerReportService()


def get_report_service() -> SellerReportService:
    return _default_report_service()


def get_request_principal(request: Request) -> Optional[AuthPrincipal]:
    return getattr(request.state, PRINCIPAL_STATE_KEY, None)


def require_manager_or_admin(request: Request) -> None:
    """Restringe o Dashboard Mensal de Vendedores aos cargos ADMIN e GERENTE."""
    principal = get_request_principal(request)
    if principal is None or principal.method == AUTH_MODE_BASIC:
        return
    if not is_manager_or_admin(principal):
        raise HTTPException(
            status_code=403,
            detail={
                "error": "Acesso negado: Dashboard Mensal de Vendedores é exclusivo dos cargos ADMIN e GERENTE.",
                "code": "AUT-002",
            },
        )


def require_seller_or_manager_or_admin(request: Request) -> Optional[AuthPrincipal]:
    """Permite VENDEDOR, GERENTE e ADMIN consultarem o fechamento publicado em tempo real."""
    principal = get_request_principal(request)
    if principal is None or principal.method == AUTH_MODE_BASIC:
        return principal
    if not (is_manager_or_admin(principal) or is_seller_or_admin(principal)):
        raise HTTPException(
            status_code=403,
            detail={
                "error": "Acesso negado: exclusivo dos cargos VENDEDOR, GERENTE e ADMIN.",
                "code": "AUT-002",
            },
        )
    return principal
