"""Rotas REST do Dashboard Mensal de Vendedores.

Registrado em `src/api.py` com `prefix="/api/v1"`, resultando em `/api/v1/seller/monthly-dashboard/*`.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from src.core.hub_session import AuthPrincipal, is_manager_or_admin
from src.modules.seller_report.api import schemas as s
from src.modules.seller_report.api.dependencies import (
    get_report_service,
    require_manager_or_admin,
    require_seller_or_manager_or_admin,
)
from src.modules.seller_report.domain.exceptions import ErroDashboard
from src.modules.seller_report.service.report_service import SellerReportService


class SellerReportAPIRoute(APIRoute):
    """Traduz exceções de domínio (DSV-001..DSV-006) para JSON padronizado sem stacktrace."""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request: Request):
            try:
                return await original(request)
            except ErroDashboard as exc:
                return JSONResponse(
                    status_code=exc.status_http,
                    content={"error": exc.mensagem, "code": exc.codigo, "meta": exc.meta},
                    headers={"Cache-Control": "no-store"},
                )

        return handler


seller_report_router = APIRouter(
    prefix="/seller/monthly-dashboard",
    tags=["Dashboard Mensal de Vendedores"],
    route_class=SellerReportAPIRoute,
    responses={
        403: {"description": "AUT-002: exclusivo dos cargos ADMIN e GERENTE"},
        404: {"description": "DSV-004: nenhum vendedor com meta ou venda no mês"},
        422: {"description": "DSV-001 / DSV-002 / DSV-005 / DSV-006: parâmetros inválidos"},
        502: {"description": "DSV-003: banco do ERP indisponível"},
    },
)


@seller_report_router.get(
    "/suppliers",
    response_model=s.ReportEnvelope[s.SupplierListData],
    summary="Lista fornecedores dos últimos 12 meses (ordem alfabética, exceto 131)",
)
def list_suppliers(
    month: str = Query(..., description="Mês de referência no formato YYYY-MM"),
    _auth: None = Depends(require_manager_or_admin),
    service: SellerReportService = Depends(get_report_service),
):
    res = service.list_suppliers(month)
    return s.ReportEnvelope(
        data=s.SupplierListData(month=res["month"], suppliers=res["suppliers"]),
        meta=s.ReportMeta(
            month=res["month"],
            data_source=res["data_source"],
            generated_at=res["generated_at"],
        ),
    )


@seller_report_router.get(
    "/calendar",
    response_model=s.ReportEnvelope[s.CalendarData],
    summary="Calendário de dias úteis e feriados de Lauro de Freitas do mês",
)
def get_calendar(
    month: str = Query(..., description="Mês de referência no formato YYYY-MM"),
    _auth: None = Depends(require_manager_or_admin),
    service: SellerReportService = Depends(get_report_service),
):
    res = service.get_calendar(month)
    return s.ReportEnvelope(
        data=s.CalendarData(
            month=res["month"],
            dias_uteis=res["dias_uteis"],
            feriados=res["feriados"],
        ),
        meta=s.ReportMeta(
            month=res["month"],
            data_source=None,
            generated_at=res["generated_at"],
        ),
    )


@seller_report_router.post(
    "/generate",
    response_model=s.ReportEnvelope[s.GenerateReportData],
    summary="Gera o Dashboard Mensal de Vendedores (team_summary + sellers)",
)
def generate_report(
    body: s.GenerateReportRequest,
    _auth: None = Depends(require_manager_or_admin),
    service: SellerReportService = Depends(get_report_service),
):
    res = service.generate_report(
        month=body.month,
        focus_suppliers=body.focus_suppliers,
        business_days=body.business_days,
        new_clients_goal=body.new_clients_goal.model_dump() if body.new_clients_goal else None,
        parameters=body.parameters.model_dump(exclude_none=True) if body.parameters else None,
        aliases=body.aliases,
    )
    return s.ReportEnvelope(
        data=s.GenerateReportData.model_validate(res),
        meta=s.ReportMeta(
            month=res["month"],
            data_source=res["data_source"],
            generated_at=res["generated_at"],
        ),
    )


@seller_report_router.post(
    "/live",
    response_model=s.ReportEnvelope[s.GenerateReportData],
    summary="Consulta o Dashboard Mensal em tempo real no ERP usando a configuração publicada",
)
def live_report(
    body: s.GenerateReportRequest,
    principal: AuthPrincipal | None = Depends(require_seller_or_manager_or_admin),
    service: SellerReportService = Depends(get_report_service),
):
    res = service.generate_report(
        month=body.month,
        focus_suppliers=body.focus_suppliers,
        business_days=body.business_days,
        new_clients_goal=body.new_clients_goal.model_dump() if body.new_clients_goal else None,
        parameters=body.parameters.model_dump(exclude_none=True) if body.parameters else None,
        aliases=body.aliases,
        ignore_unknown_focus=True,
    )

    sellers = res["sellers"]
    team_summary = res["team_summary"]

    if principal is not None and not is_manager_or_admin(principal):
        cod = (principal.cod_vendedor or "").strip().lstrip("Vv")
        sellers = [item for item in sellers if str(item.get("cod", "")).strip() == cod]
        team_summary = {
            **team_summary,
            "nome": "Acesso restrito",
            "faturamento": 0.0,
            "faturamento_ano_anterior": 0.0,
            "venda_direta": 0.0,
            "meta": 0.0,
            "pct_meta": 0.0,
            "crescimento_yoy": None,
            "projecao": 0.0,
            "projecao_acima_da_meta": None,
            "positivados": 0,
            "ticket_medio": 0.0,
            "carteira_ativa": 0,
            "pct_positivacao": 0.0,
            "novos": 0,
            "novos_no_periodo_meta": 0,
            "meta_novos_acumulada": 0,
            "novos_faltantes": 0,
            "reativados": 0,
            "ramos": [],
            "serie_mensal": {"ano_anterior": [], "ano_atual": []},
        }

    return s.ReportEnvelope(
        data=s.GenerateReportData.model_validate(
            {
                **res,
                "team_summary": team_summary,
                "sellers": sellers,
            }
        ),
        meta=s.ReportMeta(
            month=res["month"],
            data_source=res["data_source"],
            generated_at=res["generated_at"],
        ),
    )
