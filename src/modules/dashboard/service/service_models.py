"""Tipos compartilhados da camada de serviço do Dashboard: pedido, pedido resolvido, resultado e dependências injetáveis."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Callable, Optional

from src.modules.dashboard.domain.periods import Period
from src.modules.dashboard.domain.workdays import HolidayCalendar
from src.modules.dashboard.service.cache import ttl_for_range
from src.modules.dashboard.service.geocoding import CityGeocoder
from src.modules.dashboard.service.overview_builder import PeriodSpans


@dataclass(frozen=True)
class ReportRequest:
    """Período (texto, validado no domínio) e data de referência opcional (padrão: hoje)."""

    period: str
    ref: Optional[date] = None


@dataclass(frozen=True)
class ResolvedRequest:
    """Pedido validado: período, data de referência, hoje e intervalos de comparação."""

    period: Period
    ref: date
    today: date
    spans: PeriodSpans

    @property
    def ttl(self) -> float:
        return ttl_for_range(self.spans.current.end, self.today)

    @property
    def reference(self) -> dict:
        span = self.spans.current
        return {"period": self.period.value, "date": self.ref, "start": span.start, "end": span.end}


@dataclass(frozen=True)
class ServiceResult:
    """Dados + idade do cache em segundos + intervalo de referência (quando aplicável)."""

    data: dict
    cache_age_seconds: int
    reference: Optional[dict] = None
    extra_meta: Optional[dict] = None


@dataclass
class ServiceDependencies:
    """Dependências injetáveis (testes usam repositório e store falsos e relógio fixo)."""

    repository: Any = None
    goals_store: Any = None
    geocoder: Optional[CityGeocoder] = None
    clock: Optional[Callable[[], datetime]] = None
    calendar: Optional[HolidayCalendar] = None
