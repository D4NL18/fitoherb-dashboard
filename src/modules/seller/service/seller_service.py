"""
Serviço de aplicação da Área do Vendedor.

Orquestra o repositório ERP somente leitura (com fallback determinístico em dev quando
`ENVIRONMENT != "production"`, e fail-closed 503 em produção) junto aos motores de domínio puro
(dashboard/positivação, venda sugerida com previsão de estoque, churn e cross-sell).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timezone
import os
from typing import Callable, List, Optional, Tuple, TypeVar

from src.modules.seller.domain.churn import (
    CHURN_STATUS_AT_RISK,
    CHURN_STATUS_INACTIVE,
    evaluate_seller_churn,
)
from src.modules.seller.domain.dashboard import (
    compute_goal_summary,
    compute_period_progress,
    parse_month_param,
)
from src.modules.seller.domain.exceptions import (
    CustomerNotFoundError,
    InvalidPeriodError,
    SellerDatabaseUnavailableError,
    SellerNotFoundError,
)
from src.modules.seller.domain.suggested_sale import (
    build_cross_sell_items,
    build_suggested_sale_plan,
)
from src.modules.seller.repository.records import SellerInfoRecord
from src.modules.seller.repository.seller_repository import SellerRepository
from src.modules.seller.repository.simulated_provider import SimulatedSellerProvider

T = TypeVar("T")


@dataclass(frozen=True)
class SellerServiceResult:
    data: dict
    seller_code: str
    data_source: str  # "ERP" | "SIMULATED"
    generated_at: str


def _is_production() -> bool:
    return os.getenv("ENVIRONMENT", "").strip().lower() == "production"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sort_and_paginate(items, keys, sort, direction, page, page_size):
    """Ordena por `sort` (vazios no fim) e devolve (janela da página, metadados de paginação)."""
    if sort in keys:
        key = keys[sort]
        present = [i for i in items if key(i) is not None]
        missing = [i for i in items if key(i) is None]
        present.sort(key=key, reverse=(direction == "desc"))
        items = present + missing
    total = len(items)
    total_pages = max(1, -(-total // page_size))
    page = min(max(1, page), total_pages)
    window = items[(page - 1) * page_size : page * page_size]
    return window, {"page": page, "page_size": page_size, "total": total, "total_pages": total_pages}


def _matches_query(query: Optional[str], *fields: str) -> bool:
    if not query or not query.strip():
        return True
    needle = query.strip().lower()
    return any(needle in (f or "").lower() for f in fields)


class SellerService:
    """Orquestrador da Área do Vendedor."""

    def __init__(
        self,
        erp_repo: Optional[SellerRepository] = None,
        simulated_provider: Optional[SimulatedSellerProvider] = None,
        today_fn: Callable[[], date] = date.today,
    ) -> None:
        self._erp_repo = erp_repo or SellerRepository()
        self._simulated = simulated_provider or SimulatedSellerProvider()
        self._today_fn = today_fn

    def _run_with_fallback(self, operation: Callable[[object], T]) -> Tuple[T, str]:
        return operation(self._erp_repo), "ERP"

    def list_sellers(self) -> SellerServiceResult:
        ref = self._today_fn()
        sellers, source = self._run_with_fallback(lambda repo: repo.list_sellers(ref))
        return SellerServiceResult(
            data={"sellers": [{"code": s.code, "name": s.name} for s in sellers]},
            seller_code="",
            data_source=source,
            generated_at=_now_iso(),
        )

    def get_default_seller_code(self) -> str:
        ref = self._today_fn()
        sellers, _ = self._run_with_fallback(lambda repo: repo.list_sellers(ref))
        if not sellers:
            raise SellerNotFoundError("Nenhum vendedor ativo encontrado.")
        return sellers[0].code

    def get_dashboard(self, seller_code: str, month: Optional[str] = None) -> SellerServiceResult:
        ref = self._today_fn()
        year, month_num = parse_month_param(month, ref)
        period = compute_period_progress(year, month_num, ref)
        code = seller_code.strip().upper()

        def _load(repo: object):
            # As consultas ao ERP são independentes e lentas (uma conexão cada): rodam em paralelo para o dashboard
            # levar o tempo da mais lenta, e não a soma de todas. O repositório guarda o resultado em cache curto.
            warm = getattr(repo, "warm_sku_purchases", None)
            with ThreadPoolExecutor(max_workers=5) as pool:
                f_snapshot = pool.submit(repo.get_monthly_snapshot, code, period.month_start, period.month_end, ref)
                f_churn = pool.submit(repo.get_churn_histories, code, ref)
                f_customers = pool.submit(repo.list_customers, code, ref)
                f_catalog = pool.submit(repo.get_active_catalog)
                f_rules = pool.submit(repo.get_cooccurrence_rules, code, ref)
                f_warm = pool.submit(warm, code, ref) if warm else None
                snapshot = f_snapshot.result()
                if snapshot is None:
                    raise SellerNotFoundError(f"Vendedor '{code}' não encontrado.")
                churn_histories = f_churn.result()
                customers = f_customers.result()
                catalog = f_catalog.result()
                rules = f_rules.result()
                if f_warm:
                    f_warm.result()
            # Calcula oportunidades de cross-sell para os principais clientes da carteira (até 25)
            cross_sell_count = 0
            for cust in customers[:25]:
                purchases = repo.get_customer_sku_purchases(code, cust.code, ref)
                if purchases:
                    cross_sell_count += len(
                        build_cross_sell_items(purchases, rules, catalog, ref, limit=5)
                    )
            return snapshot, churn_histories, cross_sell_count

        (snapshot, churn_histories, cross_sell_count), source = self._run_with_fallback(_load)

        goal = compute_goal_summary(
            target=snapshot.target,
            invoiced=snapshot.invoiced,
            period=period,
            source=snapshot.goal_source,
        )

        total_supplier_rev = sum(s.revenue for s in snapshot.by_supplier) or 0.0
        by_supplier = [
            {
                "supplier": s.supplier,
                "customers_count": s.customers_count,
                "revenue": round(s.revenue, 2),
                "share_pct": round((s.revenue / total_supplier_rev) * 100.0, 1) if total_supplier_rev > 0 else 0.0,
            }
            for s in snapshot.by_supplier
        ]
        by_product = [
            {
                "sku": p.sku,
                "name": p.name,
                "supplier": p.supplier,
                "customers_count": p.customers_count,
                "quantity": int(round(p.quantity)),
                "revenue": round(p.revenue, 2),
            }
            for p in snapshot.by_product
        ]

        positivation_pct = (
            round((snapshot.customers_positivated / snapshot.customers_total) * 100.0, 1)
            if snapshot.customers_total > 0
            else 0.0
        )

        churn_items = evaluate_seller_churn(churn_histories, ref)
        at_risk_count = sum(1 for c in churn_items if c.status == CHURN_STATUS_AT_RISK)
        inactive_count = sum(1 for c in churn_items if c.status == CHURN_STATUS_INACTIVE)

        data = {
            "seller": {"code": snapshot.seller.code, "name": snapshot.seller.name},
            "period": {
                "month": period.month,
                "workdays_total": period.workdays_total,
                "workdays_elapsed": period.workdays_elapsed,
                "workdays_remaining": period.workdays_remaining,
            },
            "goal": {
                "target": goal.target,
                "invoiced": goal.invoiced,
                "gap": goal.gap,
                "attainment_pct": goal.attainment_pct,
                "daily_needed": goal.daily_needed,
                "expected_to_date_pct": goal.expected_to_date_pct,
                "source": goal.source,
            },
            "positivation": {
                "customers_total": snapshot.customers_total,
                "customers_positivated": snapshot.customers_positivated,
                "positivation_pct": positivation_pct,
                "by_supplier": by_supplier,
                "by_product": by_product,
            },
            "highlights": {
                "churn_at_risk_count": at_risk_count,
                "churn_inactive_count": inactive_count,
                "cross_sell_opportunities_count": cross_sell_count,
            },
        }
        return SellerServiceResult(data=data, seller_code=code, data_source=source, generated_at=_now_iso())

    def list_customers_page(
        self,
        seller_code: str,
        q: Optional[str] = None,
        city: Optional[str] = None,
        sort: Optional[str] = None,
        direction: str = "asc",
        page: int = 1,
        page_size: int = 25,
    ) -> SellerServiceResult:
        """Carteira paginada no servidor: filtra (busca e cidade), ordena e devolve só a página pedida."""
        ref = self._today_fn()
        code = seller_code.strip().upper()
        customers, source = self._run_with_fallback(lambda repo: repo.list_customers(code, ref))

        # Todas as cidades da carteira (não só as da página) para alimentar o filtro.
        cities = sorted({c.city.strip() for c in customers if c.city and c.city.strip()}, key=str.casefold)

        filtered = [
            c
            for c in customers
            if (not city or c.city == city) and _matches_query(q, c.code, c.name, c.city, c.uf)
        ]

        def days(c) -> Optional[int]:
            return max(0, (ref - c.last_purchase_date).days) if c.last_purchase_date else None

        keys = {
            "name": lambda c: c.name.casefold(),
            "city": lambda c: (c.city or "").casefold(),
            "last_purchase": lambda c: c.last_purchase_date,
            "days": days,
            "revenue": lambda c: c.revenue_90d,
        }
        if sort in keys:
            key = keys[sort]
            present = [c for c in filtered if key(c) is not None]
            missing = [c for c in filtered if key(c) is None]
            present.sort(key=key, reverse=(direction == "desc"))
            filtered = present + missing  # sem valor, sempre no fim

        total = len(filtered)
        total_pages = max(1, -(-total // page_size))
        page = min(max(1, page), total_pages)
        window = filtered[(page - 1) * page_size : page * page_size]

        payload = [
            {
                "code": c.code,
                "name": c.name,
                "city": c.city,
                "uf": c.uf,
                "last_purchase_date": c.last_purchase_date.isoformat() if c.last_purchase_date else None,
                "days_since_last_purchase": days(c),
                "revenue_90d": round(c.revenue_90d, 2),
            }
            for c in window
        ]
        return SellerServiceResult(
            data={
                "customers": payload,
                "pagination": {"page": page, "page_size": page_size, "total": total, "total_pages": total_pages},
                "cities": cities,
            },
            seller_code=code,
            data_source=source,
            generated_at=_now_iso(),
        )

    def list_customers(
        self,
        seller_code: str,
        q: Optional[str] = None,
        limit: int = 30,
    ) -> SellerServiceResult:
        ref = self._today_fn()
        code = seller_code.strip().upper()
        customers, source = self._run_with_fallback(lambda repo: repo.list_customers(code, ref))

        filtered = [
            c for c in customers
            if _matches_query(q, c.code, c.name, c.city, c.uf)
        ][:limit]

        payload = [
            {
                "code": c.code,
                "name": c.name,
                "city": c.city,
                "uf": c.uf,
                "last_purchase_date": c.last_purchase_date.isoformat() if c.last_purchase_date else None,
                "days_since_last_purchase": (
                    max(0, (ref - c.last_purchase_date).days) if c.last_purchase_date else None
                ),
                "revenue_90d": round(c.revenue_90d, 2),
            }
            for c in filtered
        ]
        return SellerServiceResult(
            data={"customers": payload},
            seller_code=code,
            data_source=source,
            generated_at=_now_iso(),
        )

    def get_suggested_sale(
        self,
        seller_code: str,
        customer_code: str,
        is_seller_role: bool = False,
    ) -> SellerServiceResult:
        ref = self._today_fn()
        s_code = seller_code.strip().upper()
        c_code = customer_code.strip().upper()

        def _load(repo: object):
            customers = repo.list_customers(s_code, ref)
            customer = next((c for c in customers if c.code == c_code), None)
            if customer is None:
                # Cliente de outra carteira responde igual a "inexistente": nunca confirma que existe nem de quem é.
                raise CustomerNotFoundError(f"Cliente '{c_code}' não encontrado na carteira do vendedor '{s_code}'.")

            purchases = repo.get_customer_sku_purchases(s_code, c_code, ref)
            catalog = repo.get_active_catalog()
            rules = repo.get_cooccurrence_rules(s_code, ref)
            return customer, purchases, catalog, rules

        (customer, purchases, catalog, rules), source = self._run_with_fallback(_load)

        plan = build_suggested_sale_plan(
            purchases=purchases,
            rules=rules,
            catalog=catalog,
            reference_date=ref,
        )

        days_since = max(0, (ref - customer.last_purchase_date).days) if customer.last_purchase_date else 0
        data = {
            "customer": {
                "code": customer.code,
                "name": customer.name,
                "city": customer.city,
                "uf": customer.uf,
                "last_purchase_date": customer.last_purchase_date.isoformat() if customer.last_purchase_date else None,
                "days_since_last_purchase": days_since,
                "avg_ticket": round(customer.avg_ticket, 2),
                "orders_12m": customer.orders_12m,
            },
            "summary": {
                "critical_count": plan.summary.critical_count,
                "soon_count": plan.summary.soon_count,
                "regular_count": plan.summary.regular_count,
                "estimated_order_total": plan.summary.estimated_order_total,
            },
            "replenishment_items": [
                {
                    "sku": item.sku,
                    "name": item.name,
                    "supplier": item.supplier,
                    "last_purchase_date": item.last_purchase_date,
                    "days_since_last_purchase": item.days_since_last_purchase,
                    "avg_cadence_days": item.avg_cadence_days,
                    "last_qty": item.last_qty,
                    "avg_qty": item.avg_qty,
                    "estimated_stock": item.estimated_stock,
                    "stock_coverage_pct": item.stock_coverage_pct,
                    "days_to_stockout": item.days_to_stockout,
                    "urgency": item.urgency,
                    "suggested_qty": item.suggested_qty,
                    "unit_price": item.unit_price,
                    "estimated_total": item.estimated_total,
                    "orders_count": item.orders_count,
                    "reason": item.reason,
                }
                for item in plan.replenishment_items
            ],
            "cross_sell_items": [
                {
                    "sku": item.sku,
                    "name": item.name,
                    "supplier": item.supplier,
                    "unit_price": item.unit_price,
                    "score": item.score,
                    "lift": item.lift,
                    "confidence": item.confidence,
                    "related_to_sku": item.related_to_sku,
                    "related_to_name": item.related_to_name,
                    "reason": item.reason,
                }
                for item in plan.cross_sell_items
            ],
        }
        return SellerServiceResult(data=data, seller_code=s_code, data_source=source, generated_at=_now_iso())

    def get_customer_purchases(
        self,
        seller_code: str,
        customer_code: str,
        is_seller_role: bool = False,
        max_orders: int = 10,
    ) -> SellerServiceResult:
        """Últimas compras do cliente (notas com itens), para consulta rápida do vendedor."""
        ref = self._today_fn()
        s_code = seller_code.strip().upper()
        c_code = customer_code.strip().upper()

        def _load(repo: object):
            customers = repo.list_customers(s_code, ref)
            customer = next((c for c in customers if c.code == c_code), None)
            if customer is None:
                # Cliente de outra carteira responde igual a "inexistente": nunca confirma que existe nem de quem é.
                raise CustomerNotFoundError(f"Cliente '{c_code}' não encontrado na carteira do vendedor '{s_code}'.")
            orders = repo.get_customer_recent_orders(s_code, c_code, ref, max_orders)
            return customer, orders

        (customer, orders), source = self._run_with_fallback(_load)

        days_since = max(0, (ref - customer.last_purchase_date).days) if customer.last_purchase_date else 0
        data = {
            "customer": {
                "code": customer.code,
                "name": customer.name,
                "city": customer.city,
                "uf": customer.uf,
                "last_purchase_date": customer.last_purchase_date.isoformat() if customer.last_purchase_date else None,
                "days_since_last_purchase": days_since,
            },
            "orders": [
                {
                    "invoice_no": o.invoice_no,
                    "order_date": o.order_date.isoformat(),
                    "items_count": len(o.items),
                    "total": round(sum(i.total for i in o.items), 2),
                    "items": [
                        {
                            "sku": i.sku,
                            "name": i.name,
                            "supplier": i.supplier,
                            "quantity": i.quantity,
                            "unit_price": round(i.total / i.quantity, 2) if i.quantity > 0 else 0.0,
                            "total": i.total,
                        }
                        for i in o.items
                    ],
                }
                for o in orders
            ],
        }
        return SellerServiceResult(data=data, seller_code=s_code, data_source=source, generated_at=_now_iso())

    def get_churn(
        self,
        seller_code: str,
        status: str = "ALL",
        q: Optional[str] = None,
        page: Optional[int] = None,
        page_size: int = 10,
        city: Optional[str] = None,
        sort: Optional[str] = None,
        direction: str = "asc",
    ) -> SellerServiceResult:
        ref = self._today_fn()
        code = seller_code.strip().upper()
        histories, source = self._run_with_fallback(lambda repo: repo.get_churn_histories(code, ref))

        all_items = evaluate_seller_churn(histories, ref)
        at_risk_total = sum(1 for c in all_items if c.status == CHURN_STATUS_AT_RISK)
        inactive_total = sum(1 for c in all_items if c.status == CHURN_STATUS_INACTIVE)

        status_upper = (status or "ALL").strip().upper()
        filtered = [
            c
            for c in all_items
            if (status_upper == "ALL" or c.status == status_upper)
            and _matches_query(q, c.code, c.name, c.city, c.uf)
        ]

        pagination = None
        cities = None
        if page is not None:
            cities = sorted({c.city.strip() for c in all_items if c.city and c.city.strip()}, key=str.casefold)
            if city:
                filtered = [c for c in filtered if c.city == city]
            filtered, pagination = _sort_and_paginate(
                filtered,
                {
                    "customer": lambda c: c.name.casefold(),
                    "city": lambda c: (c.city or "").casefold(),
                    "status": lambda c: c.status,
                    "days": lambda c: c.days_since_last_purchase,
                    "revenue": lambda c: c.revenue_12m,
                },
                sort,
                direction,
                page,
                page_size,
            )

        data = {
            "pagination": pagination,
            "cities": cities,
            "summary": {
                "at_risk": at_risk_total,
                "inactive": inactive_total,
                "total": at_risk_total + inactive_total,
            },
            "customers": [
                {
                    "code": c.code,
                    "name": c.name,
                    "city": c.city,
                    "uf": c.uf,
                    "status": c.status,
                    "days_since_last_purchase": c.days_since_last_purchase,
                    "avg_cadence_days": c.avg_cadence_days,
                    "last_purchase_date": c.last_purchase_date,
                    "revenue_12m": c.revenue_12m,
                    "risk_score": c.risk_score,
                }
                for c in filtered
            ],
        }
        return SellerServiceResult(data=data, seller_code=code, data_source=source, generated_at=_now_iso())

    def get_cross_sell(
        self,
        seller_code: str,
        q: Optional[str] = None,
        limit: int = 40,
        page: Optional[int] = None,
        page_size: int = 10,
        supplier: Optional[str] = None,
        group_by: Optional[str] = None,
        sort: Optional[str] = None,
        direction: str = "asc",
    ) -> SellerServiceResult:
        ref = self._today_fn()
        code = seller_code.strip().upper()

        if group_by == "product":
            def _load_products(repo: object):
                catalog = repo.get_active_catalog()
                rules = repo.get_cooccurrence_rules("ALL", ref)
                by_antecedent: dict[str, dict[str, dict]] = {}
                for rule in rules:
                    if rule.antecedent_sku == rule.consequent_sku:
                        continue
                    src = catalog.get(rule.antecedent_sku)
                    tgt = catalog.get(rule.consequent_sku)
                    if src is None or tgt is None:
                        continue
                    related_map = by_antecedent.setdefault(src.sku, {})
                    existing = related_map.get(tgt.sku)
                    candidate = {
                        "sku": tgt.sku,
                        "product_name": tgt.name,
                        "supplier": tgt.supplier,
                        "unit_price": tgt.unit_price,
                        "score": rule.score,
                        "confidence": rule.confidence,
                        "lift": rule.lift,
                        "reason": f"Comprado junto em {round(rule.confidence * 100)}% dos pedidos (afinidade {rule.lift:.1f}x).",
                    }
                    if existing is None or candidate["score"] > existing["score"]:
                        related_map[tgt.sku] = candidate

                products: List[dict] = []
                for src_sku, related_map in by_antecedent.items():
                    src = catalog[src_sku]
                    related = sorted(
                        related_map.values(),
                        key=lambda r: (-r["score"], -r["lift"], -r["confidence"], r["product_name"].casefold()),
                    )[:10]
                    if not related:
                        continue
                    products.append(
                        {
                            "sku": src.sku,
                            "product_name": src.name,
                            "supplier": src.supplier,
                            "unit_price": src.unit_price,
                            "reason": related[0]["reason"],
                            "related_to_name": related[0]["product_name"],
                            "related_products_count": len(related),
                            "related_products": related,
                            "eligible_customers_count": 0,
                            "customers": [],
                            "_max_score": related[0]["score"],
                            "_max_lift": related[0]["lift"],
                            "_max_confidence": related[0]["confidence"],
                        }
                    )
                products.sort(
                    key=lambda p: (
                        -p["_max_score"],
                        -p["_max_lift"],
                        -p["_max_confidence"],
                        p["product_name"].casefold(),
                    )
                )
                return products[:100]

            all_products, source = self._run_with_fallback(_load_products)
            suppliers = sorted({p["supplier"].strip() for p in all_products if p["supplier"].strip()}, key=str.casefold)
            filtered_products = [
                p
                for p in all_products
                if _matches_query(
                    q,
                    p["sku"],
                    p["product_name"],
                    p["supplier"],
                    *(r["product_name"] for r in p["related_products"]),
                    *(r["sku"] for r in p["related_products"]),
                )
            ]
            if supplier:
                filtered_products = [p for p in filtered_products if p["supplier"] == supplier]
            filtered_products.sort(
                key=lambda p: (
                    -p["_max_score"],
                    -p["_max_lift"],
                    -p["_max_confidence"],
                    p["product_name"].casefold(),
                )
            )

            if page is not None:
                window, pagination = _sort_and_paginate(
                    filtered_products,
                    {
                        "product": lambda p: p["product_name"].casefold(),
                        "supplier": lambda p: p["supplier"].casefold(),
                        "price": lambda p: p["unit_price"],
                        "customers_count": lambda p: p["related_products_count"],
                        "related_count": lambda p: p["related_products_count"],
                        "reason": lambda p: (-p["_max_score"], -p["_max_lift"], -p["_max_confidence"]),
                    },
                    sort,
                    direction,
                    page,
                    page_size,
                )
                for item in window:
                    item.pop("_max_score", None)
                    item.pop("_max_lift", None)
                    item.pop("_max_confidence", None)
                return SellerServiceResult(
                    data={"opportunities": [], "products": window, "pagination": pagination, "suppliers": suppliers},
                    seller_code=code,
                    data_source=source,
                    generated_at=_now_iso(),
                )

            for item in filtered_products:
                item.pop("_max_score", None)
                item.pop("_max_lift", None)
                item.pop("_max_confidence", None)
            return SellerServiceResult(
                data={"opportunities": [], "products": filtered_products[:limit], "suppliers": suppliers},
                seller_code=code,
                data_source=source,
                generated_at=_now_iso(),
            )

        def _load(repo: object):
            customers = repo.list_customers(code, ref)
            catalog = repo.get_active_catalog()
            rules = repo.get_cooccurrence_rules(code, ref)
            opportunities: List[dict] = []
            for cust in customers[:40]:
                purchases = repo.get_customer_sku_purchases(code, cust.code, ref)
                if not purchases:
                    continue
                items = build_cross_sell_items(purchases, rules, catalog, ref, limit=5)
                for item in items:
                    opportunities.append(
                        {
                            "customer_code": cust.code,
                            "customer_name": cust.name,
                            "sku": item.sku,
                            "product_name": item.name,
                            "supplier": item.supplier,
                            "unit_price": item.unit_price,
                            "score": item.score,
                            "related_to_name": item.related_to_name,
                            "reason": item.reason,
                        }
                    )
            return opportunities

        opportunities, source = self._run_with_fallback(_load)
        filtered = [
            opp
            for opp in opportunities
            if _matches_query(
                q,
                opp["customer_code"],
                opp["customer_name"],
                opp["sku"],
                opp["product_name"],
                opp["supplier"],
                opp["related_to_name"],
            )
        ]
        filtered.sort(key=lambda o: (-o["score"], o["customer_name"], o["sku"]))
        if page is not None:
            suppliers = sorted({o["supplier"].strip() for o in opportunities if o["supplier"].strip()}, key=str.casefold)
            if supplier:
                filtered = [o for o in filtered if o["supplier"] == supplier]
            window, pagination = _sort_and_paginate(
                filtered,
                {
                    "customer": lambda o: o["customer_name"].casefold(),
                    "product": lambda o: o["product_name"].casefold(),
                    "supplier": lambda o: o["supplier"].casefold(),
                    "price": lambda o: o["unit_price"],
                    "reason": lambda o: o["reason"].casefold(),
                },
                sort,
                direction,
                page,
                page_size,
            )
            return SellerServiceResult(
                data={"opportunities": window, "pagination": pagination, "suppliers": suppliers},
                seller_code=code,
                data_source=source,
                generated_at=_now_iso(),
            )
        return SellerServiceResult(
            data={"opportunities": filtered[:limit]},
            seller_code=code,
            data_source=source,
            generated_at=_now_iso(),
        )

    def get_campaign_progress(
        self,
        start_date: date,
        end_date: date,
        suppliers: List[str],
        seller_code: Optional[str] = None,
    ) -> SellerServiceResult:
        if end_date < start_date:
            raise InvalidPeriodError("A data final deve ser maior ou igual à data inicial.")
        norm_suppliers = list(dict.fromkeys(s.strip().upper() for s in suppliers if s and s.strip()))
        if not norm_suppliers:
            raise InvalidPeriodError("Informe ao menos um fornecedor válido para a campanha.")

        ref = self._today_fn()
        if seller_code is not None:
            code = seller_code.strip().upper()
            record, source = self._run_with_fallback(
                lambda repo: repo.get_seller_campaign_progress(
                    code,
                    start_date,
                    end_date,
                    norm_suppliers,
                    reference_date=ref,
                )
            )
            return SellerServiceResult(
                data={
                    "start_date": start_date.isoformat(),
                    "end_date": end_date.isoformat(),
                    "suppliers": norm_suppliers,
                    "my_progress": {
                        "seller_code": record.seller_code,
                        "seller_name": record.seller_name,
                        "revenue": record.revenue,
                        "positivation": record.positivation,
                        "units": record.units,
                    },
                    "sellers": [],
                    "totals": None,
                },
                seller_code=code,
                data_source=source,
                generated_at=_now_iso(),
            )

        (sellers_list, totals), source = self._run_with_fallback(
            lambda repo: repo.get_team_campaign_progress(
                start_date,
                end_date,
                norm_suppliers,
                reference_date=ref,
            )
        )
        return SellerServiceResult(
            data={
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
                "suppliers": norm_suppliers,
                "my_progress": None,
                "sellers": [
                    {
                        "seller_code": item.seller_code,
                        "seller_name": item.seller_name,
                        "revenue": item.revenue,
                        "positivation": item.positivation,
                        "units": item.units,
                    }
                    for item in sellers_list
                ],
                "totals": {
                    "revenue": totals.revenue,
                    "positivation": totals.positivation,
                    "units": totals.units,
                },
            },
            seller_code="ALL",
            data_source=source,
            generated_at=_now_iso(),
        )
