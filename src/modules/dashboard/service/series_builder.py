"""Série de detalhe de um KPI (`/series/{metric}`, P-193): pontos por hora, dia ou mês com comparativos alinhados.
Usa `DashboardData` para histórico e clientes distintos; o formato de saída é o do contrato (snake_case, sem I/O de rede)."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional

from src.modules.dashboard.domain.goals import month_key
from src.modules.dashboard.domain.periods import DateRange, Period, last_day_of_month, last_year_range
from src.modules.dashboard.service.data_access import DashboardData
from src.modules.dashboard.service.history import DailyHistory
from src.modules.dashboard.service.overview_builder import (
    GRANULARITY_DAY,
    GRANULARITY_HOUR,
    GRANULARITY_MONTH,
    PeriodSpans,
    metric_value,
    month_buckets,
    needs_customers,
)
from src.modules.dashboard.service.service_models import ResolvedRequest

SERIES_HOURS_LABEL = "{:02d}:00"
REVENUE_METRIC = "revenue"
DETAIL_WINDOW_DAYS = 7  # métricas sem curva horária em `DIA`: últimos 7 dias terminando na data
CHART_GRANULARITY_WEEK = "WEEK"
SUNDAY = 6


def hourly_points(data: DashboardData, day: date) -> List[dict]:
    """Pedidos por hora do dia (sem comparativos); usado pela série de receita e pela série do overview em `DIA`."""
    return [
        {"label": SERIES_HOURS_LABEL.format(h.hour), "value": h.total, "previous": None, "last_year": None}
        for h in data.repository.orders_by_hour(day)
    ]


def build_series(data: DashboardData, metric: str, request: ResolvedRequest) -> dict:
    """Série do KPI `metric` no período; `DIA`+receita = curva horária, `ANO` = meses, demais = dias."""
    if request.period is Period.DIA and metric == REVENUE_METRIC:
        return {"metric": metric, "granularity": GRANULARITY_HOUR, "points": hourly_points(data, request.ref)}
    history = data.history(request.today)
    if request.period is Period.ANO:
        return {"metric": metric, "granularity": GRANULARITY_MONTH, "points": _month_points(data, metric, history, request)}
    spans = request.spans
    if request.period is Period.DIA:
        window = DateRange(request.ref - timedelta(days=DETAIL_WINDOW_DAYS - 1), request.ref)
        spans = PeriodSpans(window, None, last_year_range(Period.SEMANA, request.ref))
    result = {"metric": metric, "granularity": GRANULARITY_DAY, "points": _day_points(data, metric, history, spans)}
    if request.period is Period.MES:
        result["chart_granularity"] = CHART_GRANULARITY_WEEK
        result["chart_points"] = _week_points(data, metric, history, spans)
    return result


def _customer_map(data: DashboardData, metric: str, span: Optional[DateRange], monthly: bool) -> Dict[date, int]:
    return data.customer_buckets(span, monthly) if (span and needs_customers(metric)) else {}


def _value_at(metric: str, history: DailyHistory, span: Optional[DateRange], index: int, counts: Dict[date, int]) -> Optional[float]:
    """Valor do dia `span.start + index`; `None` quando o período comparado é mais curto."""
    if span is None:
        return None
    day = span.start + timedelta(days=index)
    if day > span.end:
        return None
    return metric_value(metric, history.day_totals(day), counts.get(day, 0))


def _day_points(data: DashboardData, metric: str, history: DailyHistory, spans: PeriodSpans) -> List[dict]:
    cur_c, prev_c, ly_c = (_customer_map(data, metric, s, False) for s in (spans.current, spans.previous, spans.last_year))
    return [
        {
            "label": (spans.current.start + timedelta(days=i)).isoformat(),
            "value": _value_at(metric, history, spans.current, i, cur_c),
            "previous": _value_at(metric, history, spans.previous, i, prev_c),
            "last_year": _value_at(metric, history, spans.last_year, i, ly_c),
        }
        for i in range(spans.current.days)
    ]


def _month_points(data: DashboardData, metric: str, history: DailyHistory, request: ResolvedRequest) -> List[dict]:
    cur_c = _customer_map(data, metric, request.spans.current, True)
    ly_c = _customer_map(data, metric, request.spans.last_year, True)
    ref, ly_end = request.ref, request.spans.last_year.end
    points = []
    for first in month_buckets(request.spans.current):
        is_current = first.month == ref.month
        ly_first = date(first.year - 1, first.month, 1)
        cur = history.month_totals(first.year, first.month, until=ref if is_current else None)
        ly = history.month_totals(ly_first.year, ly_first.month, until=ly_end if is_current else None)
        points.append({
            "label": month_key(first), "value": metric_value(metric, cur, cur_c.get(first, 0)), "previous": None,
            "last_year": metric_value(metric, ly, ly_c.get(ly_first, 0)),
        })
    return points


def month_weeks(span: DateRange) -> List[DateRange]:
    """Semanas de calendário (segunda a domingo) do intervalo, cortadas nas pontas."""
    weeks, start = [], span.start
    while start <= span.end:
        end = min(start + timedelta(days=SUNDAY - start.weekday()), span.end)
        weeks.append(DateRange(start, end))
        start = end + timedelta(days=1)
    return weeks


def _same_days(span: Optional[DateRange], week: DateRange) -> Optional[DateRange]:
    """Mesmos dias do mês da semana `week` no mês de `span`, cortados em `span` (None se não houver)."""
    if span is None:
        return None
    last = last_day_of_month(span.start.year, span.start.month)
    start = span.start.replace(day=min(week.start.day, last))
    end = min(span.start.replace(day=min(week.end.day, last)), span.end)
    if week.start.day > last or start > end:
        return None
    return DateRange(start, end)


def _week_value(data: DashboardData, metric: str, history: DailyHistory, span: Optional[DateRange]) -> Optional[float]:
    if span is None:
        return None
    customers = data.customers(span) if needs_customers(metric) else 0
    return metric_value(metric, history.totals(span), customers)


def _week_points(data: DashboardData, metric: str, history: DailyHistory, spans: PeriodSpans) -> List[dict]:
    """Gráfico do `MES`: uma barra por semana; anterior e ano anterior somam os mesmos dias do mês."""
    return [
        {
            "label": week.start.isoformat(),
            "end": week.end.isoformat(),
            "value": _week_value(data, metric, history, week),
            "previous": _week_value(data, metric, history, _same_days(spans.previous, week)),
            "last_year": _week_value(data, metric, history, _same_days(spans.last_year, week)),
        }
        for week in month_weeks(spans.current)
    ]
