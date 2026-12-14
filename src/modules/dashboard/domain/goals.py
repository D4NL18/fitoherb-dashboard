"""Metas (P-185, P-188): meta diária/semanal/anual, esperado até hoje, sugestões e validação. Funções puras."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Mapping, Optional, Sequence

from src.modules.dashboard.domain.constants import (
    DAYS_IN_WEEK,
    DEFAULT_AVG3_PLUS_PCT,
    DEFAULT_LY_PLUS_PCT,
    GOAL_MONTHS_AHEAD,
    GOAL_MONTHS_BACK,
    MAX_GOAL_VALUE,
    MAX_SUGGESTION_PCT,
    MONEY_DECIMALS,
    MONTHS_IN_YEAR,
)
from src.modules.dashboard.domain.exceptions import InvalidGoalError, InvalidParametersError
from src.modules.dashboard.domain.periods import week_start
from src.modules.dashboard.domain.workdays import (
    HolidayCalendar,
    is_workday,
    iter_days,
    month_end,
    workdays_in_range,
    workdays_left_including_today,
)

MONTH_PATTERN = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
SOURCE_DASHBOARD = "DASHBOARD"
SOURCE_ERP = "ERP_SELLERS"
SOURCE_NONE = "NONE"
AVG_MONTHS = 3


def month_key(day: date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def parse_month(raw: str) -> date:
    """`YYYY-MM` → primeiro dia do mês; formato inválido → DSH-001."""
    match = MONTH_PATTERN.match(str(raw))
    if not match:
        raise InvalidParametersError(fields=("month",))
    return date(int(match.group(1)), int(match.group(2)), 1)


def shift_months(first_day: date, delta: int) -> date:
    """Primeiro dia do mês deslocado `delta` meses."""
    index = first_day.year * MONTHS_IN_YEAR + (first_day.month - 1) + delta
    return date(index // MONTHS_IN_YEAR, index % MONTHS_IN_YEAR + 1, 1)


def validate_goal(month: date, value: float, today: date) -> None:
    """Valor > 0 e ≤ 1e8; mês entre o mês corrente − 1 e + 12 (DSH-002)."""
    fields: List[str] = []
    if not (0 < value <= MAX_GOAL_VALUE):
        fields.append("value")
    current = today.replace(day=1)
    if not (shift_months(current, -GOAL_MONTHS_BACK) <= month.replace(day=1) <= shift_months(current, GOAL_MONTHS_AHEAD)):
        fields.append("month")
    if fields:
        raise InvalidGoalError(fields=fields)


def daily_goal(month_goal: float, invoiced_until_yesterday: float, workdays_left: int) -> float:
    """Meta do dia = (metaMês − faturadoAteOntem) / diasÚteisRestantesIncluindoHoje, mínimo 0 (P-185)."""
    if workdays_left <= 0:
        return 0.0
    return max(0.0, (month_goal - invoiced_until_yesterday) / workdays_left)


@dataclass(frozen=True)
class GoalInputs:
    """Metas por mês (`YYYY-MM`), faturamento por dia e calendário de feriados usados nos cálculos de meta."""

    month_goals: Mapping[str, float]
    revenue_by_day: Mapping[date, float]
    calendar: HolidayCalendar


def _revenue_before(day: date, revenue_by_day: Mapping[date, float]) -> float:
    first = day.replace(day=1)
    return sum(revenue_by_day.get(d, 0.0) for d in iter_days(first, day) if d < day)


def daily_goal_for(day: date, inputs: GoalInputs) -> Optional[float]:
    """Meta do dia `day` com o faturado do mês até a véspera; `None` sem meta cadastrada ou em dia não útil."""
    goal = inputs.month_goals.get(month_key(day))
    if goal is None or not is_workday(day, inputs.calendar):
        return None
    revenue_before = _revenue_before(day, inputs.revenue_by_day)
    return daily_goal(goal, revenue_before, workdays_left_including_today(day, inputs.calendar))


def week_goal(ref: date, inputs: GoalInputs) -> Optional[float]:
    """Meta da semana (segunda → `ref`) = soma das metas diárias dos dias úteis do intervalo; `None` sem nenhuma meta."""
    parts = [daily_goal_for(d, inputs) for d in iter_days(week_start(ref), ref)]
    known = [p for p in parts if p is not None]
    return sum(known) if known else None


def prorated_goal(month_goals: Mapping[str, float], first: date, last: date, cal: HolidayCalendar) -> Optional[float]:
    """Meta do intervalo [first, last]: soma, por mês tocado, da meta mensal x (dias úteis do intervalo no mês / dias úteis
    do mês). Mês inteiro devolve a meta do mês; ano inteiro, a soma do ano; dia ou semana, a fatia proporcional.
    `None` quando nenhum mês do intervalo tem meta cadastrada."""
    total, found = 0.0, False
    month_first = first.replace(day=1)
    while month_first <= last:
        goal = month_goals.get(month_key(month_first))
        month_last = month_end(month_first)
        month_workdays = workdays_in_range(month_first, month_last, cal)
        if goal and month_workdays > 0:
            span_workdays = workdays_in_range(max(first, month_first), min(last, month_last), cal)
            total += goal * span_workdays / month_workdays
            found = True
        month_first = shift_months(month_first, 1)
    return total if found else None


@dataclass(frozen=True)
class YearGoal:
    value: float
    missing_months: List[str]

    @property
    def incomplete(self) -> bool:
        return bool(self.missing_months)


def year_goal(year: int, month_goals: Mapping[str, float]) -> YearGoal:
    """Meta do ano = soma das metas mensais cadastradas; lista meses sem meta (aviso 'meta incompleta')."""
    keys = [f"{year:04d}-{m:02d}" for m in range(1, MONTHS_IN_YEAR + 1)]
    return YearGoal(sum(month_goals[k] for k in keys if k in month_goals), [k for k in keys if k not in month_goals])


def expected_pct_month(ref: date, cal: HolidayCalendar) -> float:
    """Fração esperada da meta do mês até `ref` (dias úteis decorridos / dias úteis do mês)."""
    first = ref.replace(day=1)
    total = workdays_in_range(first, month_end(ref), cal)
    return 0.0 if total == 0 else workdays_in_range(first, ref, cal) / total


def expected_pct_week(ref: date, cal: HolidayCalendar) -> float:
    """Fração esperada da semana até `ref` (dias úteis decorridos / dias úteis seg–dom)."""
    monday = week_start(ref)
    total = workdays_in_range(monday, monday + timedelta(days=DAYS_IN_WEEK - 1), cal)
    return 0.0 if total == 0 else workdays_in_range(monday, ref, cal) / total


def expected_pct_year(ref: date, month_goals: Mapping[str, float], cal: HolidayCalendar) -> Optional[float]:
    """Fração esperada da meta anual: meses encerrados inteiros + mês corrente proporcional; `None` sem metas."""
    summary = year_goal(ref.year, month_goals)
    if summary.value <= 0:
        return None
    expected = sum(month_goals.get(f"{ref.year:04d}-{m:02d}", 0.0) for m in range(1, ref.month))
    expected += month_goals.get(month_key(ref), 0.0) * expected_pct_month(ref, cal)
    return expected / summary.value


def cumulative_goal_curve(month_goal: float, ref: date, cal: HolidayCalendar) -> Dict[date, float]:
    """Meta acumulada dia a dia (distribuída linearmente pelos dias úteis do mês) até `ref`, para a linha do gráfico."""
    first = ref.replace(day=1)
    total = workdays_in_range(first, month_end(ref), cal)
    curve: Dict[date, float] = {}
    for day in iter_days(first, ref):
        done = workdays_in_range(first, day, cal)
        curve[day] = 0.0 if total == 0 else round(month_goal * done / total, MONEY_DECIMALS)
    return curve


@dataclass(frozen=True)
class Suggestion:
    id: str
    label: str
    pct: Optional[float]
    value: float


def validate_pct(pct: float, field: str) -> float:
    if not (0 <= pct <= MAX_SUGGESTION_PCT):
        raise InvalidParametersError(fields=(field,))
    return pct


def _pct_label(pct: float) -> str:
    return f"{round(pct * 100, 1):g}%"


@dataclass(frozen=True)
class SuggestionInput:
    """Bases para as sugestões de meta (P-188)."""

    last_year_revenue: Optional[float]
    complete_previous_months: Sequence[float]
    erp_goal: Optional[float]
    ly_pct: float = DEFAULT_LY_PLUS_PCT
    avg3_pct: float = DEFAULT_AVG3_PLUS_PCT


def build_suggestions(data: SuggestionInput) -> List[Suggestion]:
    """Sugestões LY_PLUS, AVG3_PLUS e ERP; sugestões sem base positiva são omitidas."""
    result: List[Suggestion] = []
    if data.last_year_revenue and data.last_year_revenue > 0:
        value = round(data.last_year_revenue * (1 + data.ly_pct), MONEY_DECIMALS)
        result.append(Suggestion("LY_PLUS", f"Ano anterior +{_pct_label(data.ly_pct)}", data.ly_pct, value))
    recent = list(data.complete_previous_months)[:AVG_MONTHS]
    average = sum(recent) / len(recent) if recent else 0.0
    if average > 0:
        value = round(average * (1 + data.avg3_pct), MONEY_DECIMALS)
        result.append(Suggestion("AVG3_PLUS", f"Média 3 meses +{_pct_label(data.avg3_pct)}", data.avg3_pct, value))
    if data.erp_goal and data.erp_goal > 0:
        result.append(Suggestion("ERP", "Meta ERP (vendedores)", None, round(data.erp_goal, MONEY_DECIMALS)))
    return result
