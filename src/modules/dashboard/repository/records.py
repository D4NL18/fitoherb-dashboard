"""Registros (DTOs imutáveis) devolvidos pelo repositório do Dashboard de Vendas: já agregados, sem linhas brutas."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, Optional, Tuple


@dataclass(frozen=True)
class DailySales:
    day: date
    revenue: float
    invoices: int
    sku_lines: int  # Σ por nota de SKUs distintos (mix = sku_lines / invoices)


@dataclass(frozen=True)
class DailyCost:
    day: date
    cmv: float
    supplier_bonuses: float = 0.0


@dataclass(frozen=True)
class RankRow:
    key: str
    name: str
    revenue: float
    orders: int


@dataclass(frozen=True)
class CityRow:
    city: str
    uf: str
    revenue: float
    orders: int


@dataclass(frozen=True)
class AbcRow:
    code: str
    name: str
    revenue: float
    supplier: Optional[str] = None


@dataclass(frozen=True)
class StatusRow:
    status: str
    count: int
    total: float


@dataclass(frozen=True)
class HourRow:
    hour: int
    count: int
    total: float


@dataclass(frozen=True)
class CompositionRow:
    status: str
    gross: float
    net: float
    estimated_cost: float
    promo: float


@dataclass(frozen=True)
class MovementTotals:
    cmv: float
    icms_st: float
    icms_cost: float
    promo: float
    value: float


@dataclass(frozen=True)
class SellerDiscountRow:
    seller_id: int
    seller: str
    net: float
    gross: float
    promo: float


@dataclass(frozen=True)
class MonthlyRevenue:
    month: date
    revenue: float


@dataclass(frozen=True)
class ErpGoal:
    month: date
    value: float


@dataclass(frozen=True)
class SellerGoalRow:
    """Meta mensal de um vendedor (`MetaMes`), com o código do ERP normalizado (maiúsculas, sem espaços)."""

    seller_code: str
    month: date
    value: float


@dataclass(frozen=True)
class BucketCount:
    bucket: date
    value: int


# Linha do "grão" da carga do snapshot: (dia como ordinal `date.toordinal()`, nota, cliente, vendedor, produto,
# faturamento líquido em CENTAVOS, tem linha > 0). Tudo inteiro: o SQL já entrega ordinal e centavos, sem Decimal/datetime
# (menos custo no driver) e as somas ficam exatas (o `HAVING SUM > 0` do SQL não pode virar erro de ponto flutuante).
GrainRow = Tuple[int, int, int, int, int, int, int]


@dataclass(frozen=True)
class CustomerInfo:
    name: str
    city: str
    uf: str


@dataclass(frozen=True)
class ProductInfo:
    name: str
    supplier: str


@dataclass
class SalesDictionaries:
    """Dicionários código -> nome (clientes e produtos da própria view; vendedores de `dbo.Vendedores`, nome curto)."""

    customers: Dict[int, CustomerInfo]
    products: Dict[int, ProductInfo]
    sellers: Dict[int, str]


def to_float(value: Optional[object]) -> float:
    """Converte Decimal/None do driver em float."""
    return 0.0 if value is None else float(value)


@dataclass(frozen=True)
class OpenOrderRow:
    """Pedido do dia ainda em fluxo (não faturado): quem digitou, vendeu, separou, conferiu e embalou."""

    number: int
    status: str
    customer: str
    seller: str
    operator: str
    separator: str
    checker: str
    packer: str
    total: float
    started_at: Optional[datetime]


@dataclass(frozen=True)
class PersonOrdersRow:
    """Pedidos do dia por pessoa e papel (OPERATOR, SELLER, SEPARATOR, CHECKER, PACKER)."""

    role: str
    person: str
    orders: int
    total: float
