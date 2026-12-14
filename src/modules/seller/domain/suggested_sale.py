"""
Motor de Venda Sugerida com Previsão de Estoque do Cliente — domínio puro.

Funções puras e determinísticas, sem I/O ou dependências de banco/framework.
Calcula cadência por SKU, consumo diário, estoque estimado, cobertura percentual,
dias até ruptura (negativos em atraso/ruptura), classificação de urgência e
oportunidades de cross-sell por co-ocorrência/afinidade.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
import statistics
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

MIN_CADENCE_DAYS = 7
DEFAULT_FALLBACK_CADENCE_DAYS = 30
CROSS_SELL_LOOKBACK_DAYS = 180

CRITICAL_COVERAGE_PCT = 15.0
CRITICAL_DAYS_TO_STOCKOUT = 3
SOON_COVERAGE_PCT = 40.0
SOON_DAYS_TO_STOCKOUT = 10
REGULAR_MIN_ORDERS = 2

# Reposição sugerida = o que o cliente comprou NA JANELA RECENTE e já está no prazo de comprar de novo. O ritmo (cadência) vem
# do histórico completo; só entram SKUs com compra nos últimos RECENT_WINDOW_DAYS dias. Quem não compra um item há mais que
# isso já parou de comprá-lo, e não está com o estoque acabando.
RECENT_WINDOW_DAYS = 60

URGENCY_CRITICAL = "CRITICO"
URGENCY_SOON = "REPOR_EM_BREVE"
URGENCY_REGULAR = "REGULAR"
URGENCY_OCCASIONAL = "OCASIONAL"

URGENCY_PRIORITY: Mapping[str, int] = {
    URGENCY_CRITICAL: 0,
    URGENCY_SOON: 1,
    URGENCY_REGULAR: 2,
    URGENCY_OCCASIONAL: 3,
}

# Pesos crescentes para as 3 compras mais recentes (mais recente = 3.0)
RECENT_WEIGHTS = (3.0, 2.5, 2.0)
OLDER_WEIGHT = 1.0


@dataclass(frozen=True)
class CustomerSkuPurchase:
    """Registro de compra de um SKU por um cliente em uma data."""

    sku: str
    name: str
    supplier: str
    purchase_date: date
    quantity: float
    unit_price: float


@dataclass(frozen=True)
class CatalogProduct:
    """Produto ativo no catálogo com preço e estoque atual."""

    sku: str
    name: str
    supplier: str
    unit_price: float
    stock: float


@dataclass(frozen=True)
class CoOccurrenceRule:
    """Regra de co-ocorrência/afinidade entre dois SKUs (antecedente -> consequente)."""

    antecedent_sku: str
    consequent_sku: str
    score: float
    lift: float
    confidence: float


@dataclass(frozen=True)
class ReplenishmentItem:
    """Item calculado de reposição/estoque estimado no cliente."""

    sku: str
    name: str
    supplier: str
    last_purchase_date: str
    days_since_last_purchase: int
    avg_cadence_days: int
    last_qty: float
    avg_qty: float
    estimated_stock: float
    stock_coverage_pct: float
    days_to_stockout: int
    urgency: str
    suggested_qty: int
    unit_price: float
    estimated_total: float
    orders_count: int
    reason: str


@dataclass(frozen=True)
class CrossSellItem:
    """Oportunidade de cross-sell para um cliente."""

    sku: str
    name: str
    supplier: str
    unit_price: float
    score: float
    lift: float
    confidence: float
    related_to_sku: str
    related_to_name: str
    reason: str


@dataclass(frozen=True)
class SuggestedSaleSummary:
    """Resumo agregado da venda sugerida para um cliente."""

    critical_count: int
    soon_count: int
    regular_count: int
    estimated_order_total: float


@dataclass(frozen=True)
class SuggestedSalePlan:
    """Resultado completo do motor de venda sugerida."""

    summary: SuggestedSaleSummary
    replenishment_items: Tuple[ReplenishmentItem, ...]
    cross_sell_items: Tuple[CrossSellItem, ...]


def clamp(value: float, lower: float, upper: float) -> float:
    """Limita `value` ao intervalo fechado [lower, upper]."""
    return max(lower, min(upper, value))


def compute_customer_general_cadence(order_dates: Sequence[date]) -> Optional[int]:
    """Mediana dos intervalos em dias entre compras distintas do cliente (mínimo 7 dias)."""
    unique_dates = sorted(set(order_dates))
    if len(unique_dates) < 2:
        return None
    intervals = [
        (unique_dates[i] - unique_dates[i - 1]).days
        for i in range(1, len(unique_dates))
        if (unique_dates[i] - unique_dates[i - 1]).days > 0
    ]
    if not intervals:
        return None
    return max(MIN_CADENCE_DAYS, int(round(statistics.median(intervals))))


def compute_sku_cadence_days(
    sku_purchase_dates: Sequence[date],
    customer_general_cadence: Optional[int] = None,
) -> int:
    """
    Cadência típica do SKU em dias:
    - Com 2+ datas distintas: mediana dos intervalos entre compras (mínimo 7 dias).
    - Com 1 única compra: usa a cadência geral do cliente (se houver) ou 30 dias.
    """
    unique_dates = sorted(set(sku_purchase_dates))
    if len(unique_dates) >= 2:
        intervals = [
            (unique_dates[i] - unique_dates[i - 1]).days
            for i in range(1, len(unique_dates))
            if (unique_dates[i] - unique_dates[i - 1]).days > 0
        ]
        if intervals:
            return max(MIN_CADENCE_DAYS, int(round(statistics.median(intervals))))
    if customer_general_cadence is not None:
        return max(MIN_CADENCE_DAYS, int(customer_general_cadence))
    return DEFAULT_FALLBACK_CADENCE_DAYS


def compute_weighted_avg_qty(quantities_chronological: Sequence[float]) -> float:
    """
    Média ponderada das quantidades compradas (ordem cronológica crescente),
    atribuindo peso maior às 3 compras mais recentes.
    """
    valid = [float(q) for q in quantities_chronological if q > 0]
    if not valid:
        return 0.0
    n = len(valid)
    weighted_sum = 0.0
    total_weight = 0.0
    for idx, qty in enumerate(valid):
        dist_from_latest = n - 1 - idx
        weight = RECENT_WEIGHTS[dist_from_latest] if dist_from_latest < len(RECENT_WEIGHTS) else OLDER_WEIGHT
        weighted_sum += qty * weight
        total_weight += weight
    return round(weighted_sum / total_weight, 1)


def classify_urgency(
    stock_coverage_pct: float,
    days_to_stockout: int,
    orders_count: int,
) -> str:
    """Classifica urgência de reposição do SKU no cliente."""
    if stock_coverage_pct <= CRITICAL_COVERAGE_PCT or days_to_stockout <= CRITICAL_DAYS_TO_STOCKOUT:
        return URGENCY_CRITICAL
    if stock_coverage_pct <= SOON_COVERAGE_PCT or days_to_stockout <= SOON_DAYS_TO_STOCKOUT:
        return URGENCY_SOON
    if orders_count >= REGULAR_MIN_ORDERS:
        return URGENCY_REGULAR
    return URGENCY_OCCASIONAL


def build_replenishment_reason(
    urgency: str,
    avg_cadence_days: int,
    days_since_last_purchase: int,
    days_to_stockout: int,
    orders_count: int,
    stock_coverage_pct: float,
) -> str:
    """Mensagem operacional explicando o porquê da recomendação de reposição."""
    if days_to_stockout < 0:
        return (
            f"Costuma repor a cada {avg_cadence_days} dias; última compra há "
            f"{days_since_last_purchase} dias (provável ruptura)."
        )
    if urgency == URGENCY_CRITICAL:
        return (
            f"Costuma repor a cada {avg_cadence_days} dias; estoque estimado crítico "
            f"({days_to_stockout} dia(s) para ruptura)."
        )
    if urgency == URGENCY_SOON:
        return (
            f"Costuma repor a cada {avg_cadence_days} dias; reposição prevista "
            f"em {days_to_stockout} dia(s)."
        )
    if urgency == URGENCY_REGULAR:
        return (
            f"Item recorrente ({orders_count} compras); estoque estimado em "
            f"{stock_coverage_pct:.0f}%."
        )
    return f"Compra ocasional; última compra há {days_since_last_purchase} dias."


def build_replenishment_items(
    purchases: Sequence[CustomerSkuPurchase],
    reference_date: date,
    catalog: Optional[Mapping[str, CatalogProduct]] = None,
) -> List[ReplenishmentItem]:
    """
    Calcula previsão de estoque e lista priorizada de reposição para os SKUs do histórico do cliente.

    Só entram produtos ATIVOS do catálogo (quando o catálogo é informado), comprados nos últimos RECENT_WINDOW_DAYS dias e
    cujo prazo estimado de recompra (cadência do cliente naquele item) já venceu ou está próximo (CRITICO / REPOR_EM_BREVE).
    """
    if not purchases:
        return []

    catalog = catalog or {}
    all_order_dates = [p.purchase_date for p in purchases if p.quantity > 0]
    customer_general_cadence = compute_customer_general_cadence(all_order_dates)

    # Agrupa por SKU e consolida compras na mesma data
    by_sku_date: Dict[str, Dict[date, List[CustomerSkuPurchase]]] = defaultdict(lambda: defaultdict(list))
    for p in purchases:
        if p.quantity <= 0:
            continue
        by_sku_date[p.sku][p.purchase_date].append(p)

    items: List[ReplenishmentItem] = []
    for sku, date_map in by_sku_date.items():
        sorted_dates = sorted(date_map.keys())
        daily_qtys: List[float] = []
        latest_entry: Optional[CustomerSkuPurchase] = None

        for d in sorted_dates:
            day_records = date_map[d]
            daily_qtys.append(sum(r.quantity for r in day_records))
            latest_entry = day_records[-1]

        assert latest_entry is not None
        orders_count = len(sorted_dates)
        last_purchase_date = sorted_dates[-1]
        days_since = max(0, (reference_date - last_purchase_date).days)
        last_qty = round(daily_qtys[-1], 2)

        # Apenas produtos ativos do catálogo (com preço, estoque e não inativos no ERP).
        if catalog and sku not in catalog:
            continue

        # Só o que ele comprou na janela recente; o que parou de comprar há mais tempo não é falta de estoque.
        if days_since > RECENT_WINDOW_DAYS:
            continue

        avg_cadence = compute_sku_cadence_days(sorted_dates, customer_general_cadence)
        avg_qty = compute_weighted_avg_qty(daily_qtys)

        daily_consumption = last_qty / avg_cadence if avg_cadence > 0 else 0.0
        raw_stock = last_qty - daily_consumption * days_since
        estimated_stock = round(max(0.0, raw_stock), 1)

        if last_qty > 0:
            stock_coverage_pct = round(clamp((estimated_stock / last_qty) * 100.0, 0.0, 100.0), 1)
        else:
            stock_coverage_pct = 0.0

        if daily_consumption > 0:
            if days_since > avg_cadence:
                days_to_stockout = int(round(raw_stock / daily_consumption))
            else:
                days_to_stockout = int(round(estimated_stock / daily_consumption))
        else:
            days_to_stockout = 0

        urgency = classify_urgency(stock_coverage_pct, days_to_stockout, orders_count)
        # Só sugere quando o prazo estimado de recompra venceu ou está perto; item ainda "em estoque" fica de fora.
        if urgency not in (URGENCY_CRITICAL, URGENCY_SOON):
            continue
        suggested_qty = (
            max(1, int(round(avg_qty)))
            if urgency in (URGENCY_CRITICAL, URGENCY_SOON, URGENCY_REGULAR)
            else 0
        )

        cat_product = catalog.get(sku)
        name = (cat_product.name if cat_product else latest_entry.name) or sku
        supplier = (cat_product.supplier if cat_product else latest_entry.supplier) or "NAO INFORMADO"
        unit_price = round(
            cat_product.unit_price if (cat_product and cat_product.unit_price > 0) else latest_entry.unit_price,
            2,
        )
        estimated_total = round(suggested_qty * unit_price, 2)

        reason = build_replenishment_reason(
            urgency=urgency,
            avg_cadence_days=avg_cadence,
            days_since_last_purchase=days_since,
            days_to_stockout=days_to_stockout,
            orders_count=orders_count,
            stock_coverage_pct=stock_coverage_pct,
        )

        items.append(
            ReplenishmentItem(
                sku=sku,
                name=name,
                supplier=supplier,
                last_purchase_date=last_purchase_date.isoformat(),
                days_since_last_purchase=days_since,
                avg_cadence_days=avg_cadence,
                last_qty=last_qty,
                avg_qty=avg_qty,
                estimated_stock=estimated_stock,
                stock_coverage_pct=stock_coverage_pct,
                days_to_stockout=days_to_stockout,
                urgency=urgency,
                suggested_qty=suggested_qty,
                unit_price=unit_price,
                estimated_total=estimated_total,
                orders_count=orders_count,
                reason=reason,
            )
        )

    items.sort(
        key=lambda item: (
            URGENCY_PRIORITY[item.urgency],
            item.days_to_stockout,
            -item.orders_count,
            item.sku,
        )
    )
    return items


def build_cross_sell_items(
    purchases: Sequence[CustomerSkuPurchase],
    rules: Iterable[CoOccurrenceRule],
    catalog: Mapping[str, CatalogProduct],
    reference_date: date,
    limit: int = 10,
) -> List[CrossSellItem]:
    """
    Sugere itens que o cliente NÃO comprou nos últimos 180 dias, ranqueados por afinidade/co-ocorrência
    com os SKUs que o cliente compra e com estoque > 0 no catálogo.
    """
    if not purchases:
        return []

    last_date_by_sku: Dict[str, date] = {}
    name_by_sku: Dict[str, str] = {}
    for p in purchases:
        if p.quantity <= 0:
            continue
        prev = last_date_by_sku.get(p.sku)
        if prev is None or p.purchase_date > prev:
            last_date_by_sku[p.sku] = p.purchase_date
            name_by_sku[p.sku] = p.name

    bought_skus = set(last_date_by_sku.keys())
    recent_180d_skus = {
        sku
        for sku, last_d in last_date_by_sku.items()
        if (reference_date - last_d).days <= CROSS_SELL_LOOKBACK_DAYS
    }

    best_by_candidate: Dict[str, Tuple[CoOccurrenceRule, CatalogProduct, str]] = {}
    for rule in rules:
        if rule.antecedent_sku not in bought_skus:
            continue
        candidate_sku = rule.consequent_sku
        if candidate_sku in recent_180d_skus:
            continue
        product = catalog.get(candidate_sku)
        if product is None or product.stock <= 0 or product.unit_price <= 0:
            continue

        ant_product = catalog.get(rule.antecedent_sku)
        related_name = (ant_product.name if ant_product else name_by_sku.get(rule.antecedent_sku)) or rule.antecedent_sku

        existing = best_by_candidate.get(candidate_sku)
        if existing is None or (rule.score, rule.lift, rule.confidence) > (
            existing[0].score,
            existing[0].lift,
            existing[0].confidence,
        ):
            best_by_candidate[candidate_sku] = (rule, product, related_name)

    items = [
        CrossSellItem(
            sku=product.sku,
            name=product.name,
            supplier=product.supplier,
            unit_price=round(product.unit_price, 2),
            score=round(rule.score, 2),
            lift=round(rule.lift, 2),
            confidence=round(rule.confidence, 2),
            related_to_sku=rule.antecedent_sku,
            related_to_name=related_name,
            reason=f"Clientes que compram {related_name} também costumam levar este item.",
        )
        for rule, product, related_name in best_by_candidate.values()
    ]
    items.sort(key=lambda item: (-item.score, -item.lift, -item.confidence, item.sku))
    return items[:limit]


def build_suggested_sale_plan(
    purchases: Sequence[CustomerSkuPurchase],
    rules: Iterable[CoOccurrenceRule],
    catalog: Mapping[str, CatalogProduct],
    reference_date: date,
    cross_sell_limit: int = 10,
) -> SuggestedSalePlan:
    """Orquestra a geração completa do plano de venda sugerida (reposição + cross-sell + resumo)."""
    replenishment = build_replenishment_items(purchases, reference_date=reference_date, catalog=catalog)
    cross_sell = build_cross_sell_items(
        purchases=purchases,
        rules=rules,
        catalog=catalog,
        reference_date=reference_date,
        limit=cross_sell_limit,
    )

    critical_count = sum(1 for item in replenishment if item.urgency == URGENCY_CRITICAL)
    soon_count = sum(1 for item in replenishment if item.urgency == URGENCY_SOON)
    regular_count = sum(1 for item in replenishment if item.urgency == URGENCY_REGULAR)
    estimated_order_total = round(
        sum(
            item.estimated_total
            for item in replenishment
            if item.urgency in (URGENCY_CRITICAL, URGENCY_SOON)
        ),
        2,
    )

    summary = SuggestedSaleSummary(
        critical_count=critical_count,
        soon_count=soon_count,
        regular_count=regular_count,
        estimated_order_total=estimated_order_total,
    )
    return SuggestedSalePlan(
        summary=summary,
        replenishment_items=tuple(replenishment),
        cross_sell_items=tuple(cross_sell),
    )
