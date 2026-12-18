"""Rotas REST da Área do Vendedor (/api/v1/seller/*)."""
from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from src.core.auth import AUTH_MODE_BASIC
from src.core.hub_session import SELLER_ROLE, is_manager_or_admin
from src.modules.seller.api import schemas as s
from src.modules.seller.api.dependencies import (
    get_request_principal,
    get_seller_service,
    is_seller_principal,
    require_admin_for_seller_list,
    resolve_seller_code,
)
from src.modules.seller.domain.exceptions import SellerDomainError, SellerForbiddenError
from src.modules.seller.service.seller_service import SellerService, SellerServiceResult


class SellerAPIRoute(APIRoute):
    """Traduz exceções de domínio do módulo seller em respostas JSON padronizadas sem stacktrace."""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request: Request):
            try:
                return await original(request)
            except SellerDomainError as exc:
                return JSONResponse(
                    status_code=exc.status_code,
                    content={"error": exc.message, "code": exc.code},
                    headers={"Cache-Control": "no-store"},
                )

        return handler


seller_router = APIRouter(
    prefix="/seller",
    tags=["Área do Vendedor"],
    route_class=SellerAPIRoute,
    responses={
        400: {"description": "SLR-001: parâmetros inválidos"},
        403: {"description": "SLR-003 / SLR-004 / AUT-002: acesso negado (anti-IDOR ou cargo)"},
        404: {"description": "SLR-004 / SLR-005: vendedor ou cliente não encontrado"},
        503: {"description": "SLR-503: base do ERP indisponível em produção"},
    },
)


def _wrap(result: SellerServiceResult, schema_cls):
    return s.SellerEnvelope(
        data=schema_cls.model_validate(result.data),
        meta=s.SellerMeta(
            seller_code=result.seller_code,
            data_source=result.data_source,
            generated_at=result.generated_at,
        ),
    )


@seller_router.get(
    "/list",
    response_model=s.SellerEnvelope[s.SellerListData],
    summary="Lista vendedores ativos (exclusivo ADMIN)",
)
def list_sellers(
    _admin: None = Depends(require_admin_for_seller_list),
    service: SellerService = Depends(get_seller_service),
):
    return _wrap(service.list_sellers(), s.SellerListData)


@seller_router.get(
    "/dashboard",
    response_model=s.SellerEnvelope[s.SellerDashboardData],
    summary="Dashboard do vendedor (meta, positivação e destaques)",
)
def get_seller_dashboard(
    month: Optional[str] = Query(default=None, description="Mês de referência no formato YYYY-MM"),
    resolved_seller_code: str = Depends(resolve_seller_code),
    service: SellerService = Depends(get_seller_service),
):
    return _wrap(service.get_dashboard(resolved_seller_code, month=month), s.SellerDashboardData)


@seller_router.get(
    "/customers",
    response_model=s.SellerEnvelope[s.SellerCustomersData],
    summary="Lista clientes da carteira do vendedor",
)
def list_seller_customers(
    q: Optional[str] = Query(default=None, max_length=80),
    limit: int = Query(default=30, ge=1, le=200),
    page: Optional[int] = Query(default=None, ge=1, description="Habilita a paginação (1 = primeira página)"),
    page_size: int = Query(default=25, ge=1, le=100),
    city: Optional[str] = Query(default=None, max_length=80),
    sort: Optional[Literal["name", "city", "last_purchase", "days", "revenue"]] = Query(default=None),
    direction: Literal["asc", "desc"] = Query(default="asc"),
    resolved_seller_code: str = Depends(resolve_seller_code),
    service: SellerService = Depends(get_seller_service),
):
    if page is not None:
        return _wrap(
            service.list_customers_page(
                resolved_seller_code,
                q=q,
                city=city,
                sort=sort,
                direction=direction,
                page=page,
                page_size=page_size,
            ),
            s.SellerCustomersData,
        )
    return _wrap(
        service.list_customers(resolved_seller_code, q=q, limit=limit),
        s.SellerCustomersData,
    )


@seller_router.get(
    "/customers/{customer_code}/suggested-sale",
    response_model=s.SellerEnvelope[s.SuggestedSaleData],
    summary="Motor de Venda Sugerida com Previsão de Estoque e Cross-sell",
)
def get_customer_suggested_sale(
    customer_code: str,
    request: Request,
    resolved_seller_code: str = Depends(resolve_seller_code),
    service: SellerService = Depends(get_seller_service),
):
    return _wrap(
        service.get_suggested_sale(
            seller_code=resolved_seller_code,
            customer_code=customer_code,
            is_seller_role=is_seller_principal(request),
        ),
        s.SuggestedSaleData,
    )


@seller_router.get(
    "/customers/{customer_code}/purchases",
    response_model=s.SellerEnvelope[s.CustomerPurchasesData],
    summary="Últimas compras do cliente (notas e itens)",
)
def get_customer_purchases(
    customer_code: str,
    request: Request,
    limit: int = Query(default=10, ge=1, le=30),
    resolved_seller_code: str = Depends(resolve_seller_code),
    service: SellerService = Depends(get_seller_service),
):
    return _wrap(
        service.get_customer_purchases(
            seller_code=resolved_seller_code,
            customer_code=customer_code,
            is_seller_role=is_seller_principal(request),
            max_orders=limit,
        ),
        s.CustomerPurchasesData,
    )


@seller_router.get(
    "/churn",
    response_model=s.SellerEnvelope[s.SellerChurnData],
    summary="Clientes em risco de churn ou inativos na carteira",
)
def get_seller_churn(
    status: Literal["ALL", "AT_RISK", "INACTIVE"] = Query(default="ALL"),
    q: Optional[str] = Query(default=None, max_length=80),
    page: Optional[int] = Query(default=None, ge=1, description="Habilita a paginação (1 = primeira página)"),
    page_size: int = Query(default=10, ge=1, le=100),
    city: Optional[str] = Query(default=None, max_length=80),
    sort: Optional[Literal["customer", "city", "status", "days", "revenue"]] = Query(default=None),
    direction: Literal["asc", "desc"] = Query(default="asc"),
    resolved_seller_code: str = Depends(resolve_seller_code),
    service: SellerService = Depends(get_seller_service),
):
    return _wrap(
        service.get_churn(
            resolved_seller_code,
            status=status,
            q=q,
            page=page,
            page_size=page_size,
            city=city,
            sort=sort,
            direction=direction,
        ),
        s.SellerChurnData,
    )


@seller_router.get(
    "/cross-sell",
    response_model=s.SellerEnvelope[s.SellerCrossSellData],
    summary="Oportunidades de cross-sell na carteira do vendedor",
)
def get_seller_cross_sell(
    q: Optional[str] = Query(default=None, max_length=80),
    limit: int = Query(default=40, ge=1, le=200),
    page: Optional[int] = Query(default=None, ge=1, description="Habilita a paginação (1 = primeira página)"),
    page_size: int = Query(default=10, ge=1, le=100),
    supplier: Optional[str] = Query(default=None, max_length=80),
    group_by: Optional[Literal["customer", "product"]] = Query(default=None),
    sort: Optional[Literal["customer", "product", "supplier", "price", "reason", "customers_count", "related_count"]] = Query(default=None),
    direction: Literal["asc", "desc"] = Query(default="asc"),
    resolved_seller_code: str = Depends(resolve_seller_code),
    service: SellerService = Depends(get_seller_service),
):
    return _wrap(
        service.get_cross_sell(
            resolved_seller_code,
            q=q,
            limit=limit,
            page=page,
            page_size=page_size,
            supplier=supplier,
            group_by=group_by,
            sort=sort,
            direction=direction,
        ),
        s.SellerCrossSellData,
    )


@seller_router.post(
    "/campaigns/progress",
    response_model=s.SellerEnvelope[s.CampaignProgressData],
    summary="Progresso de campanha por fornecedores e período",
)
def get_campaign_progress(
    body: s.CampaignProgressRequest,
    request: Request,
    service: SellerService = Depends(get_seller_service),
):
    principal = get_request_principal(request)
    if principal is not None and principal.role == SELLER_ROLE:
        own_code = (principal.cod_vendedor or "").strip().upper()
        if not own_code:
            raise SellerForbiddenError("Sessão de vendedor sem código de vendedor vinculado.")
        return _wrap(
            service.get_campaign_progress(
                start_date=body.start_date,
                end_date=body.end_date,
                suppliers=body.suppliers,
                seller_code=own_code,
            ),
            s.CampaignProgressData,
        )

    if principal is None or is_manager_or_admin(principal) or principal.method == AUTH_MODE_BASIC:
        return _wrap(
            service.get_campaign_progress(
                start_date=body.start_date,
                end_date=body.end_date,
                suppliers=body.suppliers,
                seller_code=None,
            ),
            s.CampaignProgressData,
        )

    raise HTTPException(
        status_code=403,
        detail={
            "error": "Sem permissão para acessar a Área do Vendedor.",
            "code": "AUT-002",
        },
    )
