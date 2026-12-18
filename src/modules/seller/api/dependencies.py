"""
Dependências de autorização e isolamento anti-IDOR da Área do Vendedor.

Regras inegociáveis:
- `SELLER` só pode consultar dados do próprio `cod_vendedor` presente no JWT; tentar passar outro
  `seller_code` (inclusive `ALL`/`TODOS`) resulta imediatamente em HTTP 403.
- `ADMIN` e `GERENTE` podem informar qualquer `seller_code` (inclusive `ALL`/`TODOS`) ou omiti-lo
  (seleciona o primeiro vendedor ativo).
- `GET /api/v1/seller/list` é exclusivo de `ADMIN` e `GERENTE` (`SELLER` recebe HTTP 403).
"""
from __future__ import annotations

from functools import lru_cache
from typing import Optional

from fastapi import Depends, HTTPException, Query, Request

from src.core.auth import AUTH_MODE_BASIC, PRINCIPAL_STATE_KEY
from src.core.hub_session import ADMIN_ROLE, MANAGER_ROLE, AuthPrincipal, SELLER_ROLE, is_manager_or_admin
from src.modules.seller.service.seller_service import SellerService

ALL_SELLERS_CODE = "ALL"
_ALL_SELLERS_ALIASES = frozenset({"ALL", "TODOS"})


@lru_cache(maxsize=1)
def _default_seller_service() -> SellerService:
    return SellerService()


def get_seller_service() -> SellerService:
    return _default_seller_service()


def get_request_principal(request: Request) -> Optional[AuthPrincipal]:
    return getattr(request.state, PRINCIPAL_STATE_KEY, None)


def is_seller_principal(request: Request) -> bool:
    principal = get_request_principal(request)
    return principal is not None and principal.role == SELLER_ROLE


def resolve_seller_code(
    request: Request,
    seller_code: Optional[str] = Query(default=None, max_length=50),
    service: SellerService = Depends(get_seller_service),
) -> str:
    """
    Resolve o `seller_code` efetivo com proteção anti-IDOR:
    - `SELLER`: valida que `seller_code` (se enviado) coincide com `principal.cod_vendedor`
      (case-insensitive); se divergir ou não houver `cod_vendedor`, retorna 403.
    - `ADMIN` (ou modo local sem auth / Basic): usa `seller_code` normalizado ou o primeiro
      vendedor ativo disponível.
    """
    principal = get_request_principal(request)
    requested = seller_code.strip().upper() if (seller_code and seller_code.strip()) else None

    if principal is not None and principal.role == SELLER_ROLE:
        own_code = (principal.cod_vendedor or "").strip().upper()
        if not own_code:
            raise HTTPException(
                status_code=403,
                detail={
                    "error": "Sessão de vendedor sem código de vendedor vinculado.",
                    "code": "AUT-002",
                },
            )
        if requested is not None and requested != own_code:
            raise HTTPException(
                status_code=403,
                detail={
                    "error": "Acesso negado: vendedor não pode consultar dados de outro vendedor.",
                    "code": "SLR-003",
                },
            )
        return own_code

    if principal is None or is_manager_or_admin(principal) or principal.method == AUTH_MODE_BASIC:
        if requested in _ALL_SELLERS_ALIASES:
            return ALL_SELLERS_CODE
        if requested is not None:
            return requested
        return service.get_default_seller_code()

    raise HTTPException(
        status_code=403,
        detail={
            "error": "Sem permissão para acessar a Área do Vendedor.",
            "code": "AUT-002",
        },
    )


def require_admin_for_seller_list(request: Request) -> None:
    """Garante que `GET /api/v1/seller/list` é exclusivo dos cargos ADMIN e GERENTE (SELLER recebe 403)."""
    principal = get_request_principal(request)
    if principal is None or principal.method == AUTH_MODE_BASIC:
        return
    if not is_manager_or_admin(principal):
        raise HTTPException(
            status_code=403,
            detail={
                "error": "Acesso negado: listagem de vendedores é exclusiva dos cargos ADMIN e GERENTE.",
                "code": "SLR-004",
            },
        )
