"""Registros imutáveis compartilhados entre o repositório ERP e o provedor simulado."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional


@dataclass(frozen=True)
class SellerInfoRecord:
    code: str
    name: str


@dataclass(frozen=True)
class SupplierPositivationRecord:
    supplier: str
    customers_count: int
    revenue: float


@dataclass(frozen=True)
class ProductPositivationRecord:
    sku: str
    name: str
    supplier: str
    customers_count: int
    quantity: float
    revenue: float


@dataclass(frozen=True)
class SellerCustomerRecord:
    code: str
    name: str
    city: str
    uf: str
    last_purchase_date: Optional[date]
    revenue_90d: float
    revenue_12m: float
    orders_12m: int
    avg_ticket: float


@dataclass(frozen=True)
class SellerMonthlySnapshot:
    seller: SellerInfoRecord
    target: float
    goal_source: str
    invoiced: float
    customers_total: int
    customers_positivated: int
    by_supplier: tuple[SupplierPositivationRecord, ...]
    by_product: tuple[ProductPositivationRecord, ...]


@dataclass(frozen=True)
class OrderItemRecord:
    sku: str
    name: str
    supplier: str
    quantity: float
    total: float


@dataclass(frozen=True)
class CustomerOrderRecord:
    """Uma compra (nota) do cliente com seus itens."""

    invoice_no: str
    order_date: date
    items: tuple


@dataclass(frozen=True)
class CampaignSellerProgressRecord:
    """Progresso de um vendedor em uma campanha por fornecedor e período."""

    seller_code: str
    seller_name: str
    revenue: float
    positivation: int
    units: float


@dataclass(frozen=True)
class CampaignTotalsRecord:
    """Totais consolidados da equipe em uma campanha (positivação global sem dupla contagem)."""

    revenue: float
    positivation: int
    units: float
