"""Apoio à definição da meta mensal (P-188): histórico do mesmo mês, meses anteriores e sugestões calculadas. Sem I/O."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Optional

from src.modules.dashboard.domain.constants import MIN_DATE, MONEY_DECIMALS, RATIO_DECIMALS
from src.modules.dashboard.domain.goals import SuggestionInput, build_suggestions, month_key, shift_months
from src.modules.dashboard.domain.workdays import HolidayCalendar, month_end, workdays_in_range
from src.modules.dashboard.service.goal_resolver import GoalSources
from src.modules.dashboard.service.history import DailyHistory

SUGGESTION_PREVIOUS_MONTHS = 3


@dataclass(frozen=True)
class SuggestionContext:
    """Entradas externas do cálculo: metas conhecidas, percentuais editáveis (ly, avg3), hoje e feriados."""

    goals: GoalSources
    ly_pct: float
    avg3_pct: float
    today: date
    calendar: HolidayCalendar


def _same_month_history(target: date, history: DailyHistory, goals: GoalSources) -> List[dict]:
    rows = []
    for year in range(MIN_DATE.year, target.year):
        revenue = history.month_totals(year, target.month).revenue
        goal = goals.dashboard.get(f"{year:04d}-{target.month:02d}")
        achieved = round(revenue / goal, RATIO_DECIMALS) if goal else None
        rows.append({"year": year, "revenue": round(revenue, MONEY_DECIMALS), "goal": goal, "achieved_pct": achieved})
    return rows


def _previous_months(target: date, history: DailyHistory, today: date) -> List[dict]:
    rows = []
    for back in range(1, SUGGESTION_PREVIOUS_MONTHS + 1):
        first = shift_months(target, -back)
        is_partial = first.year == today.year and first.month == today.month
        revenue = history.month_totals(first.year, first.month, until=today if is_partial else None).revenue
        rows.append({"month": month_key(first), "revenue": round(revenue, MONEY_DECIMALS), "is_partial": is_partial})
    return rows


def _suggestion_input(target: date, history: DailyHistory, previous: List[dict], erp_goal: Optional[float], ctx: SuggestionContext) -> SuggestionInput:
    return SuggestionInput(
        last_year_revenue=history.month_totals(target.year - 1, target.month).revenue,
        complete_previous_months=[p["revenue"] for p in previous if not p["is_partial"]],
        erp_goal=erp_goal, ly_pct=ctx.ly_pct, avg3_pct=ctx.avg3_pct,
    )


def build_suggestion_payload(target: date, history: DailyHistory, ctx: SuggestionContext) -> dict:
    """Payload de `/goals/{month}/suggestions`: histórico, dias úteis do mês-alvo e sugestões LY+/AVG3+/ERP."""
    previous = _previous_months(target, history, ctx.today)
    erp_goal = ctx.goals.erp.get(month_key(target))
    suggestions = build_suggestions(_suggestion_input(target, history, previous, erp_goal, ctx))
    return {
        "month": month_key(target),
        "workdays": workdays_in_range(target, month_end(target), ctx.calendar),
        "history": {"same_month_previous_years": _same_month_history(target, history, ctx.goals), "previous_months": previous},
        "erp_sellers_goal": erp_goal,
        "suggestions": [vars(s) for s in suggestions],
    }
