"""Schemas Pydantic v2 da API do Dashboard de Vendas (camelCase via alias_generator; envelope data/meta)."""
from __future__ import annotations

from datetime import date as Date
from datetime import datetime, timezone
from typing import Generic, List, Literal, Optional, TypeVar

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class CamelSchema(BaseModel):
    """Base: serializa em camelCase e aceita snake_case na construção a partir do serviço."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


# ------------------------------------------------------------------ meta / envelope
class Reference(CamelSchema):
    period: str
    date: Date
    start: Date
    end: Date


class BaseMeta(CamelSchema):
    generated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
    cache_age_seconds: int = 0
    reference: Optional[Reference] = None


class BusinessHours(CamelSchema):
    start: str
    end: str


class TodayMeta(BaseMeta):
    business_hours: BusinessHours


class AbcMeta(BaseMeta):
    page: int
    limit: int
    total_items: int


class VersionMeta(BaseMeta):
    version: str


D = TypeVar("D")
M = TypeVar("M")


class Envelope(CamelSchema, Generic[D, M]):
    data: D
    meta: M


# ------------------------------------------------------------------ comparações
class ComparisonPoint(CamelSchema):
    value: Optional[float] = None
    delta_abs: Optional[float] = None
    delta_pct: Optional[float] = None
    start: Date
    end: Date


class Comparison(CamelSchema):
    value: Optional[float] = None
    previous: Optional[ComparisonPoint] = None
    last_year: Optional[ComparisonPoint] = None


# ------------------------------------------------------------------ /today
class Forecast(CamelSchema):
    invoiced: float
    to_invoice: float
    total: float
    day_goal: Optional[float] = None
    invoiced_goal_pct: Optional[float] = None
    total_goal_pct: Optional[float] = None
    status: Literal["ON_TRACK", "ATTENTION", "BELOW", "NO_GOAL"]
    pace_per_hour: Optional[float] = None  # null: expediente não iniciado (< 08:00) ou dia não útil (v1.2.0)
    projection_18h: Optional[float] = Field(default=None, alias="projection18h")
    projection_18h_goal_pct: Optional[float] = Field(default=None, alias="projection18hGoalPct")
    hours_left: Optional[float] = None  # null em dia não útil (v1.2.0)


class InvoicesCard(CamelSchema):
    count: int
    invoiced_value: float


class StageCount(CamelSchema):
    stage: str
    label: str
    count: int


class OpenOrders(CamelSchema):
    count: int
    value: float
    by_stage: List[StageCount]


class Composition(CamelSchema):
    gross_sales: float
    discounts: float
    discount_pct: Optional[float] = None
    icms_st: float
    net_sales: float
    promo_sales: float
    promo_pct: Optional[float] = None
    cmv: float
    cmv_pct: Optional[float] = None
    icms_cost: float
    spread: float
    gross_margin: float
    gross_margin_pct: Optional[float] = None


class SellerDiscount(CamelSchema):
    seller: str
    revenue: float
    discount: float
    discount_pct: Optional[float] = None
    promo_sales: float
    promo_pct: Optional[float] = None


class TodayData(CamelSchema):
    forecast: Forecast
    invoices: InvoicesCard
    open_orders: OpenOrders
    avg_ticket: float
    customers_served: int
    composition: Composition
    discount_by_seller: List[SellerDiscount]


# ------------------------------------------------------------------ /orders
class OpenOrderStage(CamelSchema):
    stage: str
    label: str
    count: int
    total: float


class OpenOrderItem(CamelSchema):
    number: int
    stage: str
    customer: str
    seller: str
    operator: Optional[str] = None
    separator: Optional[str] = None
    checker: Optional[str] = None
    packer: Optional[str] = None
    total: float
    started_at: Optional[str] = None


class OpenOrdersData(CamelSchema):
    stages: List[OpenOrderStage]
    orders: List[OpenOrderItem]


class PersonOrders(CamelSchema):
    name: str
    orders: int
    total: float


class PeopleRole(CamelSchema):
    role: str
    label: str
    people: List[PersonOrders]


class PeopleData(CamelSchema):
    roles: List[PeopleRole]


# ------------------------------------------------------------------ /overview
class Kpis(CamelSchema):
    revenue: Comparison
    gross_margin: Comparison
    gross_margin_pct: Comparison
    supplier_bonuses: float = 0.0
    gross_margin_with_bonuses: Optional[float] = None
    gross_margin_with_bonuses_pct: Optional[float] = None
    avg_ticket: Comparison
    customers: Comparison
    orders_per_customer: Comparison
    skus_per_order: Comparison
    orders: Comparison


class GoalBlock(CamelSchema):
    value: Optional[float] = None
    source: Literal["DASHBOARD", "ERP_SELLERS", "NONE"]
    achieved: float
    achieved_pct: Optional[float] = None
    expected_pct_to_date: Optional[float] = None
    workdays_left: int
    daily_goal: Optional[float] = None
    incomplete: bool = False


class SeriesPoint(CamelSchema):
    label: str
    revenue: Optional[float] = None
    previous: Optional[float] = None
    last_year: Optional[float] = None
    goal_cumulative: Optional[float] = None


class MonthlyPoint(CamelSchema):
    month: str
    revenue: Optional[float] = None
    last_year: Optional[float] = None
    goal: Optional[float] = None
    margin_pct: Optional[float] = None


class OverviewData(CamelSchema):
    kpis: Kpis
    goal: GoalBlock
    series: List[SeriesPoint]
    monthly: List[MonthlyPoint]


# ------------------------------------------------------------------ /series/{metric}
class MetricPoint(CamelSchema):
    label: str
    value: Optional[float] = None
    previous: Optional[float] = None
    last_year: Optional[float] = None


class ChartPoint(MetricPoint):
    end: Optional[str] = None  # último dia do agrupamento (semana); None quando o ponto é um dia


class SeriesData(CamelSchema):
    metric: str
    granularity: Literal["HOUR", "DAY", "MONTH"]
    points: List[MetricPoint]
    # Gráfico agrupado por semana no `MES` (P-193); a tabela segue com `points` diários.
    chart_granularity: Optional[Literal["WEEK"]] = None
    chart_points: Optional[List[ChartPoint]] = None


# ------------------------------------------------------------------ rankings / cidades / ABC
class RankingItem(CamelSchema):
    rank: int
    key: str
    name: str
    revenue: float
    share: float
    orders: int
    last_year_delta_pct: Optional[float] = None
    # Só no ranking de vendedores: meta do período (proporcional aos dias úteis) e fração atingida (faturado / meta).
    goal: Optional[float] = None
    goal_pct: Optional[float] = None


class RankingOthers(CamelSchema):
    revenue: float
    share: float
    count: int


class RankingsData(CamelSchema):
    items: List[RankingItem]
    others: RankingOthers
    total: float


class CityItem(CamelSchema):
    rank: int
    city: str
    uf: str
    revenue: float
    share: float
    orders: int
    lat: Optional[float] = None
    lng: Optional[float] = None


class UfShare(CamelSchema):
    uf: str
    share: float


class CityTotals(CamelSchema):
    cities: int
    ufs: int
    without_coords: int


class TopCity(CamelSchema):
    city: str
    uf: str
    share: float


class CitiesData(CamelSchema):
    items: List[CityItem]
    ufs: List[UfShare]
    totals: CityTotals
    top_city: Optional[TopCity] = None


class AbcItemModel(CamelSchema):
    rank: int
    code: str
    name: str
    supplier: Optional[str] = None
    revenue: float
    share: float
    cumulative_share: float
    cls: Literal["A", "B", "C"]


class AbcCounts(CamelSchema):
    """Contagens por classe; as chaves ficam em maiúsculo (A/B/C) como no contrato, sem passar pelo to_camel."""

    model_config = ConfigDict(alias_generator=None, populate_by_name=True)

    A: int
    B: int
    C: int


class AbcData(CamelSchema):
    items: List[AbcItemModel]
    counts: AbcCounts
    total: int


class AbcCustomerSearchBody(CamelSchema):
    """Corpo de `POST /abc/customers/search` (CD-1): o termo buscado (pode ser nome de pessoa física) trafega fora da URL."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    period: Literal["DIA", "SEMANA", "MES", "ANO"] = "MES"
    date: Optional[Date] = None
    q: str = Field(min_length=2, max_length=60)
    cls: Optional[Literal["A", "B", "C"]] = None
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


# ------------------------------------------------------------------ metas
class GoalItem(CamelSchema):
    month: str
    value: float
    updated_at: str
    updated_by: str


class GoalsData(CamelSchema):
    items: List[GoalItem]


class SameMonthYear(CamelSchema):
    year: int
    revenue: float
    goal: Optional[float] = None
    achieved_pct: Optional[float] = None


class PreviousMonth(CamelSchema):
    month: str
    revenue: float
    is_partial: bool


class SuggestionHistory(CamelSchema):
    same_month_previous_years: List[SameMonthYear]
    previous_months: List[PreviousMonth]


class SuggestionItem(CamelSchema):
    id: Literal["LY_PLUS", "AVG3_PLUS", "ERP"]
    label: str
    pct: Optional[float] = None
    value: float


class SuggestionsData(CamelSchema):
    month: str
    workdays: int
    history: SuggestionHistory
    erp_sellers_goal: Optional[float] = None
    suggestions: List[SuggestionItem]


class PutGoalBody(CamelSchema):
    """Corpo do PUT; limites de valor/mês são validados no domínio para responder DSH-002."""

    value: float = Field(allow_inf_nan=False)
    expected_version: Optional[str] = Field(default=None, pattern=r"^\d{1,12}$")


class PutGoalData(CamelSchema):
    month: str
    value: float
    updated_at: str

