"""Resolução das metas efetivas (dashboard > ERP) e montagem do bloco `goal` do overview (P-185)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, Mapping, Optional

from src.modules.dashboard.domain.constants import BUSINESS_HOURS_PER_DAY, MONEY_DECIMALS, RATIO_DECIMALS
from src.modules.dashboard.domain.goals import (
    SOURCE_DASHBOARD,
    SOURCE_ERP,
    SOURCE_NONE,
    GoalInputs,
    daily_goal_for,
    expected_pct_month,
    expected_pct_week,
    expected_pct_year,
    month_key,
    week_goal,
    year_goal,
)
from src.modules.dashboard.domain.periods import DateRange, Period
from src.modules.dashboard.domain.workdays import HolidayCalendar, workdays_left_including_today
from src.modules.dashboard.domain.today import elapsed_business_hours


@dataclass(frozen=True)
class GoalSources:
    """Metas por mês (`YYYY-MM`) vindas do dashboard (GCS/local) e do ERP (`MetaMes`)."""

    dashboard: Mapping[str, float]
    erp: Mapping[str, float]

    def effective(self) -> Dict[str, float]:
        merged = {k: v for k, v in self.erp.items() if v > 0}
        merged.update({k: v for k, v in self.dashboard.items() if v > 0})
        return merged

    def source_of(self, month: str) -> str:
        if self.dashboard.get(month, 0) > 0:
            return SOURCE_DASHBOARD
        if self.erp.get(month, 0) > 0:
            return SOURCE_ERP
        return SOURCE_NONE


@dataclass(frozen=True)
class GoalContext:
    """Entradas para o bloco de meta de um período."""

    period: Period
    ref: date
    span: DateRange
    today: date
    now: datetime
    achieved: float
    revenue_by_day: Mapping[date, float]
    calendar: HolidayCalendar


def _blank_goal(achieved: float, workdays_left: int) -> dict:
    return {
        "value": None, "source": SOURCE_NONE, "achieved": round(achieved, MONEY_DECIMALS), "achieved_pct": None,
        "expected_pct_to_date": None, "workdays_left": workdays_left, "daily_goal": None, "incomplete": False,
    }


def _expected_day(ctx: GoalContext) -> float:
    if ctx.ref < ctx.today:
        return 1.0
    return round(elapsed_business_hours(ctx.now) / BUSINESS_HOURS_PER_DAY, RATIO_DECIMALS)


def _period_goal_value(ctx: GoalContext, inputs: GoalInputs) -> tuple[Optional[float], Optional[float], bool]:
    """(meta do período, esperado até hoje, incompleta?) conforme o período (P-185)."""
    cal, goals = ctx.calendar, inputs.month_goals
    if ctx.period is Period.DIA:
        return daily_goal_for(ctx.ref, inputs), _expected_day(ctx), False
    if ctx.period is Period.SEMANA:
        return week_goal(ctx.ref, inputs), expected_pct_week(ctx.ref, cal), False
    if ctx.period is Period.MES:
        return goals.get(month_key(ctx.ref)), expected_pct_month(ctx.ref, cal), False
    summary = year_goal(ctx.ref.year, goals)
    return (summary.value or None), expected_pct_year(ctx.ref, goals, cal), summary.incomplete


def build_goal_block(ctx: GoalContext, sources: GoalSources) -> dict:
    """Bloco `goal` do overview; sem meta aplicável devolve `source = NONE` e valores nulos."""
    inputs = GoalInputs(sources.effective(), ctx.revenue_by_day, ctx.calendar)
    left = workdays_left_including_today(ctx.ref, ctx.calendar)
    value, expected, incomplete = _period_goal_value(ctx, inputs)
    if not value:
        return _blank_goal(ctx.achieved, left)
    day_goal = daily_goal_for(ctx.ref, inputs)
    return {
        "value": round(value, MONEY_DECIMALS),
        "source": _period_source(ctx, sources),
        "achieved": round(ctx.achieved, MONEY_DECIMALS),
        "achieved_pct": round(ctx.achieved / value, RATIO_DECIMALS),
        "expected_pct_to_date": None if expected is None else round(expected, RATIO_DECIMALS),
        "workdays_left": left,
        "daily_goal": None if day_goal is None else round(day_goal, MONEY_DECIMALS),
        "incomplete": incomplete,
    }


def _period_source(ctx: GoalContext, sources: GoalSources) -> str:
    """ANO: DASHBOARD se algum mês tem meta própria; senão ERP. Demais: fonte do mês de referência."""
    if ctx.period is not Period.ANO:
        return sources.source_of(month_key(ctx.ref))
    months = [f"{ctx.ref.year:04d}-{m:02d}" for m in range(1, 13)]
    found = {sources.source_of(m) for m in months}
    if SOURCE_DASHBOARD in found:
        return SOURCE_DASHBOARD
    return SOURCE_ERP if SOURCE_ERP in found else SOURCE_NONE
