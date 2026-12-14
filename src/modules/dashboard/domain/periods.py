"""Períodos do dashboard e comparações "mesmo dia" (P-174, P-175, P-176): funções puras, sem I/O."""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum
from typing import Optional

from src.modules.dashboard.domain.constants import DAYS_IN_WEEK, MIN_DATE
from src.modules.dashboard.domain.exceptions import InvalidParametersError


class Period(str, Enum):
    """Períodos suportados (P-174)."""

    DIA = "DIA"
    SEMANA = "SEMANA"
    MES = "MES"
    ANO = "ANO"

    @classmethod
    def parse(cls, raw: str) -> "Period":
        try:
            return cls(str(raw).strip().upper())
        except ValueError:
            raise InvalidParametersError(fields=("period",)) from None


@dataclass(frozen=True)
class DateRange:
    """Intervalo de datas fechado nas duas pontas."""

    start: date
    end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


def last_day_of_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def _same_day_in(year: int, month: int, day: int) -> date:
    """Mesmo dia no mês/ano indicados; se não existir, usa o último dia do mês (31→30, 29/02→28/02)."""
    return date(year, month, min(day, last_day_of_month(year, month)))


def _month_before(ref: date) -> tuple[int, int]:
    return (ref.year - 1, 12) if ref.month == 1 else (ref.year, ref.month - 1)


def week_start(ref: date) -> date:
    """Segunda-feira da semana de `ref`."""
    return ref - timedelta(days=ref.weekday())


def full_period_bounds(period: Period, ref: date) -> "tuple[date, date]":
    """Limites do período INTEIRO que contém `ref` (dia; segunda a domingo; mês; ano), usados para comparar com a meta."""
    if period is Period.DIA:
        return ref, ref
    if period is Period.SEMANA:
        monday = week_start(ref)
        return monday, monday + timedelta(days=6)
    if period is Period.MES:
        first = ref.replace(day=1)
        nxt = (first + timedelta(days=32)).replace(day=1)
        return first, nxt - timedelta(days=1)
    return date(ref.year, 1, 1), date(ref.year, 12, 31)


def resolve_period(period: Period, ref: date) -> DateRange:
    """Intervalo do período corrente terminando em `ref` (P-174)."""
    if period is Period.DIA:
        return DateRange(ref, ref)
    if period is Period.SEMANA:
        return DateRange(week_start(ref), ref)
    if period is Period.MES:
        return DateRange(ref.replace(day=1), ref)
    return DateRange(date(ref.year, 1, 1), ref)


def previous_range(period: Period, ref: date) -> Optional[DateRange]:
    """Período anterior cortado no mesmo ponto (P-175); `None` em ANO (apenas YoY)."""
    if period is Period.ANO:
        return None
    if period is Period.SEMANA:
        return DateRange(week_start(ref) - timedelta(days=DAYS_IN_WEEK), ref - timedelta(days=DAYS_IN_WEEK))
    year, month = _month_before(ref)
    end = _same_day_in(year, month, ref.day)
    start = end if period is Period.DIA else date(year, month, 1)
    return DateRange(start, end)


def _iso_week_monday_last_year(ref: date) -> date:
    """Segunda-feira da semana ISO de mesmo número no ano ISO anterior (W53 sem par usa a última semana)."""
    iso_year, iso_week, _ = ref.isocalendar()
    target_year = iso_year - 1
    last_week = date(target_year, 12, 28).isocalendar()[1]  # 28/12 está sempre na última semana ISO
    return date.fromisocalendar(target_year, min(iso_week, last_week), 1)


def last_year_range(period: Period, ref: date) -> DateRange:
    """Mesmo intervalo de calendário no ano anterior (P-176)."""
    if period is Period.SEMANA:
        monday = _iso_week_monday_last_year(ref)
        return DateRange(monday, monday + timedelta(days=ref.weekday()))
    end = _same_day_in(ref.year - 1, ref.month, ref.day)
    if period is Period.DIA:
        return DateRange(end, end)
    if period is Period.MES:
        return DateRange(end.replace(day=1), end)
    return DateRange(date(ref.year - 1, 1, 1), end)


def validate_reference_date(ref: date, today: date) -> None:
    """Rejeita data futura ou anterior ao início do histórico (DSH-001)."""
    if ref > today or ref < MIN_DATE:
        raise InvalidParametersError(fields=("date",))
