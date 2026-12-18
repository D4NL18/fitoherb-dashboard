"""Schemas Pydantic v2 do módulo Área do Vendedor (envelope `{ data, meta }`)."""
from __future__ import annotations

from datetime import date
from typing import Generic, List, Literal, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class SellerMeta(BaseModel):
    seller_code: str
    data_source: Literal["ERP", "SIMULATED"]
    generated_at: str


class SellerEnvelope(BaseModel, Generic[T]):
    data: T
    meta: SellerMeta


# ------------------------------------------------------------------ /seller/list

class SellerListItem(BaseModel):
    code: str
    name: str


class SellerListData(BaseModel):
    sellers: List[SellerListItem]


# ------------------------------------------------------------------ /seller/dashboard

class SellerIdentity(BaseModel):
    code: str
    name: str


class SellerPeriod(BaseModel):
    month: str
    workdays_total: int
    workdays_elapsed: int
    workdays_remaining: int


class SellerGoal(BaseModel):
    target: float
    invoiced: float
    gap: float
    attainment_pct: float
    daily_needed: float
    expected_to_date_pct: float
    source: str


class SupplierPositivationItem(BaseModel):
    supplier: str
    customers_count: int
    revenue: float
    share_pct: float


class ProductPositivationItem(BaseModel):
    sku: str
    name: str
    supplier: str
    customers_count: int
    quantity: int
    revenue: float


class SellerPositivation(BaseModel):
    customers_total: int
    customers_positivated: int
    positivation_pct: float
    by_supplier: List[SupplierPositivationItem]
    by_product: List[ProductPositivationItem]


class SellerHighlights(BaseModel):
    churn_at_risk_count: int
    churn_inactive_count: int
    cross_sell_opportunities_count: int


class SellerDashboardData(BaseModel):
    seller: SellerIdentity
    period: SellerPeriod
    goal: SellerGoal
    positivation: SellerPositivation
    highlights: SellerHighlights


# ------------------------------------------------------------------ /seller/customers

class SellerCustomerListItem(BaseModel):
    code: str
    name: str
    city: str
    uf: str
    last_purchase_date: Optional[str] = None
    days_since_last_purchase: Optional[int] = None
    revenue_90d: float


class PaginationSchema(BaseModel):
    page: int
    page_size: int
    total: int
    total_pages: int


class SellerCustomersData(BaseModel):
    customers: List[SellerCustomerListItem]
    # Preenchidos apenas na listagem paginada (`page` informado): paginação e todas as cidades da carteira (filtro).
    pagination: Optional[PaginationSchema] = None
    cities: Optional[List[str]] = None


# ------------------------------------------------------------------ /seller/customers/{code}/suggested-sale

class SuggestedSaleCustomer(BaseModel):
    code: str
    name: str
    city: str
    uf: str
    last_purchase_date: Optional[str] = None
    days_since_last_purchase: int
    avg_ticket: float
    orders_12m: int


class SuggestedSaleSummarySchema(BaseModel):
    critical_count: int
    soon_count: int
    regular_count: int
    estimated_order_total: float


class ReplenishmentItemSchema(BaseModel):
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
    urgency: Literal["CRITICO", "REPOR_EM_BREVE", "REGULAR", "OCASIONAL"]
    suggested_qty: int
    unit_price: float
    estimated_total: float
    orders_count: int
    reason: str


class CrossSellItemSchema(BaseModel):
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


class SuggestedSaleData(BaseModel):
    customer: SuggestedSaleCustomer
    summary: SuggestedSaleSummarySchema
    replenishment_items: List[ReplenishmentItemSchema]
    cross_sell_items: List[CrossSellItemSchema]


# ------------------------------------------------------------------ /seller/churn

class ChurnSummarySchema(BaseModel):
    at_risk: int
    inactive: int
    total: int


class SellerChurnCustomerSchema(BaseModel):
    code: str
    name: str
    city: str
    uf: str
    status: Literal["AT_RISK", "INACTIVE"]
    days_since_last_purchase: int
    avg_cadence_days: int
    last_purchase_date: str
    revenue_12m: float
    risk_score: int


class SellerChurnData(BaseModel):
    summary: ChurnSummarySchema
    customers: List[SellerChurnCustomerSchema]
    # Só na listagem paginada (`page` informado): paginação e todas as cidades da carteira em churn.
    pagination: Optional[PaginationSchema] = None
    cities: Optional[List[str]] = None


# ------------------------------------------------------------------ /seller/cross-sell

class CrossSellOpportunitySchema(BaseModel):
    customer_code: str
    customer_name: str
    sku: str
    product_name: str
    supplier: str
    unit_price: float
    score: float
    related_to_name: str
    reason: str


class CrossSellProductCustomerSchema(BaseModel):
    customer_code: str
    customer_name: str
    score: float
    related_to_name: str
    reason: str


class CrossSellRelatedProductSchema(BaseModel):
    sku: str
    product_name: str
    supplier: str
    unit_price: float
    score: float
    confidence: float = 0.0
    lift: float = 0.0
    reason: str


class CrossSellProductSchema(BaseModel):
    sku: str
    product_name: str
    supplier: str
    unit_price: float
    reason: str
    related_to_name: str
    related_products_count: int = 0
    related_products: List[CrossSellRelatedProductSchema] = []
    eligible_customers_count: int = 0
    customers: List[CrossSellProductCustomerSchema] = []


class SellerCrossSellData(BaseModel):
    opportunities: List[CrossSellOpportunitySchema]
    products: Optional[List[CrossSellProductSchema]] = None
    # Só na listagem paginada: paginação e todos os fornecedores das oportunidades (filtro).
    pagination: Optional[PaginationSchema] = None
    suppliers: Optional[List[str]] = None


# ------------------------------------------------------------------ /seller/customers/{code}/purchases

class PurchaseCustomerSchema(BaseModel):
    code: str
    name: str
    city: str
    uf: str
    last_purchase_date: Optional[str] = None
    days_since_last_purchase: int


class PurchaseItemSchema(BaseModel):
    sku: str
    name: str
    supplier: str
    quantity: float
    unit_price: float
    total: float


class PurchaseOrderSchema(BaseModel):
    invoice_no: str
    order_date: str
    items_count: int
    total: float
    items: List[PurchaseItemSchema]


class CustomerPurchasesData(BaseModel):
    customer: PurchaseCustomerSchema
    orders: List[PurchaseOrderSchema]


# ------------------------------------------------------------------ /seller/campaigns/progress

class CampaignProgressRequest(BaseModel):
    start_date: date
    end_date: date
    suppliers: List[str] = Field(..., min_length=1)


class CampaignSellerProgress(BaseModel):
    seller_code: str
    seller_name: str
    revenue: float
    positivation: int
    units: float


class CampaignTotals(BaseModel):
    revenue: float
    positivation: int
    units: float


class CampaignProgressData(BaseModel):
    start_date: str
    end_date: str
    suppliers: List[str]
    my_progress: Optional[CampaignSellerProgress] = None
    sellers: List[CampaignSellerProgress] = Field(default_factory=list)
    totals: Optional[CampaignTotals] = None
