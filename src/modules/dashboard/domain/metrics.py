"""Métricas de vendas e comparações (P-175, P-176, P-178..P-183): funções puras, sem I/O."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from src.modules.dashboard.domain.constants import MONEY_DECIMALS, RATIO_DECIMALS
from src.modules.dashboard.domain.periods import DateRange


def round_money(value: float) -> float:
    return round(float(value), MONEY_DECIMALS)


def round_ratio(value: Optional[float]) -> Optional[float]:
    return None if value is None else round(float(value), RATIO_DECIMALS)


def safe_div(numerator: float, denominator: float) -> float:
    """Divisão que devolve 0.0 quando o denominador é zero."""
    return 0.0 if not denominator else numerator / denominator


def delta_pct(current: Optional[float], base: Optional[float]) -> Optional[float]:
    """Variação relativa; `None` quando a base é 0 ou ausente (P-175)."""
    if current is None or not base:
        return None
    return round_ratio((current - base) / abs(base))


def gross_margin(net_sales: float, cmv: float) -> float:
    """Margem bruta em R$ = venda líquida − CMV (P-179, decisão da conciliação T1 §3.1)."""
    return net_sales - cmv


def gross_margin_pct(net_sales: float, cmv: float) -> Optional[float]:
    """Margem bruta como fração da venda líquida; `None` quando a venda líquida é ≤ 0 (P-179)."""
    if net_sales <= 0:
        return None
    return round_ratio(gross_margin(net_sales, cmv) / net_sales)


def avg_ticket(revenue: float, invoices: int) -> float:
    """Ticket médio = faturamento / notas distintas (P-180)."""
    return safe_div(revenue, invoices)


def orders_per_customer(invoices: int, customers: int) -> float:
    """Pedidos por cliente = notas distintas / clientes (P-182)."""
    return safe_div(invoices, customers)


@dataclass(frozen=True)
class ComparisonPoint:
    """Valor de referência (período anterior ou ano anterior) com deltas."""

    value: Optional[float]
    delta_abs: Optional[float]
    delta_pct: Optional[float]
    start: date
    end: date


@dataclass(frozen=True)
class Comparison:
    """Objeto reutilizado em todo KPI (contrato §1)."""

    value: Optional[float]
    previous: Optional[ComparisonPoint]
    last_year: Optional[ComparisonPoint]


def build_point(current: Optional[float], base: Optional[float], span: DateRange) -> ComparisonPoint:
    """Ponto de comparação de um valor monetário/quantidade (delta absoluto e relativo)."""
    if current is None or base is None:
        return ComparisonPoint(base, None, None, span.start, span.end)
    return ComparisonPoint(round_money(base), round_money(current - base), delta_pct(current, base), span.start, span.end)


def build_point_pp(current: Optional[float], base: Optional[float], span: DateRange) -> ComparisonPoint:
    """Ponto de comparação de um percentual: delta em fração (0.008 = 0,8 p.p.) e sem deltaPct."""
    if current is None or base is None:
        return ComparisonPoint(round_ratio(base), None, None, span.start, span.end)
    return ComparisonPoint(round_ratio(base), round_ratio(current - base), None, span.start, span.end)


@dataclass(frozen=True)
class ComparisonInput:
    """Valores atuais e de referência para montar um `Comparison`."""

    current: Optional[float]
    previous: Optional[float]
    last_year: Optional[float]
    previous_span: Optional[DateRange]
    last_year_span: Optional[DateRange]
    as_pp: bool = False


def build_comparison(data: ComparisonInput) -> Comparison:
    """Monta o `Comparison`; `previous` fica `None` quando não há período anterior (ANO)."""
    make_point = build_point_pp if data.as_pp else build_point
    previous = None
    if data.previous_span is not None:
        previous = make_point(data.current, data.previous, data.previous_span)
    last_year = None
    if data.last_year_span is not None:
        last_year = make_point(data.current, data.last_year, data.last_year_span)
    current = round_ratio(data.current) if data.as_pp else (None if data.current is None else round_money(data.current))
    return Comparison(current, previous, last_year)
