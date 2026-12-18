"""
Regras puras de Churn da carteira do vendedor.

Classificação determinística baseada na razão entre dias sem comprar e a cadência
média do cliente (`cadence_ratio = days_since / avg_cadence`), adaptada ao contrato
da Área do Vendedor (`AT_RISK` | `INACTIVE`, `risk_score` 0–100):
- `INACTIVE` (em churn): >= 2.0x a cadência média sem comprar E >= 60 dias sem comprar.
- `AT_RISK` (em risco): >= 1.5x a cadência média sem comprar (incluindo >= 2.0x com < 60 dias).
- Saudável (fora da lista): < 1.5x a cadência média sem comprar.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import List, Optional, Sequence

from src.modules.analytics.domain.churn import calculate_typical_gap
from src.modules.seller.domain.suggested_sale import DEFAULT_FALLBACK_CADENCE_DAYS, MIN_CADENCE_DAYS

CHURN_STATUS_AT_RISK = "AT_RISK"
CHURN_STATUS_INACTIVE = "INACTIVE"
INACTIVE_MIN_DAYS = 60
INACTIVE_RATIO_THRESHOLD = 2.0
AT_RISK_RATIO_THRESHOLD = 1.5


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
    Classifica clientes em risco (`AT_RISK`) ou em churn (`INACTIVE`) na carteira do vendedor.

    Regras (com `cadence_ratio = days_since / avg_cadence` e `avg_cadence > 0`):
    - `INACTIVE`: `days_since >= 60` e `cadence_ratio >= 2.0`
    - `AT_RISK`: `cadence_ratio >= 1.5` (inclusive quando `>= 2.0` com `< 60` dias)
    - Saudável (`None`, fora da lista): `cadence_ratio < 1.5`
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
        elif len(unique_dates) == 2:
            gap = (unique_dates[1] - unique_dates[0]).days
            avg_cadence = max(MIN_CADENCE_DAYS, gap)
        else:
            avg_cadence = DEFAULT_FALLBACK_CADENCE_DAYS

        cadence_ratio = days_since / avg_cadence if avg_cadence > 0 else 0.0

        status: Optional[str] = None
        if days_since >= INACTIVE_MIN_DAYS and cadence_ratio >= INACTIVE_RATIO_THRESHOLD:
            status = CHURN_STATUS_INACTIVE
        elif cadence_ratio >= AT_RISK_RATIO_THRESHOLD:
            status = CHURN_STATUS_AT_RISK

        if status is None:
            continue

        # Score de risco normalizado em 0..100 (INACTIVE: 80..100, AT_RISK: 45..79)
        if status == CHURN_STATUS_INACTIVE:
            raw_score = 80.0 + min(20.0, (cadence_ratio - INACTIVE_RATIO_THRESHOLD) * 10.0)
            risk_score = min(100, max(80, int(round(raw_score))))
        else:
            raw_score = 45.0 + min(34.0, (cadence_ratio - AT_RISK_RATIO_THRESHOLD) * 35.0)
            risk_score = min(79, max(45, int(round(raw_score))))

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
