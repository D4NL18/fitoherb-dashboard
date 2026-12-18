"""
Provedor determinístico simulado para desenvolvimento local sem VPN do ERP Atrio.

Ativado exclusivamente quando `ENVIRONMENT != "production"` e o SQL Server está indisponível.
Em produção (`ENVIRONMENT == "production"`), o serviço falha fechado com HTTP 503.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Dict, List, Optional

from src.modules.seller.domain.churn import SellerCustomerHistory
from src.modules.seller.domain.suggested_sale import (
    CatalogProduct,
    CoOccurrenceRule,
    CustomerSkuPurchase,
)
from src.modules.seller.repository.records import (
    CampaignSellerProgressRecord,
    CampaignTotalsRecord,
    ProductPositivationRecord,
    SellerCustomerRecord,
    SellerInfoRecord,
    SellerMonthlySnapshot,
    SupplierPositivationRecord,
)

ALL_SELLERS_CODE = "ALL"
ALL_SELLERS_NAME = "Todos os vendedores"

SIMULATED_SELLERS: tuple[SellerInfoRecord, ...] = (
    SellerInfoRecord(code="V100", name="Carlos Almeida"),
    SellerInfoRecord(code="V101", name="Fernanda Costa"),
    SellerInfoRecord(code="V102", name="Rafael Nogueira"),
)

SIMULATED_CATALOG: Dict[str, CatalogProduct] = {
    "131476": CatalogProduct("131476", "100% PURE WHEY 900G", "PROBIOTICA", 119.90, 84.0),
    "131502": CatalogProduct("131502", "CREATINA MONOHIDRATADA 300G", "PROBIOTICA", 68.50, 120.0),
    "142110": CatalogProduct("142110", "COLAGENO VERISOL 250G", "MAXINUTRI", 54.90, 95.0),
    "142215": CatalogProduct("142215", "MAGNESIO DIMALATO 60 CAPS", "MAXINUTRI", 39.90, 140.0),
    "150301": CatalogProduct("150301", "OMEGA 3 ULTRA 120 CAPS", "VITAFOR", 79.90, 62.0),
    "150412": CatalogProduct("150412", "GLUTAMINA 300G", "VITAFOR", 64.90, 50.0),
    "160088": CatalogProduct("160088", "VITAMINA D3 2000UI 60 CAPS", "UNILIFE", 29.90, 210.0),
    "160119": CatalogProduct("160119", "MELATONINA GOTAS 30ML", "UNILIFE", 34.90, 75.0),
    "170201": CatalogProduct("170201", "BARRA PROTEICA CAIXA 12UN", "INTEGRALMEDICA", 89.90, 44.0),
    "170250": CatalogProduct("170250", "PRE TREINO HORUS 300G", "MAX TITANIUM", 94.90, 38.0),
}

SIMULATED_RULES: tuple[CoOccurrenceRule, ...] = (
    CoOccurrenceRule("131476", "150412", 0.86, 2.55, 0.68),
    CoOccurrenceRule("131476", "170201", 0.79, 2.20, 0.59),
    CoOccurrenceRule("131502", "170250", 0.84, 2.48, 0.65),
    CoOccurrenceRule("142110", "142215", 0.88, 2.70, 0.71),
    CoOccurrenceRule("142110", "160088", 0.76, 2.05, 0.58),
    CoOccurrenceRule("150301", "160119", 0.81, 2.35, 0.62),
    CoOccurrenceRule("160088", "142215", 0.74, 1.95, 0.54),
)

_SELLER_TARGETS: Dict[str, float] = {
    "V100": 120000.0,
    "V101": 95000.0,
    "V102": 80000.0,
}


class SimulatedSellerProvider:
    """Provedor determinístico em memória com a mesma interface de `SellerRepository`."""

    data_source = "SIMULATED"

    def list_sellers(self, reference_date: date) -> List[SellerInfoRecord]:
        return list(SIMULATED_SELLERS)

    def get_seller_info(self, seller_code: str) -> Optional[SellerInfoRecord]:
        norm = seller_code.strip().upper()
        if norm == ALL_SELLERS_CODE:
            return SellerInfoRecord(code=ALL_SELLERS_CODE, name=ALL_SELLERS_NAME)
        for seller in SIMULATED_SELLERS:
            if seller.code == norm:
                return seller
        return None

    def _build_customers(self, seller_code: str, reference_date: date) -> List[dict]:
        norm = seller_code.strip().upper()
        if norm == ALL_SELLERS_CODE:
            seen_codes: set[str] = set()
            consolidated: List[dict] = []
            for seller in SIMULATED_SELLERS:
                for item in self._build_customers(seller.code, reference_date):
                    if item["code"] not in seen_codes:
                        seen_codes.add(item["code"])
                        consolidated.append(item)
            return consolidated
        if norm == "V100":
            return [
                {
                    "code": "1042",
                    "name": "Farmácia Vida Natural",
                    "city": "Salvador",
                    "uf": "BA",
                    "offsets": [34, 64, 94, 124, 154, 184],
                    "revenue_90d": 12450.0,
                    "revenue_12m": 46200.0,
                    "skus": [
                        ("131476", [34, 64, 94, 124], [12, 10, 12, 10]),  # CRITICO (-4d)
                        ("131502", [24, 54, 84, 114], [15, 14, 12, 12]),  # REPOR_EM_BREVE (6d)
                        ("142110", [10, 40, 70], [8, 8, 6]),              # REGULAR (20d)
                        ("160088", [12], [6]),                            # OCASIONAL (18d)
                    ],
                },
                {
                    "code": "1088",
                    "name": "Empório Saúde Plena",
                    "city": "Feira de Santana",
                    "uf": "BA",
                    "offsets": [52, 80, 108, 136, 164],
                    "revenue_90d": 4900.0,
                    "revenue_12m": 24800.0,
                    "skus": [
                        ("142110", [52, 80, 108], [10, 10, 8]),
                        ("150301", [52, 82, 112], [6, 6, 5]),
                    ],
                },
                {
                    "code": "1105",
                    "name": "Mundo Verde Lauro",
                    "city": "Lauro de Freitas",
                    "uf": "BA",
                    "offsets": [12, 37, 62, 87, 112],
                    "revenue_90d": 18200.0,
                    "revenue_12m": 64100.0,
                    "skus": [
                        ("131476", [12, 37, 62], [18, 16, 15]),
                        ("150301", [23, 48, 73], [10, 10, 8]),
                    ],
                },
                {
                    "code": "1140",
                    "name": "Drogaria Boa Esperança",
                    "city": "Camaçari",
                    "uf": "BA",
                    "offsets": [118, 148, 178, 208],
                    "revenue_90d": 0.0,
                    "revenue_12m": 15300.0,
                    "skus": [
                        ("160088", [118, 148, 178], [20, 18, 18]),
                    ],
                },
                {
                    "code": "1199",
                    "name": "Nutri Center Vitória",
                    "city": "Vitória da Conquista",
                    "uf": "BA",
                    "offsets": [66, 96, 126, 156],
                    "revenue_90d": 3200.0,
                    "revenue_12m": 19400.0,
                    "skus": [
                        ("131502", [66, 96, 126], [10, 10, 8]),
                    ],
                },
            ]
        if norm == "V101":
            return [
                {
                    "code": "2010",
                    "name": "Suplementos Aracaju",
                    "city": "Aracaju",
                    "uf": "SE",
                    "offsets": [29, 59, 89, 119],
                    "revenue_90d": 14100.0,
                    "revenue_12m": 51200.0,
                    "skus": [
                        ("131476", [29, 59, 89], [14, 12, 12]),
                        ("142110", [18, 48, 78], [9, 9, 8]),
                    ],
                },
                {
                    "code": "2045",
                    "name": "Farmácia Bem Estar SE",
                    "city": "Itabaiana",
                    "uf": "SE",
                    "offsets": [135, 165, 195],
                    "revenue_90d": 0.0,
                    "revenue_12m": 11900.0,
                    "skus": [
                        ("150301", [135, 165, 195], [8, 8, 6]),
                    ],
                },
            ]
        if norm == "V102":
            return [
                {
                    "code": "3001",
                    "name": "Casa Natural Maceió",
                    "city": "Maceió",
                    "uf": "AL",
                    "offsets": [15, 45, 75, 105],
                    "revenue_90d": 11600.0,
                    "revenue_12m": 39500.0,
                    "skus": [
                        ("142110", [15, 45, 75], [12, 10, 10]),
                    ],
                },
            ]
        return []

    def get_monthly_snapshot(
        self,
        seller_code: str,
        month_start: date,
        month_end: date,
        reference_date: date,
    ) -> Optional[SellerMonthlySnapshot]:
        seller = self.get_seller_info(seller_code)
        if seller is None:
            return None

        if seller.code == ALL_SELLERS_CODE:
            snapshots = [
                snap
                for s in SIMULATED_SELLERS
                if (snap := self.get_monthly_snapshot(s.code, month_start, month_end, reference_date)) is not None
            ]
            supplier_acc: Dict[str, List[float]] = {}
            product_acc: Dict[str, dict] = {}
            for snap in snapshots:
                for sup in snap.by_supplier:
                    entry = supplier_acc.setdefault(sup.supplier, [0, 0.0])
                    entry[0] += sup.customers_count
                    entry[1] += sup.revenue
                for prod in snap.by_product:
                    p_entry = product_acc.setdefault(
                        prod.sku,
                        {
                            "sku": prod.sku,
                            "name": prod.name,
                            "supplier": prod.supplier,
                            "customers_count": 0,
                            "quantity": 0.0,
                            "revenue": 0.0,
                        },
                    )
                    p_entry["customers_count"] += prod.customers_count
                    p_entry["quantity"] += prod.quantity
                    p_entry["revenue"] += prod.revenue

            by_supplier_all = tuple(
                SupplierPositivationRecord(sup, int(vals[0]), round(vals[1], 2))
                for sup, vals in sorted(supplier_acc.items(), key=lambda kv: kv[1][1], reverse=True)
            )
            by_product_all = tuple(
                ProductPositivationRecord(
                    sku=p["sku"],
                    name=p["name"],
                    supplier=p["supplier"],
                    customers_count=int(p["customers_count"]),
                    quantity=round(p["quantity"], 2),
                    revenue=round(p["revenue"], 2),
                )
                for p in sorted(product_acc.values(), key=lambda item: item["revenue"], reverse=True)
            )
            return SellerMonthlySnapshot(
                seller=seller,
                target=round(sum(s.target for s in snapshots), 2),
                goal_source="SIMULATED",
                invoiced=round(sum(s.invoiced for s in snapshots), 2),
                customers_total=sum(s.customers_total for s in snapshots),
                customers_positivated=sum(s.customers_positivated for s in snapshots),
                by_supplier=by_supplier_all,
                by_product=by_product_all,
            )

        target = _SELLER_TARGETS.get(seller.code, 90000.0)
        factor = 0.57 if seller.code == "V100" else (0.64 if seller.code == "V101" else 0.51)
        invoiced = round(target * factor, 2)

        by_supplier = (
            SupplierPositivationRecord("PROBIOTICA", 28, round(invoiced * 0.36, 2)),
            SupplierPositivationRecord("MAXINUTRI", 22, round(invoiced * 0.28, 2)),
            SupplierPositivationRecord("VITAFOR", 18, round(invoiced * 0.21, 2)),
            SupplierPositivationRecord("UNILIFE", 14, round(invoiced * 0.15, 2)),
        )
        by_product = (
            ProductPositivationRecord("131476", "100% PURE WHEY 900G", "PROBIOTICA", 19, 74.0, 8872.60),
            ProductPositivationRecord("131502", "CREATINA MONOHIDRATADA 300G", "PROBIOTICA", 16, 88.0, 6028.00),
            ProductPositivationRecord("142110", "COLAGENO VERISOL 250G", "MAXINUTRI", 15, 92.0, 5050.80),
            ProductPositivationRecord("150301", "OMEGA 3 ULTRA 120 CAPS", "VITAFOR", 12, 54.0, 4314.60),
            ProductPositivationRecord("160088", "VITAMINA D3 2000UI 60 CAPS", "UNILIFE", 11, 110.0, 3289.00),
        )

        return SellerMonthlySnapshot(
            seller=seller,
            target=target,
            goal_source="SIMULATED",
            invoiced=invoiced,
            customers_total=85 if seller.code == "V100" else 52,
            customers_positivated=42 if seller.code == "V100" else 28,
            by_supplier=by_supplier,
            by_product=by_product,
        )

    def list_customers(self, seller_code: str, reference_date: date) -> List[SellerCustomerRecord]:
        raw_customers = self._build_customers(seller_code, reference_date)
        records: List[SellerCustomerRecord] = []
        for item in raw_customers:
            offsets = item["offsets"]
            last_date = reference_date - timedelta(days=min(offsets))
            orders_12m = len(offsets)
            rev_12m = float(item["revenue_12m"])
            records.append(
                SellerCustomerRecord(
                    code=item["code"],
                    name=item["name"],
                    city=item["city"],
                    uf=item["uf"],
                    last_purchase_date=last_date,
                    revenue_90d=float(item["revenue_90d"]),
                    revenue_12m=rev_12m,
                    orders_12m=orders_12m,
                    avg_ticket=round(rev_12m / orders_12m, 2) if orders_12m > 0 else 0.0,
                )
            )
        if seller_code.strip().upper() == ALL_SELLERS_CODE:
            records.sort(key=lambda r: (r.revenue_90d, r.revenue_12m), reverse=True)
        return records

    def get_customer_recent_orders(
        self,
        seller_code: str,
        customer_code: str,
        reference_date: date,
        max_orders: int = 10,
    ) -> list:
        return []

    def get_customer_sku_purchases(
        self,
        seller_code: str,
        customer_code: str,
        reference_date: date,
    ) -> List[CustomerSkuPurchase]:
        norm_cust = customer_code.strip().upper()
        for item in self._build_customers(seller_code, reference_date):
            if item["code"] != norm_cust:
                continue
            purchases: List[CustomerSkuPurchase] = []
            for sku, offsets, qtys in item["skus"]:
                product = SIMULATED_CATALOG[sku]
                for offset, qty in zip(offsets, qtys, strict=True):
                    purchases.append(
                        CustomerSkuPurchase(
                            sku=sku,
                            name=product.name,
                            supplier=product.supplier,
                            purchase_date=reference_date - timedelta(days=offset),
                            quantity=float(qty),
                            unit_price=product.unit_price,
                        )
                    )
            return purchases
        return []

    def get_churn_histories(self, seller_code: str, reference_date: date) -> List[SellerCustomerHistory]:
        raw_customers = self._build_customers(seller_code, reference_date)
        return [
            SellerCustomerHistory(
                code=item["code"],
                name=item["name"],
                city=item["city"],
                uf=item["uf"],
                order_dates=tuple(reference_date - timedelta(days=d) for d in item["offsets"]),
                revenue_12m=float(item["revenue_12m"]),
            )
            for item in raw_customers
        ]

    def get_active_catalog(self) -> Dict[str, CatalogProduct]:
        return dict(SIMULATED_CATALOG)

    def get_cooccurrence_rules(self, seller_code: str, reference_date: date) -> List[CoOccurrenceRule]:
        return list(SIMULATED_RULES)

    def _compute_seller_campaign(
        self,
        seller: SellerInfoRecord,
        start_date: date,
        end_date: date,
        norm_suppliers: set[str],
        reference_date: date,
    ) -> tuple[CampaignSellerProgressRecord, set[str]]:
        revenue = 0.0
        units = 0.0
        positivated: set[str] = set()
        for item in self._build_customers(seller.code, reference_date):
            for sku, offsets, qtys in item["skus"]:
                product = SIMULATED_CATALOG[sku]
                if product.supplier.strip().upper() not in norm_suppliers:
                    continue
                for offset, qty in zip(offsets, qtys, strict=True):
                    purchase_date = reference_date - timedelta(days=offset)
                    if start_date <= purchase_date <= end_date:
                        line_total = float(qty) * product.unit_price
                        revenue += line_total
                        units += float(qty)
                        if line_total > 0:
                            positivated.add(item["code"])
        return (
            CampaignSellerProgressRecord(
                seller_code=seller.code,
                seller_name=seller.name,
                revenue=round(revenue, 2),
                positivation=len(positivated),
                units=round(units, 2),
            ),
            positivated,
        )

    def get_seller_campaign_progress(
        self,
        seller_code: str,
        start_date: date,
        end_date: date,
        suppliers: List[str],
        reference_date: Optional[date] = None,
    ) -> CampaignSellerProgressRecord:
        norm_code = seller_code.strip().upper()
        seller = self.get_seller_info(norm_code) or SellerInfoRecord(code=norm_code, name=norm_code)
        ref = reference_date or date.today()
        norm_suppliers = {s.strip().upper() for s in suppliers if s and s.strip()}
        record, _ = self._compute_seller_campaign(seller, start_date, end_date, norm_suppliers, ref)
        return record

    def get_team_campaign_progress(
        self,
        start_date: date,
        end_date: date,
        suppliers: List[str],
        reference_date: Optional[date] = None,
    ) -> tuple[List[CampaignSellerProgressRecord], CampaignTotalsRecord]:
        ref = reference_date or date.today()
        norm_suppliers = {s.strip().upper() for s in suppliers if s and s.strip()}
        sellers_progress: List[CampaignSellerProgressRecord] = []
        global_positivated: set[str] = set()
        for seller in SIMULATED_SELLERS:
            record, positivated = self._compute_seller_campaign(seller, start_date, end_date, norm_suppliers, ref)
            sellers_progress.append(record)
            global_positivated.update(positivated)
        sellers_progress.sort(key=lambda s: (-s.revenue, s.seller_name))
        totals = CampaignTotalsRecord(
            revenue=round(sum(s.revenue for s in sellers_progress), 2),
            positivation=len(global_positivated),
            units=round(sum(s.units for s in sellers_progress), 2),
        )
        return sellers_progress, totals
