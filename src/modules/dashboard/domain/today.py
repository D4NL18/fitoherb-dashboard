"""Relatório do Dia (P-187, P-189): previsão faturado + a faturar, status da meta, ritmo e projeção 18h. Funções puras."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from src.modules.dashboard.domain.constants import (
    ATTENTION_MIN_PCT,
    BUSINESS_HOURS_PER_DAY,
    BUSINESS_START,
    MIN_ELAPSED_HOURS_FOR_PACE,
    MONEY_DECIMALS,
    ON_TRACK_MIN_PCT,
    RATIO_DECIMALS,
)
from src.modules.dashboard.domain.metrics import safe_div

STATUS_ON_TRACK = "ON_TRACK"
STATUS_ATTENTION = "ATTENTION"
STATUS_BELOW = "BELOW"
STATUS_NO_GOAL = "NO_GOAL"
SECONDS_PER_HOUR = 3600.0


def _hour_of_day(moment: datetime) -> float:
    return (moment.hour * 3600 + moment.minute * 60 + moment.second) / SECONDS_PER_HOUR


def elapsed_business_hours(now: datetime) -> float:
    """Horas decorridas desde 08:00, limitadas a [0, 10] (antes das 08h = 0; após 18h = 10)."""
    start = BUSINESS_START.hour + BUSINESS_START.minute / 60
    return min(max(_hour_of_day(now) - start, 0.0), BUSINESS_HOURS_PER_DAY)


def remaining_business_hours(now: datetime) -> float:
    """Horas restantes até 18:00 (0 após 18:00; 10 antes das 08h)."""
    return BUSINESS_HOURS_PER_DAY - elapsed_business_hours(now)


def classify_status(projection_goal_pct: Optional[float]) -> str:
    """Selo pela projeção 18h vs meta do dia: ≥100% ON_TRACK, 80–99% ATTENTION, <80% BELOW."""
    if projection_goal_pct is None:
        return STATUS_NO_GOAL
    if projection_goal_pct >= ON_TRACK_MIN_PCT:
        return STATUS_ON_TRACK
    if projection_goal_pct >= ATTENTION_MIN_PCT:
        return STATUS_ATTENTION
    return STATUS_BELOW


@dataclass(frozen=True)
class ForecastInput:
    """Entradas da previsão do dia; `day_goal=None` = sem meta; `is_workday=False` = fim de semana/feriado."""

    invoiced: float
    to_invoice: float
    day_goal: Optional[float]
    now: datetime
    is_workday: bool = True


@dataclass(frozen=True)
class Forecast:
    invoiced: float
    to_invoice: float
    total: float
    day_goal: Optional[float]
    invoiced_goal_pct: Optional[float]
    total_goal_pct: Optional[float]
    status: str
    pace_per_hour: Optional[float]  # None = expediente não iniciado (< 08:00) ou dia não útil
    projection_18h: Optional[float]  # idem
    projection_18h_goal_pct: Optional[float]  # None também sem meta
    hours_left: Optional[float]  # None em dia não útil; 10 h antes das 08:00


def _pace_per_hour(total: float, elapsed: float) -> float:
    """Ritmo = previsão / horas decorridas; abaixo de 30 min não há extrapolação (ritmo 0)."""
    if elapsed < MIN_ELAPSED_HOURS_FOR_PACE:
        return 0.0
    return total / elapsed


def _goal_pct(value: float, goal: Optional[float]) -> Optional[float]:
    """Percentual da meta do dia; `None` sem meta ou com meta zerada (mês já batido)."""
    if not goal:
        return None
    return round(value / goal, RATIO_DECIMALS)


def _has_started(now: datetime) -> bool:
    """O expediente começou quando a hora do dia alcança o início comercial (08:00)."""
    return _hour_of_day(now) >= BUSINESS_START.hour + BUSINESS_START.minute / 60


def _forecast_status(projection_pct: Optional[float], goal: Optional[float]) -> str:
    """Selo; meta zerada (mês já batido) é ON_TRACK, pois não há o que recuperar hoje."""
    if goal == 0:
        return STATUS_ON_TRACK
    return classify_status(projection_pct)


def compute_forecast(data: ForecastInput) -> Forecast:
    """Previsão do dia: faturado + a faturar, ritmo desde 08:00, projeção 18h e selo (P-187).
    Ritmo, projeção e % da projeção são `None` antes das 08:00 (NOT_STARTED) e em dia não útil (NO_WORKDAY);
    `hours_left` é `None` em dia não útil."""
    total = data.invoiced + data.to_invoice
    elapsed = elapsed_business_hours(data.now)
    hours_left = remaining_business_hours(data.now)
    pace = _pace_per_hour(total, elapsed)
    projection = total + pace * hours_left  # sem extrapolação (ritmo 0) projeção = previsão; só o selo usa este valor interno
    goal = data.day_goal if data.is_workday else None
    projection_pct = _goal_pct(projection, goal)
    exposes_projection = data.is_workday and _has_started(data.now)
    return Forecast(
        invoiced=round(data.invoiced, MONEY_DECIMALS),
        to_invoice=round(data.to_invoice, MONEY_DECIMALS),
        total=round(total, MONEY_DECIMALS),
        day_goal=None if goal is None else round(goal, MONEY_DECIMALS),
        invoiced_goal_pct=_goal_pct(data.invoiced, goal),
        total_goal_pct=_goal_pct(total, goal),
        status=_forecast_status(projection_pct, goal),
        pace_per_hour=round(pace, MONEY_DECIMALS) if exposes_projection else None,
        projection_18h=round(projection, MONEY_DECIMALS) if exposes_projection else None,
        projection_18h_goal_pct=projection_pct if exposes_projection else None,
        hours_left=round(hours_left, MONEY_DECIMALS) if data.is_workday else None,
    )


@dataclass(frozen=True)
class Composition:
    """Composição da venda do dia (P-190)."""

    gross_sales: float
    discounts: float
    discount_pct: Optional[float]
    icms_st: float
    net_sales: float
    promo_sales: float
    promo_pct: Optional[float]
    cmv: float
    cmv_pct: Optional[float]
    icms_cost: float
    spread: float
    gross_margin: float
    gross_margin_pct: Optional[float]


def share_of(part: float, whole: float) -> Optional[float]:
    """Fração `part/whole`; `None` quando o todo é ≤ 0."""
    if whole <= 0:
        return None
    return round(safe_div(part, whole), RATIO_DECIMALS)


@dataclass(frozen=True)
class CompositionInput:
    """Somas cruas do dia vindas do repositório (R$)."""

    gross_sales: float
    net_sales: float
    icms_st: float
    promo_sales: float
    cmv: float
    icms_cost: float


def build_composition(raw: CompositionInput) -> Composition:
    """DRE do dia (P-190): descontos = bruta − líquida; margem = líquida − CMV (custo ICM só informativo, D-03)."""
    discounts = raw.gross_sales - raw.net_sales
    margin = raw.net_sales - raw.cmv
    return Composition(
        gross_sales=round(raw.gross_sales, MONEY_DECIMALS),
        discounts=round(discounts, MONEY_DECIMALS),
        discount_pct=share_of(discounts, raw.gross_sales),
        icms_st=round(raw.icms_st, MONEY_DECIMALS),
        net_sales=round(raw.net_sales, MONEY_DECIMALS),
        promo_sales=round(raw.promo_sales, MONEY_DECIMALS),
        promo_pct=share_of(raw.promo_sales, raw.net_sales),
        cmv=round(raw.cmv, MONEY_DECIMALS),
        cmv_pct=share_of(raw.cmv, raw.net_sales),
        icms_cost=round(raw.icms_cost, MONEY_DECIMALS),
        spread=0.0,
        gross_margin=round(margin, MONEY_DECIMALS),
        gross_margin_pct=share_of(margin, raw.net_sales),
    )
