"""Repositório somente leitura do Dashboard de Vendas (SQL Server 2008 R2 — ERP Atrio; P-022, ADR-011 D2).

Todas as consultas são AGREGADAS no SQL e parametrizadas (`?`): nenhuma linha bruta chega à memória e não há
N+1. Só constantes do módulo (CFOPs, status, nomes de coluna) são interpoladas no texto; datas e empresa vão
como parâmetros vinculados. Compatível com SQL Server 2008 R2 (sem DATEFROMPARTS/EOMONTH/IIF/OFFSET-FETCH).
Falhas de driver viram DSH-004 (indisponível) ou DSH-006 (timeout) sem expor a mensagem original."""
from __future__ import annotations

import logging
import time
from datetime import date, timedelta
from typing import Any, Callable, Dict, List, Sequence, Tuple

import pyodbc

from src.core.database import DatabaseSecurityError, get_db_connection_string, is_readonly_query
from src.modules.dashboard.domain.exceptions import DatabaseUnavailableError, QueryTimeoutError
from src.modules.dashboard.domain.order_stages import COUNTED_STATUSES, IN_FLOW_STATUSES
from src.modules.dashboard.repository.records import (
    AbcRow,
    BucketCount,
    CityRow,
    CompositionRow,
    CustomerInfo,
    DailyCost,
    DailySales,
    ErpGoal,
    GrainRow,
    HourRow,
    MovementTotals,
    OpenOrderRow,
    PersonOrdersRow,
    ProductInfo,
    RankRow,
    SalesDictionaries,
    SellerDiscountRow,
    SellerGoalRow,
    StatusRow,
    to_float,
)

logger = logging.getLogger(__name__)

COMPANY_ID = 1
CONNECT_TIMEOUT_SECONDS = 15
QUERY_TIMEOUT_SECONDS = 25  # DSH-006 acima disso (P-192)
TIMEOUT_SQLSTATES = ("HYT00", "HYT01")

# Colunas acentuadas por escape unicode (o arquivo não depende da codificação do editor).
OPERATION = "v.[Opera\u00e7\u00e3o]"
SALES_FILTER = f"({OPERATION} = 'VENDA' OR {OPERATION} LIKE 'DEVOLU%')"
NET_VALUE = "CAST(v.[Valor Venda] AS DECIMAL(18,2))"
SALE_CFOPS: Tuple[str, ...] = ("5102", "6102", "5403", "6403", "5405", "5101", "6101", "5401", "6401", "5106", "6106")
CFOP_FILTER = "CAST(m.CFOP_Mov AS varchar(10)) IN (" + ", ".join(f"'{c}'" for c in SALE_CFOPS) + ")"
BONUS_IN_CFOPS: Tuple[str, ...] = ("1910", "2910")
BONUS_IN_CFOP_FILTER = "CAST(m.CFOP_Mov AS varchar(10)) IN (" + ", ".join(f"'{c}'" for c in BONUS_IN_CFOPS) + ")"
STATUS_FILTER = "c.Status_CabPed IN (" + ", ".join(f"'{s}'" for s in COUNTED_STATUSES) + ")"
# Só pedidos de operações de VENDA (dbo.operacoes.vendas_opr = 1): fora ficam orçamento (op. 2), bonificação
# (op. 3/42, CFOP 5910/6910), simples remessa, perda etc., que nunca viram faturamento (conciliação 10/12/2026).
SALE_OPERATION_FILTER = (
    "EXISTS (SELECT 1 FROM dbo.operacoes o "
    "WHERE o.empresa_opr = c.Empresa_CabPed AND o.id_opr = c.Operacao_CabPed AND o.vendas_opr = 1)"
)
DAY_BUCKET = "CAST(v.[Data] AS date)"
MONTH_BUCKET = "DATEADD(month, DATEDIFF(month, 0, v.[Data]), 0)"
UNKNOWN_LABEL = "NAO INFORMADO"

DAILY_SALES_SQL = f"""
SELECT n.sale_day,
       SUM(n.revenue) AS revenue,
       SUM(CASE WHEN n.positive_lines > 0 THEN 1 ELSE 0 END) AS invoices,
       SUM(n.skus) AS sku_lines
FROM (
    SELECT {DAY_BUCKET} AS sale_day,
           v.[Numero Nota] AS invoice_no,
           SUM({NET_VALUE}) AS revenue,
           SUM(CASE WHEN v.[Valor Venda] > 0 THEN 1 ELSE 0 END) AS positive_lines,
           COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Cod Produto] END) AS skus
    FROM Externo01.Vendas v
    WHERE {SALES_FILTER}
      AND v.[Data] >= ? AND v.[Data] < ?
    GROUP BY {DAY_BUCKET}, v.[Numero Nota]
) n
GROUP BY n.sale_day
ORDER BY n.sale_day
""".strip()

DAILY_COST_SQL = f"""
SELECT CAST(m.Data_Mov AS date) AS mov_day,
       SUM(CASE WHEN {CFOP_FILTER} THEN CAST(m.Quantidade_Mov AS FLOAT) * CAST(m.CustoPro_Mov AS FLOAT) ELSE 0 END) AS cmv,
       SUM(CASE WHEN {BONUS_IN_CFOP_FILTER} THEN CAST(m.Valor_Mov AS FLOAT) ELSE 0 END) AS supplier_bonuses
FROM dbo.Movimentacao m
WHERE m.Empresa_Mov = ?
  AND m.Data_Mov >= ? AND m.Data_Mov < ?
  AND ({CFOP_FILTER} OR {BONUS_IN_CFOP_FILTER})
GROUP BY CAST(m.Data_Mov AS date)
ORDER BY mov_day
""".strip()

DISTINCT_CUSTOMERS_SQL = f"""
SELECT COUNT(*) AS customers
FROM (
    SELECT v.[Cod Cliente]
    FROM Externo01.Vendas v
    WHERE {SALES_FILTER}
      AND v.[Data] >= ? AND v.[Data] < ?
    GROUP BY v.[Cod Cliente]
    HAVING SUM({NET_VALUE}) > 0
) c
""".strip()


def _customers_by_bucket_sql(bucket_expr: str) -> str:
    return f"""
SELECT t.bucket, COUNT(*) AS customers
FROM (
    SELECT {bucket_expr} AS bucket, v.[Cod Cliente] AS customer
    FROM Externo01.Vendas v
    WHERE {SALES_FILTER}
      AND v.[Data] >= ? AND v.[Data] < ?
    GROUP BY {bucket_expr}, v.[Cod Cliente]
    HAVING SUM({NET_VALUE}) > 0
) t
GROUP BY t.bucket
ORDER BY t.bucket
""".strip()


CUSTOMERS_BY_DAY_SQL = _customers_by_bucket_sql(DAY_BUCKET)
CUSTOMERS_BY_MONTH_SQL = _customers_by_bucket_sql(MONTH_BUCKET)


def _ranking_sql(key_expr: str, name_expr: str) -> str:
    return f"""
SELECT {key_expr} AS rank_key,
       MAX({name_expr}) AS rank_name,
       SUM({NET_VALUE}) AS revenue,
       COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Numero Nota] END) AS orders
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Data] >= ? AND v.[Data] < ?
GROUP BY {key_expr}
HAVING SUM({NET_VALUE}) > 0
ORDER BY SUM({NET_VALUE}) DESC
""".strip()


# Nome CURTO do vendedor (`Vendas.[Vendedor]` = `Vendedores.nomemapa_vnd`), sem espaços à direita.
SELLER_RANKING_SQL = _ranking_sql("v.[Cod Vendedor]", "ISNULL(RTRIM(v.[Vendedor]), '" + UNKNOWN_LABEL + "')")
SUPPLIER_RANKING_SQL = _ranking_sql("ISNULL(v.[Fornecedor], '" + UNKNOWN_LABEL + "')", "ISNULL(v.[Fornecedor], '" + UNKNOWN_LABEL + "')")

CITIES_SQL = f"""
SELECT ISNULL(v.[Cidade], '{UNKNOWN_LABEL}') AS city,
       ISNULL(v.[UF], '') AS uf,
       SUM({NET_VALUE}) AS revenue,
       COUNT(DISTINCT CASE WHEN v.[Valor Venda] > 0 THEN v.[Numero Nota] END) AS orders
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Data] >= ? AND v.[Data] < ?
GROUP BY ISNULL(v.[Cidade], '{UNKNOWN_LABEL}'), ISNULL(v.[UF], '')
HAVING SUM({NET_VALUE}) > 0
ORDER BY SUM({NET_VALUE}) DESC
""".strip()


def _abc_sql(code_expr: str, name_expr: str, extra_expr: Optional[str] = None) -> str:
    extra = f",\n       MAX({extra_expr}) AS item_supplier" if extra_expr else ""
    return f"""
SELECT {code_expr} AS item_code,
       MAX({name_expr}) AS item_name,
       SUM({NET_VALUE}) AS revenue{extra}
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Data] >= ? AND v.[Data] < ?
GROUP BY {code_expr}
HAVING SUM({NET_VALUE}) > 0
ORDER BY SUM({NET_VALUE}) DESC
""".strip()


ABC_PRODUCTS_SQL = _abc_sql(
    "v.[Cod Produto]",
    "ISNULL(v.[Produto], '" + UNKNOWN_LABEL + "')",
    "ISNULL(v.[Fornecedor], '" + UNKNOWN_LABEL + "')",
)
ABC_CUSTOMERS_SQL = _abc_sql("v.[Cod Cliente]", "ISNULL(v.[Cliente], '" + UNKNOWN_LABEL + "')")

ERP_GOALS_SQL = """
SELECT g.Mesano_Met AS goal_month, SUM(CAST(g.valor_Met AS DECIMAL(18,2))) AS goal_value
FROM dbo.MetaMes g
WHERE g.Empresa_met = ?
  AND g.Mesano_Met >= ? AND g.Mesano_Met < ?
GROUP BY g.Mesano_Met
ORDER BY g.Mesano_Met
""".strip()

ERP_SELLER_GOALS_SQL = """
SELECT UPPER(LTRIM(RTRIM(CAST(g.Vendedor_Met AS VARCHAR(50))))) AS seller_code,
       g.Mesano_Met AS goal_month,
       SUM(CAST(g.valor_Met AS DECIMAL(18,2))) AS goal_value
FROM dbo.MetaMes g
WHERE g.Empresa_met = ?
  AND g.Mesano_Met >= ? AND g.Mesano_Met < ?
GROUP BY UPPER(LTRIM(RTRIM(CAST(g.Vendedor_Met AS VARCHAR(50))))), g.Mesano_Met
""".strip()

ORDERS_BY_STATUS_SQL = f"""
SELECT c.Status_CabPed AS status, COUNT(*) AS orders, SUM(CAST(c.Total_CabPed AS DECIMAL(18,2))) AS total
FROM dbo.CabPedidos c
WHERE c.Empresa_CabPed = ?
  AND c.Data_CabPed >= ? AND c.Data_CabPed < ?
  AND {SALE_OPERATION_FILTER}
GROUP BY c.Status_CabPed
""".strip()

ORDERS_BY_HOUR_SQL = f"""
SELECT DATEPART(hour, ISNULL(c.Fim_CabPed, c.Data_CabPed)) AS order_hour,
       COUNT(*) AS orders,
       SUM(CAST(c.Total_CabPed AS DECIMAL(18,2))) AS total
FROM dbo.CabPedidos c
WHERE c.Empresa_CabPed = ?
  AND c.Data_CabPed >= ? AND c.Data_CabPed < ?
  AND {STATUS_FILTER}
  AND {SALE_OPERATION_FILTER}
GROUP BY DATEPART(hour, ISNULL(c.Fim_CabPed, c.Data_CabPed))
ORDER BY order_hour
""".strip()

_ORDER_ITEMS_FROM = """
FROM dbo.CabPedidos c
INNER JOIN dbo.ItensPedido i
        ON i.Empresa_Iped = c.Empresa_CabPed AND i.Numero_IPed = c.ID_CabPed
LEFT JOIN dbo.Produtos p
       ON p.Empresa_Pro = i.Empresa_Iped AND p.Id_Pro = i.Produto_IPed
"""
# Produto fora do cadastro cai no preço praticado (sem desconto) e custo 0, evitando perder o item da composição.
_ORDER_GROSS = "CAST(i.Quantidade_IPed AS FLOAT) * ISNULL(CAST(p.pcvenda_pro AS FLOAT), CAST(i.Preco_IPed AS FLOAT))"
_ORDER_NET = "CAST(i.Quantidade_IPed AS FLOAT) * CAST(i.Preco_IPed AS FLOAT)"
_ORDER_COST = "CAST(i.Quantidade_IPed AS FLOAT) * ISNULL(CAST(p.CustoMedio_Pro AS FLOAT), 0)"
_ORDER_PROMO = f"SUM(CASE WHEN i.Promocao_IPed > 0 THEN {_ORDER_NET} ELSE 0 END)"

ORDER_COMPOSITION_SQL = f"""
SELECT c.Status_CabPed AS status,
       SUM({_ORDER_GROSS}) AS gross,
       SUM({_ORDER_NET}) AS net,
       SUM({_ORDER_COST}) AS estimated_cost,
       {_ORDER_PROMO} AS promo
{_ORDER_ITEMS_FROM}
WHERE c.Empresa_CabPed = ?
  AND c.Data_CabPed >= ? AND c.Data_CabPed < ?
  AND {STATUS_FILTER}
  AND {SALE_OPERATION_FILTER}
GROUP BY c.Status_CabPed
""".strip()

# Nome curto (`nomemapa_vnd`); se vazio cai no nome completo e, por fim, em "NAO INFORMADO".
SELLER_SHORT_NAME = f"COALESCE(NULLIF(RTRIM(s.nomemapa_vnd), ''), RTRIM(s.nome_Vnd), '{UNKNOWN_LABEL}')"

SELLER_DISCOUNT_SQL = f"""
SELECT c.Vendedor_CabPed AS seller_id,
       MAX({SELLER_SHORT_NAME}) AS seller,
       SUM({_ORDER_NET}) AS net,
       SUM({_ORDER_GROSS}) AS gross,
       {_ORDER_PROMO} AS promo
{_ORDER_ITEMS_FROM}
LEFT JOIN dbo.Vendedores s
       ON s.Empresa_Vnd = c.Empresa_CabPed AND s.Id_Vnd = c.Vendedor_CabPed
WHERE c.Empresa_CabPed = ?
  AND c.Data_CabPed >= ? AND c.Data_CabPed < ?
  AND {STATUS_FILTER}
  AND {SALE_OPERATION_FILTER}
GROUP BY c.Vendedor_CabPed
""".strip()

INVOICED_MOVEMENTS_SQL = f"""
SELECT SUM(CAST(m.Quantidade_Mov AS FLOAT) * CAST(m.CustoPro_Mov AS FLOAT)) AS cmv,
       SUM(CAST(m.IcmSub_Mov AS FLOAT)) AS icms_st,
       SUM(CAST(m.CustoIcm_Mov AS FLOAT)) AS icms_cost,
       SUM(CASE WHEN m.Promocao_Mov > 0 THEN CAST(m.Valor_Mov AS FLOAT) ELSE 0 END) AS promo,
       SUM(CAST(m.Valor_Mov AS FLOAT)) AS value
FROM dbo.Movimentacao m
WHERE m.Empresa_Mov = ?
  AND m.Data_Mov >= ? AND m.Data_Mov < ?
  AND {CFOP_FILTER}
""".strip()

# --- Snapshot diário (ADR-011 D7): UMA varredura da view no grão (dia, nota, cliente, vendedor, produto) -------------
# Todas as dimensões (clientes, vendedores, fornecedores, cidades, produtos) saem daí; as agregações por intervalo
# são feitas em memória. Só inteiros no resultado (dia como ordinal, receita em centavos): strings fora do GROUP BY
# (a view é cara com nvarchar) e nomes vindos dos dicionários abaixo, que leem as tabelas de cadastro (milissegundos).
SQL_EPOCH_ORDINAL = date(1900, 1, 1).toordinal()  # `DATEDIFF(day, 0, x)` conta dias desde 1900-01-01
GRAIN_DAY = f"(DATEDIFF(day, 0, v.[Data]) + {SQL_EPOCH_ORDINAL})"
SALES_GRAIN_SQL = f"""
SELECT {GRAIN_DAY} AS sale_ordinal,
       v.[Numero Nota] AS invoice_no,
       v.[Cod Cliente] AS customer,
       v.[Cod Vendedor] AS seller,
       v.[Cod Produto] AS product,
       CAST(SUM({NET_VALUE}) * 100 AS BIGINT) AS revenue_cents,
       MAX(CASE WHEN v.[Valor Venda] > 0 THEN 1 ELSE 0 END) AS has_positive
FROM Externo01.Vendas v
WHERE {SALES_FILTER}
  AND v.[Data] >= ? AND v.[Data] < ?
GROUP BY {GRAIN_DAY}, v.[Numero Nota], v.[Cod Cliente], v.[Cod Vendedor], v.[Cod Produto]
""".strip()

# Nomes iguais aos da view (conferido no banco real: 0 divergências em clientes, produtos e fornecedores).
DICT_CUSTOMERS_SQL = f"""
SELECT c.id_cli AS code,
       ISNULL(c.Nome_cli, '{UNKNOWN_LABEL}') AS name,
       ISNULL(c.Cidade_cli, '{UNKNOWN_LABEL}') AS city,
       ISNULL(c.UF_cli, '') AS uf
FROM dbo.Clientes c
WHERE c.Empresa_Cli = ?
""".strip()

# Fornecedor exibido = `Fornecedor.Abrev_For` (mesmo valor da coluna `Vendas.[Fornecedor]`).
DICT_PRODUCTS_SQL = f"""
SELECT p.Id_Pro AS code,
       ISNULL(p.descricao_pro, '{UNKNOWN_LABEL}') AS name,
       ISNULL(f.Abrev_For, '{UNKNOWN_LABEL}') AS supplier
FROM dbo.Produtos p
LEFT JOIN dbo.Fornecedor f
       ON f.Empresa_For = p.Empresa_Pro AND f.ID_for = p.fornec_pro
WHERE p.Empresa_Pro = ?
""".strip()

DICT_SELLERS_SQL = f"""
SELECT s.Id_Vnd AS code, {SELLER_SHORT_NAME} AS name
FROM dbo.Vendedores s
WHERE s.Empresa_Vnd = ?
""".strip()


_PERSON_NAME = "COALESCE(NULLIF(LTRIM(RTRIM({col})), ''), '" + UNKNOWN_LABEL + "')"
_DAY_ORDERS = f"c.Empresa_CabPed = ? AND c.Data_CabPed >= ? AND c.Data_CabPed < ? AND {STATUS_FILTER} AND {SALE_OPERATION_FILTER}"
_EMPLOYEE_JOIN = "INNER JOIN dbo.Funcionarios f ON f.Empresa_Func = c.Empresa_CabPed AND f.ID_Func = c.{col}"


def _employee_block(role: str, column: str) -> str:
    name = _PERSON_NAME.format(col="f.Nome_Func")
    return (
        f"SELECT '{role}' AS role, {name} AS person, COUNT(*) AS orders, SUM(CAST(c.Total_CabPed AS DECIMAL(18,2))) AS total "
        f"FROM dbo.CabPedidos c {_EMPLOYEE_JOIN.format(col=column)} WHERE {_DAY_ORDERS} AND c.{column} > 0 GROUP BY {name}"
    )


_OPERATOR_NAME = _PERSON_NAME.format(col="c.Operador_CabPed")
_SELLER_NAME = f"COALESCE(NULLIF(RTRIM(s.nomemapa_vnd), ''), RTRIM(s.nome_Vnd), '{UNKNOWN_LABEL}')"
# Pedidos do período por pessoa e papel (digitou, vendeu, separou, conferiu, embalou). Só leitura; 5 blocos unidos.
ORDERS_BY_PERSON_SQL = " UNION ALL ".join([
    f"SELECT 'OPERATOR' AS role, UPPER({_OPERATOR_NAME}) AS person, COUNT(*) AS orders, SUM(CAST(c.Total_CabPed AS DECIMAL(18,2))) AS total "
    f"FROM dbo.CabPedidos c WHERE {_DAY_ORDERS} AND LTRIM(RTRIM(ISNULL(c.Operador_CabPed, ''))) <> '' GROUP BY UPPER({_OPERATOR_NAME})",
    f"SELECT 'SELLER' AS role, {_SELLER_NAME} AS person, COUNT(*) AS orders, SUM(CAST(c.Total_CabPed AS DECIMAL(18,2))) AS total "
    f"FROM dbo.CabPedidos c INNER JOIN dbo.Vendedores s ON s.Empresa_Vnd = c.Empresa_CabPed AND s.Id_Vnd = c.Vendedor_CabPed "
    f"WHERE {_DAY_ORDERS} GROUP BY {_SELLER_NAME}",
    _employee_block("SEPARATOR", "Seperador_CabPed"),
    _employee_block("CHECKER", "Conferente_CabPed"),
    _employee_block("PACKER", "Embalador_CabPed"),
])

OPEN_ORDERS_SQL = f"""
SELECT c.ID_CabPed AS number, c.Status_CabPed AS status,
       ISNULL(cl.Nome_cli, '{UNKNOWN_LABEL}') AS customer,
       COALESCE(NULLIF(RTRIM(s.nomemapa_vnd), ''), RTRIM(s.nome_Vnd), '{UNKNOWN_LABEL}') AS seller,
       ISNULL(RTRIM(c.Operador_CabPed), '') AS operator,
       ISNULL(RTRIM(fs.Nome_Func), '') AS separator,
       ISNULL(RTRIM(fc.Nome_Func), '') AS checker,
       ISNULL(RTRIM(fe.Nome_Func), '') AS packer,
       CAST(c.Total_CabPed AS DECIMAL(18,2)) AS total,
       ISNULL(c.Inicio_CabPed, c.Data_CabPed) AS started_at
FROM dbo.CabPedidos c
LEFT JOIN dbo.Clientes cl ON cl.Empresa_Cli = c.Empresa_CabPed AND cl.id_cli = c.Cliente_CabPed
LEFT JOIN dbo.Vendedores s ON s.Empresa_Vnd = c.Empresa_CabPed AND s.Id_Vnd = c.Vendedor_CabPed
LEFT JOIN dbo.Funcionarios fs ON fs.Empresa_Func = c.Empresa_CabPed AND fs.ID_Func = c.Seperador_CabPed
LEFT JOIN dbo.Funcionarios fc ON fc.Empresa_Func = c.Empresa_CabPed AND fc.ID_Func = c.Conferente_CabPed
LEFT JOIN dbo.Funcionarios fe ON fe.Empresa_Func = c.Empresa_CabPed AND fe.ID_Func = c.Embalador_CabPed
WHERE c.Empresa_CabPed = ?
  AND c.Data_CabPed >= ? AND c.Data_CabPed < ?
  AND c.Status_CabPed IN ({", ".join(f"'{st}'" for st in IN_FLOW_STATUSES)})
  AND {SALE_OPERATION_FILTER}
ORDER BY ISNULL(c.Inicio_CabPed, c.Data_CabPed)
""".strip()

ALL_QUERIES: Dict[str, str] = {
    "daily_sales": DAILY_SALES_SQL,
    "daily_cost": DAILY_COST_SQL,
    "distinct_customers": DISTINCT_CUSTOMERS_SQL,
    "customers_by_day": CUSTOMERS_BY_DAY_SQL,
    "customers_by_month": CUSTOMERS_BY_MONTH_SQL,
    "seller_ranking": SELLER_RANKING_SQL,
    "supplier_ranking": SUPPLIER_RANKING_SQL,
    "cities": CITIES_SQL,
    "abc_products": ABC_PRODUCTS_SQL,
    "abc_customers": ABC_CUSTOMERS_SQL,
    "erp_goals": ERP_GOALS_SQL,
    "erp_seller_goals": ERP_SELLER_GOALS_SQL,
    "orders_by_status": ORDERS_BY_STATUS_SQL,
    "orders_by_hour": ORDERS_BY_HOUR_SQL,
    "order_composition": ORDER_COMPOSITION_SQL,
    "seller_discount": SELLER_DISCOUNT_SQL,
    "invoiced_movements": INVOICED_MOVEMENTS_SQL,
    "sales_grain": SALES_GRAIN_SQL,
    "dict_customers": DICT_CUSTOMERS_SQL,
    "dict_products": DICT_PRODUCTS_SQL,
    "dict_sellers": DICT_SELLERS_SQL,
    "open_orders": OPEN_ORDERS_SQL,
    "orders_by_person": ORDERS_BY_PERSON_SQL,
}
GRAIN_BATCH_SIZE = 20_000
CENTS_PER_UNIT = 100


def _day_bounds(start: date, end: date) -> Tuple[date, date]:
    """Intervalo semiaberto [start, end + 1 dia) para colunas datetime."""
    return start, end + timedelta(days=1)


def _as_date(value: object) -> date:
    return value.date() if hasattr(value, "date") and callable(value.date) else value  # type: ignore[return-value]


class DashboardRepository:
    """Executa as consultas agregadas do dashboard; uma conexão curta por consulta (thread-safe)."""

    def _execute(self, name: str, params: Sequence[object], handler: Callable[[Any], Any]) -> Any:
        """Abre uma conexão curta, executa a consulta `name` e entrega o cursor ao `handler` (fetchall ou lotes)."""
        sql = ALL_QUERIES[name]
        if not is_readonly_query(sql):
            raise DatabaseSecurityError("Acesso negado: apenas SELECT estrito é permitido.")
        started = time.monotonic()
        try:
            conn = pyodbc.connect(get_db_connection_string(), timeout=CONNECT_TIMEOUT_SECONDS)
            try:
                conn.timeout = QUERY_TIMEOUT_SECONDS
                cur = conn.cursor()
                cur.execute(sql, tuple(params))
                result = handler(cur)
            finally:
                conn.close()
        except DatabaseSecurityError:
            raise
        except pyodbc.Error as exc:
            sqlstate = str(exc.args[0]) if exc.args else ""
            logger.error("[DASHBOARD_REPO] %s falhou (%s, sqlstate=%s)", name, type(exc).__name__, sqlstate)
            if sqlstate in TIMEOUT_SQLSTATES:
                raise QueryTimeoutError() from None
            raise DatabaseUnavailableError() from None
        except (ValueError, OSError) as exc:
            logger.error("[DASHBOARD_REPO] %s falhou (%s)", name, type(exc).__name__)
            raise DatabaseUnavailableError() from None
        logger.info("[DASHBOARD_REPO] %s concluída em %.0f ms", name, (time.monotonic() - started) * 1000)
        return result

    def _query(self, name: str, params: Sequence[object] = ()) -> List[tuple]:
        return self._execute(name, params, lambda cur: cur.fetchall())

    # ------------------------------------------------------------------ vendas (Externo01.Vendas)
    def daily_sales(self, start: date, end: date) -> List[DailySales]:
        """Faturamento líquido, notas e SKUs por nota, por dia (aditivo: notas não atravessam dias)."""
        rows = self._query("daily_sales", _day_bounds(start, end))
        return [DailySales(_as_date(r[0]), to_float(r[1]), int(r[2] or 0), int(r[3] or 0)) for r in rows]

    def distinct_customers(self, start: date, end: date) -> int:
        """Clientes distintos com faturamento líquido > 0 no intervalo (P-181)."""
        rows = self._query("distinct_customers", _day_bounds(start, end))
        return int(rows[0][0]) if rows else 0

    def customers_by_bucket(self, start: date, end: date, monthly: bool) -> List[BucketCount]:
        name = "customers_by_month" if monthly else "customers_by_day"
        return [BucketCount(_as_date(r[0]), int(r[1])) for r in self._query(name, _day_bounds(start, end))]

    def seller_ranking(self, start: date, end: date) -> List[RankRow]:
        return self._rank_rows("seller_ranking", start, end)

    def supplier_ranking(self, start: date, end: date) -> List[RankRow]:
        return self._rank_rows("supplier_ranking", start, end)

    def _rank_rows(self, name: str, start: date, end: date) -> List[RankRow]:
        rows = self._query(name, _day_bounds(start, end))
        return [RankRow(str(r[0]).strip(), str(r[1]).strip(), to_float(r[2]), int(r[3] or 0)) for r in rows]

    def cities(self, start: date, end: date) -> List[CityRow]:
        rows = self._query("cities", _day_bounds(start, end))
        return [CityRow(str(r[0]).strip(), str(r[1]).strip(), to_float(r[2]), int(r[3] or 0)) for r in rows]

    def abc_products(self, start: date, end: date) -> List[AbcRow]:
        return self._abc_rows("abc_products", start, end)

    def abc_customers(self, start: date, end: date) -> List[AbcRow]:
        return self._abc_rows("abc_customers", start, end)

    def _abc_rows(self, name: str, start: date, end: date) -> List[AbcRow]:
        rows = self._query(name, _day_bounds(start, end))
        return [
            AbcRow(str(r[0]).strip(), str(r[1]).strip(), to_float(r[2]), str(r[3]).strip() if len(r) > 3 and r[3] is not None else None)
            for r in rows
        ]

    # ------------------------------------------------------------------ snapshot diário (carga única em memória)
    def sales_grain(self, start: date, end: date, sink: Callable[[List[GrainRow]], None]) -> int:
        """Entrega ao `sink` lotes do grão (dia, nota, cliente, vendedor, produto) de [start, end]; devolve o nº de linhas.
        Streaming em lotes: o pico de memória é um lote, não o intervalo inteiro."""

        def consume(cur: Any) -> int:
            total = 0
            while True:
                rows = cur.fetchmany(GRAIN_BATCH_SIZE)
                if not rows:
                    return total
                sink(rows)
                total += len(rows)

        return self._execute("sales_grain", _day_bounds(start, end), consume)

    def sales_dictionaries(self) -> SalesDictionaries:
        """Nomes de clientes (com cidade/UF), produtos (com fornecedor) e vendedores (nome curto), lidos dos cadastros."""
        customers = {
            int(r[0]): CustomerInfo(str(r[1]).strip(), str(r[2]).strip(), str(r[3]).strip())
            for r in self._query("dict_customers", (COMPANY_ID,))
        }
        products = {int(r[0]): ProductInfo(str(r[1]).strip(), str(r[2]).strip()) for r in self._query("dict_products", (COMPANY_ID,))}
        sellers = {int(r[0]): str(r[1]).strip() for r in self._query("dict_sellers", (COMPANY_ID,))}
        return SalesDictionaries(customers, products, sellers)

    # ------------------------------------------------------------------ custos e metas do ERP
    def daily_cost(self, start: date, end: date) -> List[DailyCost]:
        """CMV diário (CFOPs de venda) + bonificações recebidas de fornecedores (CFOP 1910/2910, Valor_Mov)."""
        rows = self._query("daily_cost", (COMPANY_ID, *_day_bounds(start, end)))
        return [DailyCost(_as_date(r[0]), to_float(r[1]), to_float(r[2]) if len(r) > 2 else 0.0) for r in rows]

    def erp_goals(self, first_month: date, last_month: date) -> List[ErpGoal]:
        """Soma de `MetaMes` (metas dos vendedores) por mês, referência "meta ERP" (somente leitura)."""
        end_exclusive = (last_month.replace(day=28) + timedelta(days=4)).replace(day=1)
        rows = self._query("erp_goals", (COMPANY_ID, first_month, end_exclusive))
        return [ErpGoal(_as_date(r[0]), to_float(r[1])) for r in rows]

    def erp_seller_goals(self, first_month: date, last_month: date) -> List[SellerGoalRow]:
        """`MetaMes` por vendedor e mês (somente leitura), para a meta individual do ranking de vendedores."""
        end_exclusive = (last_month.replace(day=28) + timedelta(days=4)).replace(day=1)
        rows = self._query("erp_seller_goals", (COMPANY_ID, first_month, end_exclusive))
        return [SellerGoalRow(str(r[0]).strip().upper(), _as_date(r[1]), to_float(r[2])) for r in rows]

    # ------------------------------------------------------------------ Relatório do Dia
    def orders_by_status(self, day: date) -> List[StatusRow]:
        rows = self._query("orders_by_status", (COMPANY_ID, *_day_bounds(day, day)))
        return [StatusRow(str(r[0]).strip(), int(r[1]), to_float(r[2])) for r in rows if r[0] is not None]

    def orders_by_hour(self, day: date) -> List[HourRow]:
        rows = self._query("orders_by_hour", (COMPANY_ID, *_day_bounds(day, day)))
        return [HourRow(int(r[0]), int(r[1]), to_float(r[2])) for r in rows]

    def order_composition(self, day: date) -> List[CompositionRow]:
        rows = self._query("order_composition", (COMPANY_ID, *_day_bounds(day, day)))
        return [CompositionRow(str(r[0]).strip(), to_float(r[1]), to_float(r[2]), to_float(r[3]), to_float(r[4])) for r in rows]

    def seller_discounts(self, day: date) -> List[SellerDiscountRow]:
        rows = self._query("seller_discount", (COMPANY_ID, *_day_bounds(day, day)))
        return [SellerDiscountRow(int(r[0] or 0), str(r[1]).strip(), to_float(r[2]), to_float(r[3]), to_float(r[4])) for r in rows]

    def open_orders(self, day: date) -> List[OpenOrderRow]:
        """Pedidos do dia ainda em fluxo (não faturados), com cliente, vendedor e responsáveis de cada etapa."""
        rows = self._query("open_orders", (COMPANY_ID, *_day_bounds(day, day)))
        return [
            OpenOrderRow(int(r[0]), str(r[1]).strip(), str(r[2]).strip(), str(r[3]).strip(), str(r[4]).strip(),
                         str(r[5]).strip(), str(r[6]).strip(), str(r[7]).strip(), to_float(r[8]), r[9])
            for r in rows
        ]

    def orders_by_person(self, start: date, end: date) -> List[PersonOrdersRow]:
        """Pedidos do intervalo (todas as etapas contadas) por pessoa e papel."""
        params = (COMPANY_ID, *_day_bounds(start, end)) * 5
        return [PersonOrdersRow(str(r[0]), str(r[1]).strip(), int(r[2]), to_float(r[3])) for r in self._query("orders_by_person", params)]

    def invoiced_movements(self, day: date) -> MovementTotals:
        rows = self._query("invoiced_movements", (COMPANY_ID, *_day_bounds(day, day)))
        if not rows:
            return MovementTotals(0.0, 0.0, 0.0, 0.0, 0.0)
        r = rows[0]
        return MovementTotals(to_float(r[0]), to_float(r[1]), to_float(r[2]), to_float(r[3]), to_float(r[4]))


__all__ = ["DashboardRepository", "ALL_QUERIES"]
