"""
Repositório somente leitura da Área do Vendedor (SQL Server 2008 R2 — ERP Atrio).

Todas as consultas são estritamente SELECT validadas por `is_readonly_query` e parametrizadas
com `?` (zero concatenação de entradas do usuário). Reutiliza o esquema oficial do ERP Atrio:
`Externo01.Vendas`, `dbo.MetaMes`, `dbo.Vendedores`, `dbo.Clientes`, `dbo.Fornecedor`,
`Externo01.Produto`.
"""
from __future__ import annotations

from collections import OrderedDict, defaultdict
from datetime import date, timedelta
import logging
import threading
import time
from typing import Callable, Dict, List, Optional, Sequence, Tuple, TypeVar

import pyodbc

from src.core.database import DatabaseSecurityError, get_db_connection_string, is_readonly_query
from src.modules.dashboard.repository.dashboard_repository import (
    COMPANY_ID,
    CONNECT_TIMEOUT_SECONDS,
    NET_VALUE,
    QUERY_TIMEOUT_SECONDS,
    SALES_FILTER,
    SELLER_SHORT_NAME,
    UNKNOWN_LABEL,
)
from src.modules.seller.domain.churn import SellerCustomerHistory
from src.modules.seller.domain.exceptions import SellerDatabaseUnavailableError
from src.modules.seller.domain.suggested_sale import (
    CatalogProduct,
    CoOccurrenceRule,
    CustomerSkuPurchase,
)
from src.modules.seller.repository.records import (
    CampaignSellerProgressRecord,
    CampaignTotalsRecord,
    CustomerOrderRecord,
    OrderItemRecord,
    ProductPositivationRecord,
    SellerCustomerRecord,
    SellerInfoRecord,
    SellerMonthlySnapshot,
    SupplierPositivationRecord,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

# Expressões SQL constantes (nenhuma entrada do usuário é interpolada)
ALL_SELLERS_CODE = "ALL"
ALL_SELLERS_NAME = "Todos os vendedores"
SELLER_CODE_EXPR = "UPPER(LTRIM(RTRIM(CAST(v.[Cod Vendedor] AS VARCHAR(50)))))"
VND_CODE_EXPR = "UPPER(LTRIM(RTRIM(CAST(s.Id_Vnd AS VARCHAR(50)))))"
CUSTOMER_CODE_EXPR = "UPPER(LTRIM(RTRIM(CAST(v.[Cod Cliente] AS VARCHAR(50)))))"
SKU_CODE_EXPR = "LTRIM(RTRIM(CAST(v.[Cod Produto] AS VARCHAR(50))))"
QTY_VALUE = "CAST(v.[Qtd Venda] AS FLOAT)"
SALE_DAY_EXPR = "CAST(v.[Data] AS DATE)"

LIST_ACTIVE_SELLERS_SQL = f"""
SELECT DISTINCT
       {VND_CODE_EXPR} AS code,
       {SELLER_SHORT_NAME} AS name
FROM dbo.Vendedores s
WHERE s.Empresa_Vnd = ?
  AND EXISTS (
      SELECT 1
      FROM Externo01.Vendas v
      WHERE {SALES_FILTER}
        AND v.[Cod Vendedor] = s.Id_Vnd
        AND v.[Data] >= ?
  )
ORDER BY name
""".strip()

SELLER_INFO_SQL = f"""
SELECT TOP 1
       {VND_CODE_EXPR} AS code,
       {SELLER_SHORT_NAME} AS name
FROM dbo.Vendedores s
WHERE s.Empresa_Vnd = ?
  AND {VND_CODE_EXPR} = ?
""".strip()

SELLER_GOAL_SQL = """
SELECT ISNULL(SUM(CAST(g.valor_Met AS DECIMAL(18,2))), 0) AS goal_value
FROM dbo.MetaMes g
WHERE g.Empresa_met = ?
  AND g.Mesano_Met >= ? AND g.Mesano_Met < ?
  AND UPPER(LTRIM(RTRIM(CAST(g.Vendedor_Met AS VARCHAR(50))))) = ?
""".strip()

SELLER_MONTH_INVOICED_SQL = f"""
SELECT ISNULL(SUM({NET_VALUE}), 0) AS invoiced,
       COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Cod Cliente] END) AS positivated
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Cod Vendedor] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
""".strip()

SELLER_PORTFOLIO_COUNT_SQL = f"""
SELECT COUNT(DISTINCT v.[Cod Cliente]) AS total_customers
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Cod Vendedor] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
""".strip()

SELLER_SUPPLIER_POSITIVATION_SQL = f"""
SELECT ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}') AS supplier,
       COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Cod Cliente] END) AS customers_count,
       SUM({NET_VALUE}) AS revenue
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Cod Vendedor] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
GROUP BY ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}')
HAVING SUM({NET_VALUE}) > 0
ORDER BY SUM({NET_VALUE}) DESC
""".strip()

SELLER_PRODUCT_POSITIVATION_SQL = f"""
SELECT TOP 25
       {SKU_CODE_EXPR} AS sku,
       MAX(ISNULL(LTRIM(RTRIM(v.[Produto])), '{UNKNOWN_LABEL}')) AS name,
       MAX(ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}')) AS supplier,
       COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Cod Cliente] END) AS customers_count,
       SUM({QTY_VALUE}) AS quantity,
       SUM({NET_VALUE}) AS revenue
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Cod Vendedor] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
GROUP BY {SKU_CODE_EXPR}
HAVING SUM({NET_VALUE}) > 0
ORDER BY SUM({NET_VALUE}) DESC
""".strip()

SELLER_CUSTOMERS_SQL = f"""
SELECT {CUSTOMER_CODE_EXPR} AS code,
       MAX(ISNULL(LTRIM(RTRIM(c.Nome_cli)), ISNULL(LTRIM(RTRIM(v.[Cliente])), '{UNKNOWN_LABEL}'))) AS name,
       MAX(ISNULL(LTRIM(RTRIM(c.Cidade_cli)), ISNULL(LTRIM(RTRIM(v.[Cidade])), '{UNKNOWN_LABEL}'))) AS city,
       MAX(ISNULL(LTRIM(RTRIM(c.UF_cli)), ISNULL(LTRIM(RTRIM(v.[UF])), ''))) AS uf,
       MAX(CASE WHEN v.[Valor Venda] > 0 THEN {SALE_DAY_EXPR} END) AS last_purchase_date,
       SUM(CASE WHEN v.[Data] >= ? THEN {NET_VALUE} ELSE 0 END) AS revenue_90d,
       SUM({NET_VALUE}) AS revenue_12m,
       COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Numero Nota] END) AS orders_12m
FROM Externo01.Vendas v
LEFT JOIN dbo.Clientes c
       ON c.Empresa_Cli = ? AND c.id_cli = v.[Cod Cliente]
WHERE {SALES_FILTER}
  AND v.[Cod Vendedor] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
GROUP BY {CUSTOMER_CODE_EXPR}
ORDER BY revenue_90d DESC, revenue_12m DESC
""".strip()

CUSTOMER_SKU_PURCHASES_SQL = f"""
SELECT {SKU_CODE_EXPR} AS sku,
       MAX(ISNULL(LTRIM(RTRIM(v.[Produto])), '{UNKNOWN_LABEL}')) AS name,
       MAX(ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}')) AS supplier,
       {SALE_DAY_EXPR} AS purchase_date,
       SUM({QTY_VALUE}) AS qty,
       CASE
           WHEN SUM({QTY_VALUE}) > 0 THEN SUM({NET_VALUE}) / SUM({QTY_VALUE})
           ELSE 0
       END AS unit_price
FROM Externo01.Vendas v
WHERE v.[Opera\u00e7\u00e3o] = 'VENDA'
  AND v.[Cod Vendedor] = ?
  AND v.[Cod Cliente] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
  AND v.[Qtd Venda] > 0
GROUP BY {SKU_CODE_EXPR}, {SALE_DAY_EXPR}
ORDER BY {SALE_DAY_EXPR} ASC
""".strip()

# Compras por SKU de TODOS os clientes do vendedor numa só consulta (antes: uma consulta por cliente, 25 por dashboard, cada
# uma abrindo conexão no ERP lento). Filtro direto em [Cod Vendedor] para não estourar o TEMPDB (ver abaixo).
SELLER_SKU_PURCHASES_SQL = f"""
SELECT {CUSTOMER_CODE_EXPR} AS customer,
       {SKU_CODE_EXPR} AS sku,
       MAX(ISNULL(LTRIM(RTRIM(v.[Produto])), '{UNKNOWN_LABEL}')) AS name,
       MAX(ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}')) AS supplier,
       {SALE_DAY_EXPR} AS purchase_date,
       SUM({QTY_VALUE}) AS qty,
       CASE
           WHEN SUM({QTY_VALUE}) > 0 THEN SUM({NET_VALUE}) / SUM({QTY_VALUE})
           ELSE 0
       END AS unit_price
FROM Externo01.Vendas v
WHERE v.[Opera\u00e7\u00e3o] = 'VENDA'
  AND v.[Cod Vendedor] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
  AND v.[Qtd Venda] > 0
GROUP BY {CUSTOMER_CODE_EXPR}, {SKU_CODE_EXPR}, {SALE_DAY_EXPR}
OPTION (MAXDOP 1, RECOMPILE)
""".strip()

# Filtro direto em [Cod Vendedor] (sargável) e sem GROUP BY/ORDER BY: com UPPER/LTRIM/CAST na coluna o SQL Server varre a
# view inteira e estoura o TEMPDB do ERP (insufficient disk space). A deduplicação por dia e a ordenação ficam no Python.
SELLER_CHURN_ORDER_DATES_SQL = f"""
SELECT {CUSTOMER_CODE_EXPR} AS code,
       v.[Data] AS order_date
FROM Externo01.Vendas v
WHERE v.[Opera\u00e7\u00e3o] = 'VENDA'
  AND v.[Cod Vendedor] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
  AND v.[Valor Venda] > 0
OPTION (MAXDOP 1, RECOMPILE)
""".strip()

# Últimas compras (linhas de nota) de UM cliente do vendedor. Filtros diretos nas colunas (sargável); as notas são agrupadas
# no Python. TOP limita o volume; a última nota pode vir incompleta e é descartada quando o limite é atingido.
CUSTOMER_RECENT_PURCHASES_LIMIT = 800
CUSTOMER_RECENT_PURCHASES_SQL = f"""
SELECT TOP {CUSTOMER_RECENT_PURCHASES_LIMIT}
       v.[Numero Nota] AS invoice_no,
       v.[Data] AS order_date,
       {SKU_CODE_EXPR} AS sku,
       ISNULL(LTRIM(RTRIM(v.[Produto])), '{UNKNOWN_LABEL}') AS name,
       ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}') AS supplier,
       {QTY_VALUE} AS qty,
       {NET_VALUE} AS total
FROM Externo01.Vendas v
WHERE v.[Opera\u00e7\u00e3o] = 'VENDA'
  AND v.[Cod Vendedor] = ?
  AND v.[Cod Cliente] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
  AND v.[Valor Venda] > 0
ORDER BY v.[Data] DESC, v.[Numero Nota] DESC
OPTION (MAXDOP 1, RECOMPILE)
""".strip()

ACTIVE_CATALOG_SQL = f"""
SELECT LTRIM(RTRIM(CAST(p.[Codigo] AS VARCHAR(50)))) AS sku,
       ISNULL(LTRIM(RTRIM(p.[Descricao])), '{UNKNOWN_LABEL}') AS name,
       ISNULL(LTRIM(RTRIM(p.[Fornecedor])), '{UNKNOWN_LABEL}') AS supplier,
       CAST(p.[Pc.Venda] AS FLOAT) AS unit_price,
       CAST(p.[Estoque] AS FLOAT) AS stock
FROM Externo01.Produto p
INNER JOIN dbo.Produtos dp ON dp.Empresa_Pro = ? AND dp.Id_Pro = p.[Codigo]
WHERE p.[Pc.Venda] > 0
  AND dp.inativo_pro = 0
  AND p.[Estoque] > 0
""".strip()

COOCCURRENCE_BASKETS_SQL = f"""
SELECT TOP 5000
       v.[Numero Nota] AS invoice_no,
       {SKU_CODE_EXPR} AS sku
FROM Externo01.Vendas v
WHERE v.[Opera\u00e7\u00e3o] = 'VENDA'
  AND v.[Cod Vendedor] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
  AND v.[Valor Venda] > 0
GROUP BY v.[Numero Nota], {SKU_CODE_EXPR}
""".strip()

# Queries consolidadas (ALL): usadas exclusivamente para ADMIN/GERENTE quando seller_code == "ALL".
ALL_SELLERS_GOAL_SQL = """
SELECT ISNULL(SUM(CAST(g.valor_Met AS DECIMAL(18,2))), 0) AS goal_value
FROM dbo.MetaMes g
WHERE g.Empresa_met = ?
  AND g.Mesano_Met >= ? AND g.Mesano_Met < ?
""".strip()

ALL_SELLERS_MONTH_INVOICED_SQL = f"""
SELECT ISNULL(SUM({NET_VALUE}), 0) AS invoiced,
       COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Cod Cliente] END) AS positivated
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Data] >= ? AND v.[Data] < ?
""".strip()

ALL_SELLERS_PORTFOLIO_COUNT_SQL = f"""
SELECT COUNT(DISTINCT v.[Cod Cliente]) AS total_customers
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Data] >= ? AND v.[Data] < ?
""".strip()

ALL_SELLERS_SUPPLIER_POSITIVATION_SQL = f"""
SELECT ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}') AS supplier,
       COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Cod Cliente] END) AS customers_count,
       SUM({NET_VALUE}) AS revenue
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Data] >= ? AND v.[Data] < ?
GROUP BY ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}')
HAVING SUM({NET_VALUE}) > 0
ORDER BY SUM({NET_VALUE}) DESC
""".strip()

ALL_SELLERS_PRODUCT_POSITIVATION_SQL = f"""
SELECT TOP 25
       {SKU_CODE_EXPR} AS sku,
       MAX(ISNULL(LTRIM(RTRIM(v.[Produto])), '{UNKNOWN_LABEL}')) AS name,
       MAX(ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}')) AS supplier,
       COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Cod Cliente] END) AS customers_count,
       SUM({QTY_VALUE}) AS quantity,
       SUM({NET_VALUE}) AS revenue
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Data] >= ? AND v.[Data] < ?
GROUP BY {SKU_CODE_EXPR}
HAVING SUM({NET_VALUE}) > 0
ORDER BY SUM({NET_VALUE}) DESC
""".strip()

ALL_SELLERS_CUSTOMERS_SQL = f"""
SELECT {CUSTOMER_CODE_EXPR} AS code,
       MAX(ISNULL(LTRIM(RTRIM(c.Nome_cli)), ISNULL(LTRIM(RTRIM(v.[Cliente])), '{UNKNOWN_LABEL}'))) AS name,
       MAX(ISNULL(LTRIM(RTRIM(c.Cidade_cli)), ISNULL(LTRIM(RTRIM(v.[Cidade])), '{UNKNOWN_LABEL}'))) AS city,
       MAX(ISNULL(LTRIM(RTRIM(c.UF_cli)), ISNULL(LTRIM(RTRIM(v.[UF])), ''))) AS uf,
       MAX(CASE WHEN v.[Valor Venda] > 0 THEN {SALE_DAY_EXPR} END) AS last_purchase_date,
       SUM(CASE WHEN v.[Data] >= ? THEN {NET_VALUE} ELSE 0 END) AS revenue_90d,
       SUM({NET_VALUE}) AS revenue_12m,
       COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Numero Nota] END) AS orders_12m
FROM Externo01.Vendas v
LEFT JOIN dbo.Clientes c
       ON c.Empresa_Cli = ? AND c.id_cli = v.[Cod Cliente]
WHERE {SALES_FILTER}
  AND v.[Data] >= ? AND v.[Data] < ?
GROUP BY {CUSTOMER_CODE_EXPR}
ORDER BY revenue_90d DESC, revenue_12m DESC
""".strip()

ALL_SELLERS_SKU_PURCHASES_SQL = f"""
SELECT {CUSTOMER_CODE_EXPR} AS customer,
       {SKU_CODE_EXPR} AS sku,
       MAX(ISNULL(LTRIM(RTRIM(v.[Produto])), '{UNKNOWN_LABEL}')) AS name,
       MAX(ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}')) AS supplier,
       {SALE_DAY_EXPR} AS purchase_date,
       SUM({QTY_VALUE}) AS qty,
       CASE
           WHEN SUM({QTY_VALUE}) > 0 THEN SUM({NET_VALUE}) / SUM({QTY_VALUE})
           ELSE 0
       END AS unit_price
FROM Externo01.Vendas v
WHERE v.[Opera\u00e7\u00e3o] = 'VENDA'
  AND v.[Data] >= ? AND v.[Data] < ?
  AND v.[Qtd Venda] > 0
GROUP BY {CUSTOMER_CODE_EXPR}, {SKU_CODE_EXPR}, {SALE_DAY_EXPR}
OPTION (MAXDOP 1, RECOMPILE)
""".strip()

ALL_SELLERS_CHURN_ORDER_DATES_SQL = f"""
SELECT {CUSTOMER_CODE_EXPR} AS code,
       v.[Data] AS order_date
FROM Externo01.Vendas v
WHERE v.[Opera\u00e7\u00e3o] = 'VENDA'
  AND v.[Data] >= ? AND v.[Data] < ?
  AND v.[Valor Venda] > 0
OPTION (MAXDOP 1, RECOMPILE)
""".strip()

ALL_SELLERS_CUSTOMER_RECENT_PURCHASES_SQL = f"""
SELECT TOP {CUSTOMER_RECENT_PURCHASES_LIMIT}
       v.[Numero Nota] AS invoice_no,
       v.[Data] AS order_date,
       {SKU_CODE_EXPR} AS sku,
       ISNULL(LTRIM(RTRIM(v.[Produto])), '{UNKNOWN_LABEL}') AS name,
       ISNULL(LTRIM(RTRIM(v.[Fornecedor])), '{UNKNOWN_LABEL}') AS supplier,
       {QTY_VALUE} AS qty,
       {NET_VALUE} AS total
FROM Externo01.Vendas v
WHERE v.[Opera\u00e7\u00e3o] = 'VENDA'
  AND v.[Cod Cliente] = ?
  AND v.[Data] >= ? AND v.[Data] < ?
  AND v.[Valor Venda] > 0
ORDER BY v.[Data] DESC, v.[Numero Nota] DESC
OPTION (MAXDOP 1, RECOMPILE)
""".strip()

ALL_SELLERS_COOCCURRENCE_BASKETS_SQL = f"""
SELECT TOP 5000
       v.[Numero Nota] AS invoice_no,
       {SKU_CODE_EXPR} AS sku
FROM Externo01.Vendas v
WHERE v.[Opera\u00e7\u00e3o] = 'VENDA'
  AND v.[Data] >= ? AND v.[Data] < ?
  AND v.[Valor Venda] > 0
GROUP BY v.[Numero Nota], {SKU_CODE_EXPR}
""".strip()

ALL_SELLER_QUERIES: Dict[str, str] = {
    "list_active_sellers": LIST_ACTIVE_SELLERS_SQL,
    "seller_info": SELLER_INFO_SQL,
    "seller_goal": SELLER_GOAL_SQL,
    "seller_month_invoiced": SELLER_MONTH_INVOICED_SQL,
    "seller_portfolio_count": SELLER_PORTFOLIO_COUNT_SQL,
    "seller_supplier_positivation": SELLER_SUPPLIER_POSITIVATION_SQL,
    "seller_product_positivation": SELLER_PRODUCT_POSITIVATION_SQL,
    "seller_customers": SELLER_CUSTOMERS_SQL,
    "customer_sku_purchases": CUSTOMER_SKU_PURCHASES_SQL,
    "seller_churn_order_dates": SELLER_CHURN_ORDER_DATES_SQL,
    "seller_sku_purchases": SELLER_SKU_PURCHASES_SQL,
    "customer_recent_purchases": CUSTOMER_RECENT_PURCHASES_SQL,
    "active_catalog": ACTIVE_CATALOG_SQL,
    "cooccurrence_baskets": COOCCURRENCE_BASKETS_SQL,
    "all_sellers_goal": ALL_SELLERS_GOAL_SQL,
    "all_sellers_month_invoiced": ALL_SELLERS_MONTH_INVOICED_SQL,
    "all_sellers_portfolio_count": ALL_SELLERS_PORTFOLIO_COUNT_SQL,
    "all_sellers_supplier_positivation": ALL_SELLERS_SUPPLIER_POSITIVATION_SQL,
    "all_sellers_product_positivation": ALL_SELLERS_PRODUCT_POSITIVATION_SQL,
    "all_sellers_customers": ALL_SELLERS_CUSTOMERS_SQL,
    "all_sellers_sku_purchases": ALL_SELLERS_SKU_PURCHASES_SQL,
    "all_sellers_churn_order_dates": ALL_SELLERS_CHURN_ORDER_DATES_SQL,
    "all_sellers_customer_recent_purchases": ALL_SELLERS_CUSTOMER_RECENT_PURCHASES_SQL,
    "all_sellers_cooccurrence_baskets": ALL_SELLERS_COOCCURRENCE_BASKETS_SQL,
}


def _as_date(value: object) -> Optional[date]:
    if value is None:
        return None
    if hasattr(value, "date") and callable(value.date):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def _to_float(value: object) -> float:
    return float(value) if value is not None else 0.0


def _compute_cooccurrence_rules(baskets: Sequence[Tuple[object, str]]) -> List[CoOccurrenceRule]:
    """Constrói regras simples de co-ocorrência (suporte, confiança e lift) a partir de notas fiscais."""
    by_invoice: Dict[object, set[str]] = defaultdict(set)
    for invoice_no, sku in baskets:
        by_invoice[invoice_no].add(sku)

    total_baskets = len(by_invoice)
    if total_baskets < 2:
        return []

    sku_counts: Dict[str, int] = defaultdict(int)
    pair_counts: Dict[Tuple[str, str], int] = defaultdict(int)
    for skus in by_invoice.values():
        sku_list = sorted(skus)
        for sku in sku_list:
            sku_counts[sku] += 1
        for i in range(len(sku_list)):
            for j in range(i + 1, len(sku_list)):
                pair_counts[(sku_list[i], sku_list[j])] += 1

    rules: List[CoOccurrenceRule] = []
    for (a, b), both in pair_counts.items():
        if both < 2:
            continue
        p_a = sku_counts[a] / total_baskets
        p_b = sku_counts[b] / total_baskets
        p_ab = both / total_baskets
        lift = p_ab / (p_a * p_b) if (p_a * p_b) > 0 else 0.0
        if lift < 1.1:
            continue
        conf_ab = both / sku_counts[a]
        conf_ba = both / sku_counts[b]
        score_ab = min(0.99, round(conf_ab * min(lift / 3.0, 1.0), 4))
        score_ba = min(0.99, round(conf_ba * min(lift / 3.0, 1.0), 4))
        rules.append(CoOccurrenceRule(a, b, score_ab, round(lift, 2), round(conf_ab, 2)))
        rules.append(CoOccurrenceRule(b, a, score_ba, round(lift, 2), round(conf_ba, 2)))
    return rules


class SellerRepository:
    """Repositório somente leitura do módulo seller contra SQL Server (ERP Atrio)."""

    data_source = "ERP"
    _CACHE_MAX_ENTRIES = 200

    def __init__(self, max_cache_entries: Optional[int] = None) -> None:
        self._max_cache_entries = max_cache_entries if max_cache_entries is not None else self._CACHE_MAX_ENTRIES
        self._sku_lock = threading.Lock()
        self._sku_cache: OrderedDict[Tuple[str, date], Tuple[float, Dict[str, List[CustomerSkuPurchase]]]] = OrderedDict()
        self._cache_guard = threading.Lock()
        self._key_locks: Dict[Tuple, threading.Lock] = {}
        self._cache: OrderedDict[Tuple, Tuple[float, object]] = OrderedDict()

    def _cached(self, key: Tuple, loader: Callable[[], T]) -> T:
        """Cache curto LRU em memória com trava por chave: chamadas paralelas à mesma consulta esperam a primeira."""
        with self._cache_guard:
            lock = self._key_locks.setdefault(key, threading.Lock())
        with lock:
            with self._cache_guard:
                hit = self._cache.get(key)
                if hit and time.monotonic() - hit[0] < self._SKU_CACHE_TTL_SECONDS:
                    self._cache.move_to_end(key)
                    return hit[1]  # type: ignore[return-value]
            value = loader()
            with self._cache_guard:
                self._cache[key] = (time.monotonic(), value)
                self._cache.move_to_end(key)
                while len(self._cache) > self._max_cache_entries:
                    evicted_key, _ = self._cache.popitem(last=False)
                    evicted_lock = self._key_locks.get(evicted_key)
                    if evicted_lock is not None and not evicted_lock.locked():
                        self._key_locks.pop(evicted_key, None)
            return value

    def warm_sku_purchases(self, seller_code: str, reference_date: date) -> None:
        """Carrega (e guarda em cache) as compras por SKU do vendedor; usado em paralelo com as demais consultas."""
        self._seller_sku_purchases(seller_code.strip().upper(), reference_date)

    def _query(self, name: str, params: Sequence[object] = ()) -> List[tuple]:
        return self._execute_readonly_sql(name, ALL_SELLER_QUERIES[name], params)

    def _execute_readonly_sql(self, name: str, sql: str, params: Sequence[object] = ()) -> List[tuple]:
        if not is_readonly_query(sql):
            raise DatabaseSecurityError("Acesso negado: apenas SELECT estrito é permitido.")
        started = time.monotonic()
        try:
            conn = pyodbc.connect(get_db_connection_string(), timeout=CONNECT_TIMEOUT_SECONDS)
            try:
                conn.timeout = QUERY_TIMEOUT_SECONDS
                cur = conn.cursor()
                cur.execute(sql, tuple(params))
                rows = cur.fetchall()
            finally:
                conn.close()
        except DatabaseSecurityError:
            raise
        except (pyodbc.Error, ValueError, OSError) as exc:
            logger.warning("[SELLER_REPO] %s indisponível (%s)", name, type(exc).__name__)
            raise SellerDatabaseUnavailableError() from None
        logger.info("[SELLER_REPO] %s concluída em %.0f ms", name, (time.monotonic() - started) * 1000)
        return rows

    def list_sellers(self, reference_date: date) -> List[SellerInfoRecord]:
        return self._cached(("sellers", reference_date), lambda: self._load_sellers(reference_date))

    def _load_sellers(self, reference_date: date) -> List[SellerInfoRecord]:
        since = reference_date - timedelta(days=365)
        rows = self._query("list_active_sellers", (COMPANY_ID, since))
        return [SellerInfoRecord(str(r[0]).strip().upper(), str(r[1]).strip()) for r in rows]

    def get_seller_info(self, seller_code: str) -> Optional[SellerInfoRecord]:
        code = seller_code.strip().upper()
        if code == ALL_SELLERS_CODE:
            return SellerInfoRecord(ALL_SELLERS_CODE, ALL_SELLERS_NAME)
        rows = self._query("seller_info", (COMPANY_ID, code))
        if not rows:
            return None
        return SellerInfoRecord(str(rows[0][0]).strip().upper(), str(rows[0][1]).strip())

    def get_monthly_snapshot(
        self,
        seller_code: str,
        month_start: date,
        month_end: date,
        reference_date: date,
    ) -> Optional[SellerMonthlySnapshot]:
        code = seller_code.strip().upper()
        return self._cached(
            ("snapshot", code, month_start, month_end, reference_date),
            lambda: self._load_monthly_snapshot(code, month_start, month_end, reference_date),
        )

    def _load_monthly_snapshot(
        self,
        code: str,
        month_start: date,
        month_end: date,
        reference_date: date,
    ) -> Optional[SellerMonthlySnapshot]:
        seller = self.get_seller_info(code)
        if seller is None:
            return None

        end_exclusive = month_end + timedelta(days=1)
        portfolio_start = reference_date - timedelta(days=365)
        portfolio_end_excl = reference_date + timedelta(days=1)
        is_all = code == ALL_SELLERS_CODE

        try:
            goal_rows = (
                self._query("all_sellers_goal", (COMPANY_ID, month_start, end_exclusive))
                if is_all
                else self._query("seller_goal", (COMPANY_ID, month_start, end_exclusive, code))
            )
            target = _to_float(goal_rows[0][0]) if goal_rows else 0.0
        except SellerDatabaseUnavailableError:
            raise
        except Exception:
            target = 0.0

        inv_rows = (
            self._query("all_sellers_month_invoiced", (month_start, end_exclusive))
            if is_all
            else self._query("seller_month_invoiced", (code, month_start, end_exclusive))
        )
        invoiced = _to_float(inv_rows[0][0]) if inv_rows else 0.0
        positivated = int(inv_rows[0][1] or 0) if inv_rows else 0

        port_rows = (
            self._query("all_sellers_portfolio_count", (portfolio_start, portfolio_end_excl))
            if is_all
            else self._query("seller_portfolio_count", (code, portfolio_start, portfolio_end_excl))
        )
        customers_total = max(positivated, int(port_rows[0][0] or 0) if port_rows else 0)

        sup_rows = (
            self._query("all_sellers_supplier_positivation", (month_start, end_exclusive))
            if is_all
            else self._query("seller_supplier_positivation", (code, month_start, end_exclusive))
        )
        by_supplier = tuple(
            SupplierPositivationRecord(str(r[0]).strip(), int(r[1] or 0), round(_to_float(r[2]), 2))
            for r in sup_rows
        )

        prod_rows = (
            self._query("all_sellers_product_positivation", (month_start, end_exclusive))
            if is_all
            else self._query("seller_product_positivation", (code, month_start, end_exclusive))
        )
        by_product = tuple(
            ProductPositivationRecord(
                sku=str(r[0]).strip(),
                name=str(r[1]).strip(),
                supplier=str(r[2]).strip(),
                customers_count=int(r[3] or 0),
                quantity=round(_to_float(r[4]), 2),
                revenue=round(_to_float(r[5]), 2),
            )
            for r in prod_rows
        )

        return SellerMonthlySnapshot(
            seller=seller,
            target=round(target, 2),
            goal_source="ERP_SELLERS",
            invoiced=round(invoiced, 2),
            customers_total=customers_total,
            customers_positivated=positivated,
            by_supplier=by_supplier,
            by_product=by_product,
        )

    def list_customers(self, seller_code: str, reference_date: date) -> List[SellerCustomerRecord]:
        code = seller_code.strip().upper()
        return self._cached(("customers", code, reference_date), lambda: self._load_customers(code, reference_date))

    def _load_customers(self, code: str, reference_date: date) -> List[SellerCustomerRecord]:
        since_90d = reference_date - timedelta(days=90)
        since_12m = reference_date - timedelta(days=365)
        end_excl = reference_date + timedelta(days=1)
        rows = (
            self._query("all_sellers_customers", (since_90d, COMPANY_ID, since_12m, end_excl))
            if code == ALL_SELLERS_CODE
            else self._query("seller_customers", (since_90d, COMPANY_ID, code, since_12m, end_excl))
        )
        customers: List[SellerCustomerRecord] = []
        for r in rows:
            orders_12m = int(r[7] or 0)
            rev_12m = round(_to_float(r[6]), 2)
            avg_ticket = round(rev_12m / orders_12m, 2) if orders_12m > 0 else 0.0
            customers.append(
                SellerCustomerRecord(
                    code=str(r[0]).strip().upper(),
                    name=str(r[1]).strip(),
                    city=str(r[2]).strip(),
                    uf=str(r[3]).strip().upper(),
                    last_purchase_date=_as_date(r[4]),
                    revenue_90d=round(_to_float(r[5]), 2),
                    revenue_12m=rev_12m,
                    orders_12m=orders_12m,
                    avg_ticket=avg_ticket,
                )
            )
        return customers

    _SKU_CACHE_TTL_SECONDS = 600

    def _seller_sku_purchases(self, seller_code: str, reference_date: date) -> Dict[str, List[CustomerSkuPurchase]]:
        """Compras por SKU de todos os clientes do vendedor, agrupadas por cliente (cache curto por vendedor/dia)."""
        key = (seller_code, reference_date)
        with self._sku_lock:
            cached = self._sku_cache.get(key)
            if cached and time.monotonic() - cached[0] < self._SKU_CACHE_TTL_SECONDS:
                self._sku_cache.move_to_end(key)
                return cached[1]
            since_18m = reference_date - timedelta(days=540)
            end_excl = reference_date + timedelta(days=1)
            rows = (
                self._query("all_sellers_sku_purchases", (since_18m, end_excl))
                if seller_code == ALL_SELLERS_CODE
                else self._query("seller_sku_purchases", (seller_code, since_18m, end_excl))
            )
            by_customer: Dict[str, List[CustomerSkuPurchase]] = defaultdict(list)
            for r in rows:
                qty = _to_float(r[5])
                if qty <= 0:
                    continue
                by_customer[str(r[0]).strip().upper()].append(
                    CustomerSkuPurchase(
                        sku=str(r[1]).strip(),
                        name=str(r[2]).strip(),
                        supplier=str(r[3]).strip(),
                        purchase_date=_as_date(r[4]) or reference_date,
                        quantity=qty,
                        unit_price=round(_to_float(r[6]), 2),
                    )
                )
            for purchases in by_customer.values():
                purchases.sort(key=lambda p: p.purchase_date)
            result = dict(by_customer)
            self._sku_cache[key] = (time.monotonic(), result)
            self._sku_cache.move_to_end(key)
            while len(self._sku_cache) > self._max_cache_entries:
                self._sku_cache.popitem(last=False)
            return result

    def get_customer_sku_purchases(
        self,
        seller_code: str,
        customer_code: str,
        reference_date: date,
    ) -> List[CustomerSkuPurchase]:
        by_customer = self._seller_sku_purchases(seller_code.strip().upper(), reference_date)
        return list(by_customer.get(customer_code.strip().upper(), []))

    def get_customer_recent_orders(
        self,
        seller_code: str,
        customer_code: str,
        reference_date: date,
        max_orders: int = 10,
    ) -> List[CustomerOrderRecord]:
        """Últimas compras do cliente (mais recente primeiro), com os itens de cada nota."""
        code = seller_code.strip().upper()
        c_code = customer_code.strip().upper()
        since = reference_date - timedelta(days=365)
        end_excl = reference_date + timedelta(days=1)
        rows = (
            self._query("all_sellers_customer_recent_purchases", (c_code, since, end_excl))
            if code == ALL_SELLERS_CODE
            else self._query("customer_recent_purchases", (code, c_code, since, end_excl))
        )
        truncated = len(rows) >= CUSTOMER_RECENT_PURCHASES_LIMIT
        order: List[str] = []
        by_invoice: Dict[str, Dict[str, object]] = {}
        for r in rows:
            key = str(r[0]).strip()
            if key not in by_invoice:
                order.append(key)
                by_invoice[key] = {"date": _as_date(r[1]) or reference_date, "items": []}
            by_invoice[key]["items"].append(  # type: ignore[union-attr]
                OrderItemRecord(
                    sku=str(r[2]).strip(),
                    name=str(r[3]).strip(),
                    supplier=str(r[4]).strip(),
                    quantity=_to_float(r[5]),
                    total=round(_to_float(r[6]), 2),
                )
            )
        if truncated and len(order) > 1:
            order = order[:-1]  # a última nota do limite pode estar incompleta
        return [
            CustomerOrderRecord(invoice_no=k, order_date=by_invoice[k]["date"], items=tuple(by_invoice[k]["items"]))  # type: ignore[arg-type]
            for k in order[:max_orders]
        ]

    def get_churn_histories(self, seller_code: str, reference_date: date) -> List[SellerCustomerHistory]:
        code = seller_code.strip().upper()
        return self._cached(("churn", code, reference_date), lambda: self._load_churn_histories(seller_code, reference_date))

    def _load_churn_histories(self, seller_code: str, reference_date: date) -> List[SellerCustomerHistory]:
        code = seller_code.strip().upper()
        customers = self.list_customers(code, reference_date)
        since_18m = reference_date - timedelta(days=540)
        end_excl = reference_date + timedelta(days=1)
        rows = (
            self._query("all_sellers_churn_order_dates", (since_18m, end_excl))
            if code == ALL_SELLERS_CODE
            else self._query("seller_churn_order_dates", (code, since_18m, end_excl))
        )
        dates_by_customer: Dict[str, List[date]] = defaultdict(list)
        for r in rows:
            d = _as_date(r[1])
            if d is not None:
                dates_by_customer[str(r[0]).strip().upper()].append(d)
        for customer_dates in dates_by_customer.values():
            customer_dates[:] = sorted(set(customer_dates))

        return [
            SellerCustomerHistory(
                code=c.code,
                name=c.name,
                city=c.city,
                uf=c.uf,
                order_dates=tuple(dates_by_customer.get(c.code, [c.last_purchase_date] if c.last_purchase_date else [])),
                revenue_12m=c.revenue_12m,
            )
            for c in customers
        ]

    def get_active_catalog(self) -> Dict[str, CatalogProduct]:
        return self._cached(("catalog",), self._load_active_catalog)

    def _load_active_catalog(self) -> Dict[str, CatalogProduct]:
        rows = self._query("active_catalog", (COMPANY_ID,))
        return {
            str(r[0]).strip(): CatalogProduct(
                sku=str(r[0]).strip(),
                name=str(r[1]).strip(),
                supplier=str(r[2]).strip(),
                unit_price=round(_to_float(r[3]), 2),
                stock=_to_float(r[4]),
            )
            for r in rows
        }

    def get_cooccurrence_rules(self, seller_code: str, reference_date: date) -> List[CoOccurrenceRule]:
        """Regras de venda cruzada calculadas SÓ com as notas do próprio vendedor (nunca com as de outros nem o total)."""
        code = seller_code.strip().upper()
        return self._cached(("rules", code, reference_date), lambda: self._load_cooccurrence_rules(code, reference_date))

    def _load_cooccurrence_rules(self, code: str, reference_date: date) -> List[CoOccurrenceRule]:
        since_180d = reference_date - timedelta(days=180)
        end_excl = reference_date + timedelta(days=1)
        rows = (
            self._query("all_sellers_cooccurrence_baskets", (since_180d, end_excl))
            if code == ALL_SELLERS_CODE
            else self._query("cooccurrence_baskets", (code, since_180d, end_excl))
        )
        return _compute_cooccurrence_rules([(r[0], str(r[1]).strip()) for r in rows])

    @staticmethod
    def _normalize_suppliers(suppliers: Sequence[str]) -> Tuple[str, ...]:
        return tuple(dict.fromkeys(s.strip().upper() for s in suppliers if s and s.strip()))

    def get_seller_campaign_progress(
        self,
        seller_code: str,
        start_date: date,
        end_date: date,
        suppliers: Sequence[str],
        reference_date: Optional[date] = None,
    ) -> CampaignSellerProgressRecord:
        code = seller_code.strip().upper()
        norm_suppliers = self._normalize_suppliers(suppliers)
        end_excl = end_date + timedelta(days=1)
        placeholders = ", ".join("?" for _ in norm_suppliers)
        sql = (
            f"SELECT ISNULL(ROUND(SUM(CAST(v.[Valor Venda] AS FLOAT)), 2), 0) AS revenue, "
            f"COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Cod Cliente] END) AS positivation, "
            f"ISNULL(ROUND(SUM(CAST(v.[Qtd Venda] AS FLOAT)), 2), 0) AS units "
            f"FROM Externo01.Vendas v "
            f"WHERE {SALES_FILTER} "
            f"AND v.[Cod Vendedor] = ? "
            f"AND v.[Data] >= ? AND v.[Data] < ? "
            f"AND UPPER(LTRIM(RTRIM(v.[Fornecedor]))) IN ({placeholders})"
        )
        rows = self._execute_readonly_sql(
            "seller_campaign_progress",
            sql,
            (code, start_date, end_excl, *norm_suppliers),
        )
        info = self.get_seller_info(code)
        seller_name = info.name if info is not None else code
        row = rows[0] if rows else (0.0, 0, 0.0)
        return CampaignSellerProgressRecord(
            seller_code=code,
            seller_name=seller_name,
            revenue=round(_to_float(row[0]), 2),
            positivation=int(row[1] or 0),
            units=round(_to_float(row[2]), 2),
        )

    def get_team_campaign_progress(
        self,
        start_date: date,
        end_date: date,
        suppliers: Sequence[str],
        reference_date: Optional[date] = None,
    ) -> Tuple[List[CampaignSellerProgressRecord], CampaignTotalsRecord]:
        norm_suppliers = self._normalize_suppliers(suppliers)
        end_excl = end_date + timedelta(days=1)
        ref = reference_date or end_date
        placeholders = ", ".join("?" for _ in norm_suppliers)

        sql_by_seller = (
            f"SELECT {SELLER_CODE_EXPR} AS seller_code, "
            f"MAX({SELLER_SHORT_NAME}) AS seller_name, "
            f"ISNULL(ROUND(SUM(CAST(v.[Valor Venda] AS FLOAT)), 2), 0) AS revenue, "
            f"COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Cod Cliente] END) AS positivation, "
            f"ISNULL(ROUND(SUM(CAST(v.[Qtd Venda] AS FLOAT)), 2), 0) AS units "
            f"FROM Externo01.Vendas v "
            f"LEFT JOIN dbo.Vendedores s ON s.Empresa_Vnd = ? AND s.Id_Vnd = v.[Cod Vendedor] "
            f"WHERE {SALES_FILTER} "
            f"AND v.[Data] >= ? AND v.[Data] < ? "
            f"AND UPPER(LTRIM(RTRIM(v.[Fornecedor]))) IN ({placeholders}) "
            f"GROUP BY {SELLER_CODE_EXPR}"
        )
        sql_global_pos = (
            f"SELECT COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Cod Cliente] END) AS total_positivation "
            f"FROM Externo01.Vendas v "
            f"WHERE {SALES_FILTER} "
            f"AND v.[Data] >= ? AND v.[Data] < ? "
            f"AND UPPER(LTRIM(RTRIM(v.[Fornecedor]))) IN ({placeholders})"
        )

        active_sellers = self.list_sellers(ref)
        rows = self._execute_readonly_sql(
            "team_campaign_progress",
            sql_by_seller,
            (COMPANY_ID, start_date, end_excl, *norm_suppliers),
        )
        global_rows = self._execute_readonly_sql(
            "team_campaign_global_positivation",
            sql_global_pos,
            (start_date, end_excl, *norm_suppliers),
        )

        by_code: Dict[str, CampaignSellerProgressRecord] = {
            s.code: CampaignSellerProgressRecord(
                seller_code=s.code,
                seller_name=s.name,
                revenue=0.0,
                positivation=0,
                units=0.0,
            )
            for s in active_sellers
        }
        for r in rows:
            s_code = str(r[0]).strip().upper()
            if not s_code:
                continue
            existing_name = by_code[s_code].seller_name if s_code in by_code else s_code
            s_name = str(r[1]).strip() if r[1] is not None and str(r[1]).strip() else existing_name
            by_code[s_code] = CampaignSellerProgressRecord(
                seller_code=s_code,
                seller_name=s_name,
                revenue=round(_to_float(r[2]), 2),
                positivation=int(r[3] or 0),
                units=round(_to_float(r[4]), 2),
            )

        sellers_list = sorted(by_code.values(), key=lambda item: (-item.revenue, item.seller_name))
        global_positivation = int(global_rows[0][0] or 0) if global_rows else 0
        totals = CampaignTotalsRecord(
            revenue=round(sum(s.revenue for s in sellers_list), 2),
            positivation=global_positivation,
            units=round(sum(s.units for s in sellers_list), 2),
        )
        return sellers_list, totals


__all__ = ["SellerRepository", "ALL_SELLER_QUERIES"]
