"""Rotas REST do Dashboard de Vendas (/api/v1/dashboard/*) — fino: valida entrada, delega ao serviço e monta o envelope."""
from __future__ import annotations

from datetime import date as Date
from enum import Enum
from functools import lru_cache
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query, Request

from src.modules.dashboard.api import schemas as s
from src.modules.dashboard.api.error_handlers import DashboardAPIRoute
from src.modules.dashboard.api.identity import current_user
from src.modules.dashboard.domain.constants import DEFAULT_AVG3_PLUS_PCT, DEFAULT_LY_PLUS_PCT, MIN_DATE
from src.modules.dashboard.domain.exceptions import InvalidParametersError
from src.modules.dashboard.service.dashboard_service import ABC_CUSTOMERS, DashboardService, ReportRequest, ServiceResult
from src.modules.dashboard.service.goals_store import GoalChange
from src.modules.dashboard.service.lists_builder import AbcQuery
from src.modules.dashboard.service.today_builder import business_hours_meta

MAX_LIMIT = 200
MAX_YEAR = 2100
DEFAULT_ABC_LIMIT = 50
DEFAULT_RANKING_LIMIT = 15

dashboard_router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard de Vendas"],
    route_class=DashboardAPIRoute,
    responses={
        400: {"description": "DSH-001 / DSH-002: parâmetros ou meta inválidos"},
        409: {"description": "DSH-003: meta alterada por outra pessoa"},
        503: {"description": "DSH-004 / DSH-005: banco do ERP ou metas indisponíveis"},
        504: {"description": "DSH-006: consulta excedeu 25 s"},
    },
)


class PeriodParam(str, Enum):
    DIA = "DIA"
    SEMANA = "SEMANA"
    MES = "MES"
    ANO = "ANO"


class DimensionParam(str, Enum):
    SELLER = "SELLER"
    SUPPLIER = "SUPPLIER"


@lru_cache(maxsize=1)
def _default_service() -> DashboardService:
    return DashboardService()


def get_dashboard_service() -> DashboardService:
    return _default_service()


def _base_meta(result: ServiceResult) -> dict:
    return {"cache_age_seconds": result.cache_age_seconds, "reference": result.reference}


@dashboard_router.get("/today", response_model=s.Envelope[s.TodayData, s.TodayMeta], summary="Relatório do Dia")
def get_today(service: DashboardService = Depends(get_dashboard_service)):
    result = service.get_today()
    meta = s.TodayMeta(cache_age_seconds=result.cache_age_seconds, business_hours=s.BusinessHours(**business_hours_meta()))
    return s.Envelope(data=s.TodayData.model_validate(result.data), meta=meta)


@dashboard_router.get("/orders/open", response_model=s.Envelope[s.OpenOrdersData, s.BaseMeta], summary="Pedidos em aberto de hoje por etapa")
def get_open_orders(service: DashboardService = Depends(get_dashboard_service)):
    result = service.get_open_orders()
    return s.Envelope(data=s.OpenOrdersData.model_validate(result.data), meta=s.BaseMeta(**_base_meta(result)))


@dashboard_router.get("/orders/people", response_model=s.Envelope[s.PeopleData, s.BaseMeta], summary="Pedidos do período por pessoa e papel")
def get_orders_by_person(
    period: PeriodParam = Query(default=PeriodParam.MES),
    date: Optional[Date] = Query(default=None),
    service: DashboardService = Depends(get_dashboard_service),
):
    result = service.get_orders_by_person(ReportRequest(period.value, date))
    return s.Envelope(data=s.PeopleData.model_validate(result.data), meta=s.BaseMeta(**_base_meta(result)))


@dashboard_router.get("/overview", response_model=s.Envelope[s.OverviewData, s.BaseMeta], summary="KPIs do período")
def get_overview(
    period: PeriodParam = Query(default=PeriodParam.MES),
    date: Optional[Date] = Query(default=None),
    service: DashboardService = Depends(get_dashboard_service),
):
    result = service.get_overview(ReportRequest(period.value, date))
    return s.Envelope(data=s.OverviewData.model_validate(result.data), meta=s.BaseMeta(**_base_meta(result)))


@dashboard_router.get("/series/{metric}", response_model=s.Envelope[s.SeriesData, s.BaseMeta], summary="Série de detalhe de um KPI")
def get_series(
    metric: str,
    period: PeriodParam = Query(default=PeriodParam.MES),
    date: Optional[Date] = Query(default=None),
    service: DashboardService = Depends(get_dashboard_service),
):
    result = service.get_series(metric, ReportRequest(period.value, date))
    return s.Envelope(data=s.SeriesData.model_validate(result.data), meta=s.BaseMeta(**_base_meta(result)))


@dashboard_router.get("/rankings", response_model=s.Envelope[s.RankingsData, s.BaseMeta], summary="Ranking de vendedores ou fornecedores")
def get_rankings(
    period: PeriodParam = Query(default=PeriodParam.MES),
    date: Optional[Date] = Query(default=None),
    dimension: DimensionParam = Query(default=DimensionParam.SELLER),
    limit: int = Query(default=DEFAULT_RANKING_LIMIT, ge=1, le=MAX_LIMIT),
    service: DashboardService = Depends(get_dashboard_service),
):
    result = service.get_rankings(ReportRequest(period.value, date), dimension.value, limit)
    return s.Envelope(data=s.RankingsData.model_validate(result.data), meta=s.BaseMeta(**_base_meta(result)))


@dashboard_router.get("/cities", response_model=s.Envelope[s.CitiesData, s.BaseMeta], summary="Vendas por cidade (mapa)")
def get_cities(
    period: PeriodParam = Query(default=PeriodParam.MES),
    date: Optional[Date] = Query(default=None),
    uf: Optional[str] = Query(default=None, pattern=r"^[A-Za-z]{2}$"),
    service: DashboardService = Depends(get_dashboard_service),
):
    result = service.get_cities(ReportRequest(period.value, date), uf)
    return s.Envelope(data=s.CitiesData.model_validate(result.data), meta=s.BaseMeta(**_base_meta(result)))


@dashboard_router.get("/abc/{kind}", response_model=s.Envelope[s.AbcData, s.AbcMeta], summary="Curva ABC de produtos ou clientes")
def get_abc(
    kind: Literal["products", "customers"],
    period: PeriodParam = Query(default=PeriodParam.MES),
    date: Optional[Date] = Query(default=None),
    q: Optional[str] = Query(default=None, min_length=2, max_length=60),
    cls: Optional[Literal["A", "B", "C"]] = Query(default=None),
    limit: int = Query(default=DEFAULT_ABC_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
    service: DashboardService = Depends(get_dashboard_service),
):
    if kind == "customers" and q is not None:
        # CD-1: o termo (pode ser nome de pessoa física) não pode ir na URL, que chega a logs de infraestrutura.
        raise InvalidParametersError(fields=("q",))
    result = service.get_abc(kind, ReportRequest(period.value, date), AbcQuery(q, cls, limit, offset))
    meta = s.AbcMeta(**_base_meta(result), **(result.extra_meta or {}))
    return s.Envelope(data=s.AbcData.model_validate(result.data), meta=meta)


@dashboard_router.post(
    "/abc/customers/search", response_model=s.Envelope[s.AbcData, s.AbcMeta], summary="Busca por nome na Curva ABC de clientes",
)
def search_abc_customers(body: s.AbcCustomerSearchBody, service: DashboardService = Depends(get_dashboard_service)):
    """Mesma resposta do GET /abc/customers, com o termo `q` no corpo JSON (nunca em URL ou log)."""
    query = AbcQuery(body.q, body.cls, body.limit, body.offset)
    result = service.get_abc(ABC_CUSTOMERS, ReportRequest(body.period, body.date), query)
    meta = s.AbcMeta(**_base_meta(result), **(result.extra_meta or {}))
    return s.Envelope(data=s.AbcData.model_validate(result.data), meta=meta)


@dashboard_router.get("/goals", response_model=s.Envelope[s.GoalsData, s.VersionMeta], summary="Metas mensais cadastradas")
def get_goals(
    year: Optional[int] = Query(default=None, ge=MIN_DATE.year, le=MAX_YEAR),
    service: DashboardService = Depends(get_dashboard_service),
):
    result = service.get_goals(year)
    return s.Envelope(data=s.GoalsData.model_validate(result.data), meta=s.VersionMeta(**(result.extra_meta or {})))


@dashboard_router.get("/goals/{month}/suggestions", response_model=s.Envelope[s.SuggestionsData, s.BaseMeta], summary="Apoio à definição da meta")
def get_goal_suggestions(
    month: str,
    ly_pct: float = Query(default=DEFAULT_LY_PLUS_PCT, alias="lyPct"),
    avg3_pct: float = Query(default=DEFAULT_AVG3_PLUS_PCT, alias="avg3Pct"),
    service: DashboardService = Depends(get_dashboard_service),
):
    result = service.get_suggestions(month, ly_pct, avg3_pct)
    return s.Envelope(data=s.SuggestionsData.model_validate(result.data), meta=s.BaseMeta(**_base_meta(result)))


@dashboard_router.put("/goals/{month}", response_model=s.Envelope[s.PutGoalData, s.VersionMeta], summary="Cadastra a meta do mês")
def put_goal(
    month: str,
    body: s.PutGoalBody,
    request: Request,
    service: DashboardService = Depends(get_dashboard_service),
):
    result = service.put_goal(GoalChange(month, body.value, current_user(request), body.expected_version))
    return s.Envelope(data=s.PutGoalData.model_validate(result.data), meta=s.VersionMeta(**(result.extra_meta or {})))
