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
    ProductPositivationRecord,
    SellerCustomerRecord,
    SellerInfoRecord,
    SellerMonthlySnapshot,
    SupplierPositivationRecord,
)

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
        for seller in SIMULATED_SELLERS:
            if seller.code == norm:
                return seller
        return None

    def _build_customers(self, seller_code: str, reference_date: date) -> List[dict]:
        norm = seller_code.strip().upper()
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
        return records

    def get_customer_owner(self, customer_code: str, reference_date: date) -> Optional[str]:
        norm = customer_code.strip().upper()
        for seller in SIMULATED_SELLERS:
            for item in self._build_customers(seller.code, reference_date):
                if item["code"] == norm:
                    return seller.code
        return None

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

    def get_cooccurrence_rules(self, reference_date: date) -> List[CoOccurrenceRule]:
        return list(SIMULATED_RULES)
