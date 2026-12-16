"""
Módulo de Acesso ao Banco de Dados SQL Server da Fitoherb (P-022).
Core Database Client com minimização de dados LGPD e travas estritas de segurança.
"""
import os
import queue
import re
import threading
import time
import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import numpy as np
import pandas as pd
import pyodbc
from dotenv import load_dotenv

# Carrega .env da raiz do repositório
_env_path = Path(__file__).resolve().parent.parent.parent / ".env"
if _env_path.exists():
    load_dotenv(_env_path)
else:
    load_dotenv()

logger = logging.getLogger(__name__)

DEFAULT_POOL_MAX_SIZE = 10
DEFAULT_POOL_MAX_AGE_SECONDS = 900.0  # 15 min
DEFAULT_POOL_HEALTH_IDLE_SECONDS = 60.0  # checa SELECT 1 se ociosa > 60s


class _PoolSlot:
    __slots__ = ("raw", "created_at", "last_used_at")

    def __init__(self, raw: Any, now: float) -> None:
        self.raw = raw
        self.created_at = now
        self.last_used_at = now


class PooledConnection:
    """
    Wrapper leve sobre `pyodbc.Connection` cuja chamada `.close()` devolve a conexão ao pool
    em vez de encerrar o socket TCP/ODBC. Mantém compatibilidade transparente com `pyodbc`.
    """

    def __init__(self, slot: _PoolSlot, pool: "_PyodbcConnectionPool") -> None:
        self._slot = slot
        self._pool = pool
        self._closed = False
        self._broken = False

    def mark_broken(self) -> None:
        self._broken = True

    def cursor(self, *args: Any, **kwargs: Any) -> Any:
        try:
            return self._slot.raw.cursor(*args, **kwargs)
        except Exception:
            self._broken = True
            raise

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._pool.release(self._slot, broken=self._broken)

    def __enter__(self) -> "PooledConnection":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is not None:
            self._broken = True
        self.close()

    def __getattr__(self, name: str) -> Any:
        return getattr(self._slot.raw, name)


class _PyodbcConnectionPool:
    """Pool thread-safe de conexões `pyodbc` baseado em `queue.Queue` com reciclagem por idade."""

    def __init__(
        self,
        conn_str: str,
        connect_fn: Any,
        *,
        max_size: int = DEFAULT_POOL_MAX_SIZE,
        max_age_seconds: float = DEFAULT_POOL_MAX_AGE_SECONDS,
        health_idle_seconds: float = DEFAULT_POOL_HEALTH_IDLE_SECONDS,
    ) -> None:
        self._conn_str = conn_str
        self._connect_fn = connect_fn
        self._max_size = max(1, int(max_size))
        self._max_age_seconds = float(max_age_seconds)
        self._health_idle_seconds = float(health_idle_seconds)
        self._idle: "queue.LifoQueue[_PoolSlot]" = queue.LifoQueue(maxsize=self._max_size)

    @staticmethod
    def _safe_close_raw(raw: Any) -> None:
        try:
            raw.close()
        except Exception:
            pass

    def _is_healthy(self, slot: _PoolSlot, now: float) -> bool:
        if (now - slot.created_at) >= self._max_age_seconds:
            return False
        if (now - slot.last_used_at) < self._health_idle_seconds:
            return True
        try:
            cur = slot.raw.cursor()
            cur.execute("SELECT 1")
            cur.fetchone()
            return True
        except Exception:
            return False

    def acquire(self, timeout: int = 30) -> PooledConnection:
        now = time.monotonic()
        while True:
            try:
                slot = self._idle.get_nowait()
            except queue.Empty:
                break
            if self._is_healthy(slot, now):
                slot.last_used_at = now
                return PooledConnection(slot, self)
            self._safe_close_raw(slot.raw)

        raw = self._connect_fn(self._conn_str, timeout=timeout)
        return PooledConnection(_PoolSlot(raw, time.monotonic()), self)

    def release(self, slot: _PoolSlot, *, broken: bool = False) -> None:
        now = time.monotonic()
        if broken or (now - slot.created_at) >= self._max_age_seconds:
            self._safe_close_raw(slot.raw)
            return
        slot.last_used_at = now
        try:
            self._idle.put_nowait(slot)
        except queue.Full:
            self._safe_close_raw(slot.raw)

    def close_all(self) -> None:
        while True:
            try:
                slot = self._idle.get_nowait()
            except queue.Empty:
                break
            self._safe_close_raw(slot.raw)


_POOLS_LOCK = threading.Lock()
_POOLS: Dict[Tuple[str, int], _PyodbcConnectionPool] = {}


def get_db_connection(timeout: int = 30, conn_str: Optional[str] = None) -> PooledConnection:
    """
    Obtém uma conexão do pool thread-safe `pyodbc` (reciclagem 15 min, max_size=10).
    A chave do pool inclui `id(pyodbc.connect)` para manter 100% de compatibilidade com mocks de testes.
    """
    resolved_conn_str = conn_str or get_db_connection_string()
    connect_fn = pyodbc.connect
    pool_key = (resolved_conn_str, id(connect_fn))

    with _POOLS_LOCK:
        pool = _POOLS.get(pool_key)
        if pool is None:
            max_size = int(os.getenv("DB_POOL_MAX_SIZE", str(DEFAULT_POOL_MAX_SIZE)))
            max_age = float(os.getenv("DB_POOL_MAX_AGE_SECONDS", str(DEFAULT_POOL_MAX_AGE_SECONDS)))
            pool = _PyodbcConnectionPool(
                resolved_conn_str,
                connect_fn,
                max_size=max_size,
                max_age_seconds=max_age,
            )
            _POOLS[pool_key] = pool

    return pool.acquire(timeout=timeout)


def close_db_pool() -> None:
    """Encerra e limpa todas as conexões ociosas dos pools (shutdown ou testes)."""
    with _POOLS_LOCK:
        pools = list(_POOLS.values())
        _POOLS.clear()
    for pool in pools:
        pool.close_all()


class DatabaseSecurityError(PermissionError):
    """Exceção levantada quando uma tentativa de query não-SELECT ou perigosa é detectada."""
    pass


# Expressão regular para vetar qualquer comando DML/DDL de modificação
_FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|EXEC|EXECUTE|GRANT|REVOKE|MERGE)\b",
    re.IGNORECASE
)


def is_readonly_query(sql: str) -> bool:
    """
    Valida rigorosamente se uma query SQL é estritamente de leitura (SELECT).
    Bloqueia múltiplos comandos concatenados por ponto-e-vírgula e comandos de escrita (P-022).
    """
    clean_sql = sql.strip()
    
    # 1. Proibição de ponto-e-vírgula para impedir stacked queries (SQL Injection)
    # Permite apenas ponto e vírgula se for o caractere final isolado
    sql_without_trailing_semi = clean_sql.rstrip(";")
    if ";" in sql_without_trailing_semi:
        return False

    # 2. Deve iniciar obrigatoriamente com SELECT
    if not clean_sql.upper().startswith("SELECT"):
        return False

    # 3. Não pode conter nenhuma palavra-chave proibida de modificação
    if _FORBIDDEN_SQL_PATTERN.search(sql_without_trailing_semi):
        return False

    return True


def get_db_connection_string() -> str:
    """
    Retorna a string de conexão ODBC com os parâmetros definidos nas variáveis de ambiente.
    Lança ValueError caso as variáveis obrigatórias não estejam definidas.
    """
    host = os.getenv("DB_HOST")
    port = os.getenv("DB_PORT", "1433")
    dbname = os.getenv("DB_NAME")
    user = os.getenv("DB_USER")
    pwd = os.getenv("DB_PASSWORD")
    driver = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")

    missing = [var for var, val in [("DB_HOST", host), ("DB_NAME", dbname), ("DB_USER", user), ("DB_PASSWORD", pwd)] if not val]
    if missing:
        raise ValueError(f"Variáveis de ambiente do banco de dados não configuradas: {', '.join(missing)}")

    return (
        f"DRIVER={{{driver}}};"
        f"SERVER={host},{port};"
        f"DATABASE={dbname};"
        f"UID={user};"
        f"PWD={pwd};"
        f"Encrypt=no;"
        f"TrustServerCertificate=yes;"
    )


def test_db_connection() -> Dict[str, Any]:
    """
    Testa a conectividade com o banco de dados SQL Server executando um SELECT 1.
    """
    conn_str = get_db_connection_string()
    t0 = time.time()
    try:
        timeout_sec = int(os.getenv("DB_TIMEOUT", "3"))
        conn = pyodbc.connect(conn_str, timeout=timeout_sec)
        cursor = conn.cursor()
        cursor.execute("SELECT 1")
        cursor.fetchone()
        latency = round((time.time() - t0) * 1000, 2)
        conn.close()
        return {
            "connected": True,
            "latencyMs": latency,
            "message": "Conexão com SQL Server estabelecida com sucesso."
        }
    except Exception as e:
        return {
            "connected": False,
            "latencyMs": round((time.time() - t0) * 1000, 2),
            "message": f"Falha de conexão com SQL Server: {str(e)}"
        }


def fetch_sales_from_database(
    limit: Optional[int] = None,
    custom_query: Optional[str] = None
) -> pd.DataFrame:
    """
    Extrai as vendas da view Externo01.Vendas aplicando estrita minimização de dados LGPD (P-022).
    Apenas colunas analíticas e registros onde [Operação] = 'VENDA' são retornados.
    """
    if custom_query:
        if not is_readonly_query(custom_query):
            raise DatabaseSecurityError(
                "Acesso negado: Apenas queries SELECT estritas são autorizadas no banco de dados corporativo."
            )
        sql = custom_query
    else:
        top_clause = f"TOP {limit} " if limit else ""
        sql = f"""
        SELECT {top_clause}
            [Data],
            [Pedido],
            [Cod Cliente],
            [UF],
            [Operação],
            [Cod Produto],
            [Cod Promocao],
            [Valor Venda],
            [Qtd Venda]
        FROM Externo01.Vendas
        WHERE [Operação] = 'VENDA'
        """

    conn_str = get_db_connection_string()
    logger.info("Executando SELECT no banco de dados SQL Server...")
    t0 = time.time()

    conn = get_db_connection(timeout=30, conn_str=conn_str)
    try:
        cursor = conn.cursor()
        cursor.execute(sql)
        cols = [col[0] for col in cursor.description]
        rows = cursor.fetchall()
        
        # Converte para DataFrame preservando tipos
        df = pd.DataFrame.from_records(rows, columns=cols)
        elapsed = time.time() - t0
        logger.info(f"Extração concluída: {len(df)} vendas recuperadas do SQL Server em {elapsed:.2f}s.")
        return df
    except Exception:
        conn.mark_broken()
        raise
    finally:
        conn.close()


ACTIVE_CATALOG_LOOKBACK_DAYS = 90  # Padrão global: desconsiderar itens sem vendas nos últimos 90 dias

# Filtro canônico de catálogo ativo compartilhado entre módulos (Pricing, Inventory, Analytics, Sales Trend)
ACTIVE_CATALOG_FILTER_SQL = f"""
FROM Externo01.Produto p
INNER JOIN dbo.Produtos dp ON dp.[Id_Pro] = p.[Codigo]
WHERE p.[Pc.Venda] > 0
  AND dp.[inativo_pro] = 0
  AND EXISTS (
      SELECT 1
      FROM Externo01.Vendas v
      WHERE v.[Cod Produto] = p.[Codigo]
        AND v.[Operação] = 'VENDA'
        AND v.[Qtd Venda] > 0
        AND v.[Data] >= DATEADD(day, -{ACTIVE_CATALOG_LOOKBACK_DAYS}, (SELECT MAX([Data]) FROM Externo01.Vendas))
  )
""".strip()


def fetch_products_from_database(
    limit: Optional[int] = None,
    custom_query: Optional[str] = None
) -> pd.DataFrame:
    """
    Extrai a lista oficial de produtos ativos da view Externo01.Produto (P-022):
    preço válido ([Pc.Venda] > 0), ativo no cadastro (dp.[inativo_pro] = 0) e ao menos
    1 venda registrada nos últimos 90 dias.
    """
    if custom_query:
        if not is_readonly_query(custom_query):
            raise DatabaseSecurityError(
                "Acesso negado: Apenas queries SELECT estritas são autorizadas no banco de dados corporativo."
            )
        sql = custom_query
    else:
        top_clause = f"TOP {limit} " if limit else ""
        sql = f"""
        SELECT {top_clause}
            p.[Codigo],
            p.[Descricao],
            p.[EAN],
            p.[Fornecedor],
            p.[Tipo],
            p.[Estoque],
            p.[Pc.Ultimo Custo],
            p.[Pc.Venda]
        {ACTIVE_CATALOG_FILTER_SQL}
        """

    conn_str = get_db_connection_string()
    logger.info("Executando SELECT de produtos no banco de dados SQL Server...")
    t0 = time.time()

    conn = get_db_connection(timeout=30, conn_str=conn_str)
    try:
        cursor = conn.cursor()
        cursor.execute(sql)
        cols = [col[0] for col in cursor.description]
        rows = cursor.fetchall()
        
        df = pd.DataFrame.from_records(rows, columns=cols)
        elapsed = time.time() - t0
        logger.info(f"Extração concluída: {len(df)} produtos recuperados do SQL Server em {elapsed:.2f}s.")
        return df
    except Exception:
        conn.mark_broken()
        raise
    finally:
        conn.close()


def fetch_sales_velocity_from_database(window_days: int = 60) -> pd.DataFrame:
    """
    Extrai a velocidade de vendas (VMD), desvio padrão da demanda, volume faturado e receita
    agregados diretamente no SQL Server (P-041/P-022/P-053.6) para máxima performance e baixo consumo de memória.
    VMD em precisão integral (DA-02); arredondar só na exibição.
    """
    days = max(1, min(int(window_days), 365))
    sql = f"""
    SELECT 
        [Cod Produto] AS sku, 
        SUM(DayQty) AS sum_qty, 
        SUM(DayVal) AS total_revenue, 
        SUM(CAST(DayQty AS FLOAT) * CAST(DayQty AS FLOAT)) AS sum_sq, 
        COUNT(*) AS days_with_sales 
    FROM (
        SELECT 
            [Cod Produto], 
            CAST([Data] AS DATE) AS SaleDate, 
            SUM([Qtd Venda]) AS DayQty, 
            SUM([Valor Venda]) AS DayVal 
        FROM Externo01.Vendas 
        WHERE [Operação] = 'VENDA' 
          AND [Data] >= DATEADD(day, -{days}, GETDATE()) 
        GROUP BY [Cod Produto], CAST([Data] AS DATE)
    ) AS DailySales 
    GROUP BY [Cod Produto]
    """
    if not is_readonly_query(sql):
        raise DatabaseSecurityError("Query de agregação de vendas inválida.")

    conn_str = get_db_connection_string()
    logger.info(f"Executando agregação de velocidade de vendas no SQL Server ({days} dias)...")
    t0 = time.time()
    conn = get_db_connection(timeout=30, conn_str=conn_str)
    try:
        cursor = conn.cursor()
        cursor.execute(sql)
        rows = cursor.fetchall()
        df = pd.DataFrame.from_records(
            rows, 
            columns=['sku', 'sum_qty', 'total_revenue', 'sum_sq', 'days_with_sales']
        )
        if df.empty:
            return pd.DataFrame(columns=["vmd", "std_demand", "total_sold_qty", "total_revenue"])

        df['sku'] = df['sku'].astype(np.int64)
        df.set_index('sku', inplace=True)
        
        n_days = float(days)
        vmd_series = df['sum_qty'] / n_days
        if n_days > 1:
            variance = (df['sum_sq'] - (n_days * (vmd_series ** 2))) / (n_days - 1)
            variance = variance.clip(lower=0.0)
            std_series = np.sqrt(variance)
        else:
            std_series = pd.Series(0.0, index=df.index)

        result_df = pd.DataFrame({
            "vmd": vmd_series,
            "std_demand": std_series.round(4),
            "total_sold_qty": df['sum_qty'].astype(float).round(2),
            "total_revenue": df['total_revenue'].astype(float).round(2),
        }, index=df.index)
        result_df.index.name = "sku"
        elapsed = time.time() - t0
        logger.info(f"Velocidade calculada no SQL Server: {len(result_df)} SKUs ativos em {elapsed:.2f}s.")
        return result_df
    except Exception:
        conn.mark_broken()
        raise
    finally:
        conn.close()
