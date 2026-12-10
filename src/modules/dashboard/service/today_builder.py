"""Montagem do payload do Relatório do Dia (P-187, P-189, P-190, P-191) a partir de registros agregados. Sem I/O."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List, Optional, Sequence

from src.modules.dashboard.domain.constants import BUSINESS_END, BUSINESS_START, MONEY_DECIMALS
from src.modules.dashboard.domain.metrics import avg_ticket
from src.modules.dashboard.domain.order_stages import IN_FLOW_STATUSES, ordered_stages
from src.modules.dashboard.domain.today import (
    CompositionInput,
    ForecastInput,
    build_composition,
    compute_forecast,
    share_of,
)
from src.modules.dashboard.repository.records import (
    CompositionRow,
    DailySales,
    MovementTotals,
    SellerDiscountRow,
    StatusRow,
)


@dataclass(frozen=True)
class TodayRaw:
    """Registros agregados do dia vindos do repositório."""

    sales: Optional[DailySales]
    customers: int
    statuses: Sequence[StatusRow]
    composition: Sequence[CompositionRow]
    movements: MovementTotals
    sellers: Sequence[SellerDiscountRow]


@dataclass(frozen=True)
class TodayContext:
    now: datetime
    day_goal: Optional[float]
    is_workday: bool


def _open_orders(statuses: Sequence[StatusRow]) -> dict:
    in_flow = [s for s in statuses if s.status in IN_FLOW_STATUSES]
    counts = {s.status: s.count for s in in_flow}
    return {
        "count": sum(s.count for s in in_flow),
        "value": round(sum(s.total for s in in_flow), MONEY_DECIMALS),
        "by_stage": [{"stage": code, "label": label, "count": n} for code, label, n in ordered_stages(counts)],
    }


def _composition(raw: TodayRaw) -> dict:
    estimated_cost = sum(r.estimated_cost for r in raw.composition if r.status in IN_FLOW_STATUSES)
    data = CompositionInput(
        gross_sales=sum(r.gross for r in raw.composition),
        net_sales=sum(r.net for r in raw.composition),
        icms_st=raw.movements.icms_st,
        promo_sales=sum(r.promo for r in raw.composition),
        cmv=raw.movements.cmv + estimated_cost,
        icms_cost=raw.movements.icms_cost,
    )
    return asdict(build_composition(data))


def _seller_rows(sellers: Sequence[SellerDiscountRow]) -> List[dict]:
    rows = []
    for s in sellers:
        discount = s.gross - s.net
        rows.append({
            "seller": s.seller, "revenue": round(s.net, MONEY_DECIMALS), "discount": round(discount, MONEY_DECIMALS),
            "discount_pct": share_of(discount, s.gross), "promo_sales": round(s.promo, MONEY_DECIMALS),
            "promo_pct": share_of(s.promo, s.net),
        })
    return sorted(rows, key=lambda r: r["discount"], reverse=True)


def build_today(raw: TodayRaw, ctx: TodayContext) -> dict:
    """Relatório do Dia: previsão, cartões operacionais, composição e desconto por vendedor."""
    invoiced = raw.sales.revenue if raw.sales else 0.0
    invoices = raw.sales.invoices if raw.sales else 0
    open_orders = _open_orders(raw.statuses)
    forecast = compute_forecast(ForecastInput(invoiced, open_orders["value"], ctx.day_goal, ctx.now, ctx.is_workday))
    return {
        "forecast": asdict(forecast),
        "invoices": {"count": invoices, "invoiced_value": round(invoiced, MONEY_DECIMALS)},
        "open_orders": open_orders,
        "avg_ticket": round(avg_ticket(invoiced, invoices), MONEY_DECIMALS),
        "customers_served": raw.customers,
        "composition": _composition(raw),
        "discount_by_seller": _seller_rows(raw.sellers),
    }


def business_hours_meta() -> dict:
    return {"start": BUSINESS_START.strftime("%H:%M"), "end": BUSINESS_END.strftime("%H:%M")}
