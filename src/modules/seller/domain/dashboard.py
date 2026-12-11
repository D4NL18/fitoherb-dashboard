"""
Regras puras de cálculo do Dashboard do Vendedor (período, dias úteis, meta e positivação).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import re
from typing import Tuple

from src.modules.dashboard.domain.periods import last_day_of_month
from src.modules.dashboard.domain.workdays import load_holidays, workdays_in_range
from src.modules.seller.domain.exceptions import InvalidPeriodError

_MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")


@dataclass(frozen=True)
class SellerPeriodProgress:
    """Progresso de dias úteis no mês solicitado."""

    month: str
    month_start: date
    month_end: date
    workdays_total: int
    workdays_elapsed: int
    workdays_remaining: int


@dataclass(frozen=True)
class SellerGoalSummary:
    """Progresso de meta mensal do vendedor."""

    target: float
    invoiced: float
    gap: float
    attainment_pct: float
    daily_needed: float
    expected_to_date_pct: float
    source: str


def parse_month_param(month: str | None, reference_date: date) -> Tuple[int, int]:
    """Valida e converte `YYYY-MM` em `(year, month)`. Se omitido, usa o mês de `reference_date`."""
    if not month:
        return reference_date.year, reference_date.month
    cleaned = month.strip()
    if not _MONTH_RE.match(cleaned):
        raise InvalidPeriodError(f"Mês inválido '{month}'. Use o formato YYYY-MM.")
    year_str, month_str = cleaned.split("-")
    return int(year_str), int(month_str)


def compute_period_progress(year: int, month: int, reference_date: date) -> SellerPeriodProgress:
    """Calcula dias úteis totais, decorridos e restantes no mês (usando feriados oficiais)."""
    calendar = load_holidays()
    start = date(year, month, 1)
    end = date(year, month, last_day_of_month(year, month))

    total = max(1, workdays_in_range(start, end, calendar))
    if reference_date < start:
        elapsed = 0
        remaining = total
    elif reference_date >= end:
        elapsed = total
        remaining = 0
    else:
        elapsed = workdays_in_range(start, reference_date, calendar)
        remaining = max(0, total - elapsed)

    return SellerPeriodProgress(
        month=f"{year:04d}-{month:02d}",
        month_start=start,
        month_end=end,
        workdays_total=total,
        workdays_elapsed=elapsed,
        workdays_remaining=remaining,
    )


def compute_goal_summary(
    target: float,
    invoiced: float,
    period: SellerPeriodProgress,
    source: str,
) -> SellerGoalSummary:
    """Calcula atingimento, gap, necessidade diária e meta proporcional esperada até a data."""
    safe_target = max(0.0, round(target, 2))
    safe_invoiced = round(invoiced, 2)
    gap = round(max(0.0, safe_target - safe_invoiced), 2)
    attainment_pct = round((safe_invoiced / safe_target) * 100.0, 1) if safe_target > 0 else 0.0
    daily_needed = round(gap / period.workdays_remaining, 2) if period.workdays_remaining > 0 else gap
    expected_to_date_pct = (
        round((period.workdays_elapsed / period.workdays_total) * 100.0, 1)
        if period.workdays_total > 0
        else 0.0
    )

    return SellerGoalSummary(
        target=safe_target,
        invoiced=safe_invoiced,
        gap=gap,
        attainment_pct=attainment_pct,
        daily_needed=daily_needed,
        expected_to_date_pct=expected_to_date_pct,
        source=source,
    )
