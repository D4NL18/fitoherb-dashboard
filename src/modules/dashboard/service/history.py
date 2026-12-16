"""Histórico diário agregado em memória (vendas + CMV) e somatórios por intervalo — base de overview/séries/sugestões.
Notas não atravessam dias, então faturamento, notas e SKUs-por-nota são aditivos por dia (clientes distintos NÃO são)."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Dict, Iterable, List, Mapping

from src.modules.dashboard.domain.metrics import avg_ticket, gross_margin, safe_div
from src.modules.dashboard.domain.periods import DateRange, last_day_of_month
from src.modules.dashboard.domain.workdays import iter_days
from src.modules.dashboard.repository.records import DailyCost, DailySales


@dataclass(frozen=True)
class Totals:
    """Soma de um intervalo: faturamento líquido, notas, SKUs por nota, CMV e bonificações recebidas."""

    revenue: float = 0.0
    invoices: int = 0
    sku_lines: int = 0
    cmv: float = 0.0
    supplier_bonuses: float = 0.0

    @property
    def margin(self) -> float:
        return gross_margin(self.revenue, self.cmv)

    @property
    def margin_with_bonuses(self) -> float:
        return self.margin + self.supplier_bonuses

    @property
    def ticket(self) -> float:
        return avg_ticket(self.revenue, self.invoices)

    @property
    def skus_per_order(self) -> float:
        return safe_div(self.sku_lines, self.invoices)


@dataclass
class DailyHistory:
    """Faturamento, CMV e bonificações recebidas por dia; `merge_*` sobrescreve o dia."""

    sales: Dict[date, DailySales] = field(default_factory=dict)
    costs: Dict[date, float] = field(default_factory=dict)
    bonuses: Dict[date, float] = field(default_factory=dict)

    @classmethod
    def build(cls, sales: Iterable[DailySales], costs: Iterable[DailyCost]) -> "DailyHistory":
        cost_list = list(costs)
        return cls(
            {s.day: s for s in sales},
            {c.day: c.cmv for c in cost_list},
            {c.day: c.supplier_bonuses for c in cost_list if c.supplier_bonuses},
        )

    def day_totals(self, day: date) -> Totals:
        sale = self.sales.get(day)
        cmv = self.costs.get(day, 0.0)
        bonuses = self.bonuses.get(day, 0.0)
        if sale is None:
            return Totals(cmv=cmv, supplier_bonuses=bonuses)
        return Totals(sale.revenue, sale.invoices, sale.sku_lines, cmv, bonuses)

    def totals(self, span: DateRange) -> Totals:
        revenue = invoices = sku_lines = 0
        cmv = bonuses = 0.0
        for day in iter_days(span.start, span.end):
            t = self.day_totals(day)
            revenue += t.revenue
            invoices += t.invoices
            sku_lines += t.sku_lines
            cmv += t.cmv
            bonuses += t.supplier_bonuses
        return Totals(revenue, invoices, sku_lines, cmv, bonuses)

    def revenue_by_day(self) -> Mapping[date, float]:
        return {day: s.revenue for day, s in self.sales.items()}

    def month_totals(self, year: int, month: int, until: date | None = None) -> Totals:
        """Totais do mês (opcionalmente cortado em `until`)."""
        last = date(year, month, last_day_of_month(year, month))
        end = min(last, until) if until else last
        return self.totals(DateRange(date(year, month, 1), end)) if end >= date(year, month, 1) else Totals()

    def daily_points(self, span: DateRange) -> List[tuple[date, Totals]]:
        return [(day, self.day_totals(day)) for day in iter_days(span.start, span.end)]
