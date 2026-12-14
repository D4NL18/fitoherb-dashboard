"""
Regras puras de Churn da carteira do vendedor.

Alinhado aos critérios de `src/modules/analytics/domain/churn.py` (gap típico por mediana,
fator temporal e classificação operacional), adaptado ao contrato da Área do Vendedor
(`AT_RISK` | `INACTIVE`, `risk_score` 0–100).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Sequence

from src.modules.analytics.domain.churn import (
    CHURN_BASE_DAYS,
    DIAS_INATIVO_ANTIGO,
    GAP_MULTIPLIER,
    calculate_typical_gap,
)
from src.modules.seller.domain.suggested_sale import DEFAULT_FALLBACK_CADENCE_DAYS, MIN_CADENCE_DAYS

CHURN_STATUS_AT_RISK = "AT_RISK"
CHURN_STATUS_INACTIVE = "INACTIVE"
INACTIVE_MIN_DAYS = 90
INACTIVE_RATIO_THRESHOLD = 2.0


@dataclass(frozen=True)
class SellerCustomerHistory:
    """Dados consolidados de um cliente da carteira do vendedor para avaliação de churn."""

    code: str
    name: str
    city: str
    uf: str
    order_dates: tuple[date, ...]
    revenue_12m: float


@dataclass(frozen=True)
class SellerChurnItem:
    """Cliente classificado como AT_RISK ou INACTIVE na carteira do vendedor."""

    code: str
    name: str
    city: str
    uf: str
    status: str  # "AT_RISK" | "INACTIVE"
    days_since_last_purchase: int
    avg_cadence_days: int
    last_purchase_date: str
    revenue_12m: float
    risk_score: int


def evaluate_seller_churn(
    customers: Sequence[SellerCustomerHistory],
    reference_date: date,
) -> List[SellerChurnItem]:
    """
    Classifica clientes em risco (`AT_RISK`) ou inativos (`INACTIVE`) na carteira do vendedor.
    Clientes saudáveis (dentro da cadência esperada) não entram na lista de alertas.
    """
    results: List[SellerChurnItem] = []

    for customer in customers:
        unique_dates = sorted(set(customer.order_dates))
        if not unique_dates:
            continue

        last_date = unique_dates[-1]
        days_since = max(0, (reference_date - last_date).days)

        typical_gap = calculate_typical_gap(unique_dates)
        if typical_gap is not None:
            avg_cadence = max(MIN_CADENCE_DAYS, int(round(typical_gap)))
            reference_days = max(CHURN_BASE_DAYS, int(round(GAP_MULTIPLIER * typical_gap)))
        elif len(unique_dates) == 2:
            gap = (unique_dates[1] - unique_dates[0]).days
            avg_cadence = max(MIN_CADENCE_DAYS, gap)
            reference_days = max(CHURN_BASE_DAYS, int(round(GAP_MULTIPLIER * avg_cadence)))
        else:
            avg_cadence = DEFAULT_FALLBACK_CADENCE_DAYS
            reference_days = CHURN_BASE_DAYS

        cadence_ratio = days_since / avg_cadence if avg_cadence > 0 else 0.0
        time_factor = days_since / reference_days if reference_days > 0 else 0.0

        status: Optional[str] = None
        if days_since > DIAS_INATIVO_ANTIGO or (days_since >= INACTIVE_MIN_DAYS and cadence_ratio >= INACTIVE_RATIO_THRESHOLD):
            status = CHURN_STATUS_INACTIVE
        elif time_factor >= 0.75 or (days_since >= 35 and cadence_ratio >= 1.35):
            status = CHURN_STATUS_AT_RISK

        if status is None:
            continue

        # Score de risco normalizado em 0..100
        raw_score = min(100.0, (time_factor * 55.0) + (min(cadence_ratio, 3.0) * 15.0))
        if status == CHURN_STATUS_INACTIVE:
            raw_score = max(raw_score, 80.0)
        else:
            raw_score = max(raw_score, 45.0)
        risk_score = min(100, int(round(raw_score)))

        results.append(
            SellerChurnItem(
                code=customer.code,
                name=customer.name,
                city=customer.city,
                uf=customer.uf,
                status=status,
                days_since_last_purchase=days_since,
                avg_cadence_days=avg_cadence,
                last_purchase_date=last_date.isoformat(),
                revenue_12m=round(max(0.0, customer.revenue_12m), 2),
                risk_score=risk_score,
            )
        )

    results.sort(key=lambda c: (-c.risk_score, -c.revenue_12m, -c.days_since_last_purchase, c.code))
    return results
