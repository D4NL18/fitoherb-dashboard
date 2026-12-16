"""Montagem do `overview` e das séries de detalhe a partir do histórico diário (P-175..P-183, P-193). Sem I/O."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Callable, Dict, List, Optional

from src.modules.dashboard.domain.constants import MONTHS_IN_YEAR, RATIO_DECIMALS
from src.modules.dashboard.domain.exceptions import InvalidParametersError
from src.modules.dashboard.domain.goals import cumulative_goal_curve, month_key
from src.modules.dashboard.domain.metrics import (
    ComparisonInput,
    build_comparison,
    gross_margin_pct,
    orders_per_customer,
    round_money,
)
from src.modules.dashboard.domain.periods import DateRange, last_day_of_month
from src.modules.dashboard.domain.workdays import HolidayCalendar, iter_days
from src.modules.dashboard.service.history import DailyHistory, Totals

METRICS = ("revenue", "grossMargin", "avgTicket", "customers", "ordersPerCustomer", "skusPerOrder")
DETAIL_DAYS_FOR_DAY_PERIOD = 7
GRANULARITY_HOUR, GRANULARITY_DAY, GRANULARITY_MONTH = "HOUR", "DAY", "MONTH"


@dataclass(frozen=True)
class PeriodSpans:
    """Intervalos do período corrente, anterior (None em ANO) e ano anterior."""

    current: DateRange
    previous: Optional[DateRange]
    last_year: DateRange


@dataclass(frozen=True)
class CustomerCounts:
    """Clientes distintos (não aditivos) por intervalo."""

    current: int
    previous: Optional[int]
    last_year: int


def _margin_pct_of(totals: Totals) -> Optional[float]:
    return gross_margin_pct(totals.revenue, totals.cmv)


def build_kpis(history: DailyHistory, spans: PeriodSpans, customers: CustomerCounts) -> dict:
    """Oito KPIs com comparação MoM/WoW e YoY (P-178..P-183)."""
    cur = history.totals(spans.current)
    prev = history.totals(spans.previous) if spans.previous else None
    ly = history.totals(spans.last_year)

    def cmp(getter: Callable[[Totals, int], Optional[float]], as_pp: bool = False) -> dict:
        prev_value = getter(prev, customers.previous or 0) if prev is not None else None
        data = ComparisonInput(
            getter(cur, customers.current), prev_value, getter(ly, customers.last_year), spans.previous, spans.last_year, as_pp,
        )
        return asdict(build_comparison(data))

    return {
        "revenue": cmp(lambda t, c: t.revenue),
        "gross_margin": cmp(lambda t, c: t.margin),
        "gross_margin_pct": cmp(lambda t, c: _margin_pct_of(t), as_pp=True),
        "supplier_bonuses": round_money(cur.supplier_bonuses),
        "gross_margin_with_bonuses": round_money(cur.margin_with_bonuses),
        "gross_margin_with_bonuses_pct": gross_margin_pct(cur.revenue, cur.cmv - cur.supplier_bonuses),
        "avg_ticket": cmp(lambda t, c: t.ticket),
        "customers": cmp(lambda t, c: float(c)),
        "orders_per_customer": cmp(lambda t, c: orders_per_customer(t.invoices, c)),
        "skus_per_order": cmp(lambda t, c: t.skus_per_order),
        "orders": cmp(lambda t, c: float(t.invoices)),
    }


def _aligned(start: Optional[DateRange], index: int) -> Optional[date]:
    if start is None:
        return None
    day = start.start + timedelta(days=index)
    return day if day <= start.end else None


def goal_curve_for(month_goal: Optional[float], ref: date, cal: HolidayCalendar) -> Dict[date, float]:
    """Meta acumulada do mês até `ref` (vazia sem meta)."""
    return cumulative_goal_curve(month_goal, ref, cal) if month_goal else {}


def build_daily_series(history: DailyHistory, spans: PeriodSpans, curve: Dict[date, float]) -> List[dict]:
    """Série diária (SEMANA/MES): receita, período anterior e ano anterior alinhados por posição, e meta acumulada (MES)."""
    points = []
    for index, day in enumerate(iter_days(spans.current.start, spans.current.end)):
        prev_day, ly_day = _aligned(spans.previous, index), _aligned(spans.last_year, index)
        points.append({
            "label": day.isoformat(),
            "revenue": round_money(history.day_totals(day).revenue),
            "previous": None if prev_day is None else round_money(history.day_totals(prev_day).revenue),
            "last_year": None if ly_day is None else round_money(history.day_totals(ly_day).revenue),
            "goal_cumulative": curve.get(day),
        })
    return points


def build_monthly(history: DailyHistory, ref: date, goals_by_month: Dict[str, float]) -> List[dict]:
    """12 meses do ano de `ref`: receita (None nos futuros), ano anterior (cortado no mesmo dia no mês corrente), meta e margem."""
    items = []
    for month in range(1, MONTHS_IN_YEAR + 1):
        first = date(ref.year, month, 1)
        key = month_key(first)
        if first > ref:
            items.append({"month": key, "revenue": None, "last_year": None, "goal": goals_by_month.get(key), "margin_pct": None})
            continue
        cut = ref if month == ref.month else None
        cur = history.month_totals(ref.year, month, until=cut)
        ly_cut = date(ref.year - 1, month, min(ref.day, last_day_of_month(ref.year - 1, month))) if cut else None
        ly = history.month_totals(ref.year - 1, month, until=ly_cut)
        items.append({
            "month": key, "revenue": round_money(cur.revenue), "last_year": round_money(ly.revenue),
            "goal": goals_by_month.get(key), "margin_pct": _margin_pct_of(cur),
        })
    return items


# ---------------------------------------------------------------- séries de detalhe (modais, P-193)
def metric_value(metric: str, totals: Totals, customers: Optional[int]) -> Optional[float]:
    """Valor da métrica para um bucket; `customers` é None quando não foi consultado (métrica não depende dele)."""
    if metric == "revenue":
        return round_money(totals.revenue)
    if metric == "grossMargin":
        return round_money(totals.margin)
    if metric == "avgTicket":
        return round_money(totals.ticket)
    if metric == "customers":
        return float(customers or 0)
    if metric == "ordersPerCustomer":
        return round(orders_per_customer(totals.invoices, customers or 0), RATIO_DECIMALS)
    if metric == "skusPerOrder":
        return round(totals.skus_per_order, RATIO_DECIMALS)
    raise InvalidParametersError(fields=("metric",))


def needs_customers(metric: str) -> bool:
    return metric in ("customers", "ordersPerCustomer")


def validate_metric(metric: str) -> str:
    if metric not in METRICS:
        raise InvalidParametersError(fields=("metric",))
    return metric


def month_buckets(span: DateRange) -> List[date]:
    """Primeiros dias dos meses cobertos pelo intervalo."""
    buckets, year, month = [], span.start.year, span.start.month
    while date(year, month, 1) <= span.end:
        buckets.append(date(year, month, 1))
        year, month = (year + 1, 1) if month == MONTHS_IN_YEAR else (year, month + 1)
    return buckets
