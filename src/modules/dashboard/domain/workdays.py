"""Dias úteis (seg–sex menos feriados nacionais e de Salvador/BA) — P-177. Funções puras; feriados vêm de config/holidays.json."""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import FrozenSet, Iterable, Optional

from src.modules.dashboard.domain.periods import last_day_of_month

HOLIDAYS_PATH = Path(__file__).resolve().parent.parent / "config" / "holidays.json"
SATURDAY_INDEX = 5  # date.weekday(): segunda = 0 ... sábado = 5, domingo = 6


@dataclass(frozen=True)
class HolidayCalendar:
    """Conjunto imutável de feriados."""

    holidays: FrozenSet[date]

    def is_holiday(self, day: date) -> bool:
        return day in self.holidays


@lru_cache(maxsize=1)
def load_holidays(path: Optional[Path] = None) -> HolidayCalendar:
    """Carrega o calendário versionado; arquivo ausente resulta em calendário vazio (apenas fins de semana)."""
    target = path or HOLIDAYS_PATH
    if not target.exists():
        return HolidayCalendar(frozenset())
    payload = json.loads(target.read_text(encoding="utf-8"))
    return HolidayCalendar(frozenset(date.fromisoformat(item["date"]) for item in payload.get("holidays", [])))


def is_workday(day: date, calendar: HolidayCalendar) -> bool:
    """Segunda a sexta que não seja feriado."""
    return day.weekday() < SATURDAY_INDEX and not calendar.is_holiday(day)


def iter_days(start: date, end: date) -> Iterable[date]:
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def workdays_in_range(start: date, end: date, calendar: HolidayCalendar) -> int:
    """Quantidade de dias úteis no intervalo fechado [start, end]."""
    return sum(1 for day in iter_days(start, end) if is_workday(day, calendar))


def month_end(day: date) -> date:
    return day.replace(day=last_day_of_month(day.year, day.month))


def workdays_left_including_today(ref: date, calendar: HolidayCalendar) -> int:
    """Dias úteis de `ref` até o fim do mês, contando `ref` quando for útil (P-185)."""
    return workdays_in_range(ref, month_end(ref), calendar)
