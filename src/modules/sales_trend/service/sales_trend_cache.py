"""
Gerenciamento de cache em memória por snapshot com voo único e TTL (P-083, ADR-003 DA-04).
Garante que requisições concorrentes aguardem a carga em andamento sem duplicar o consumo de memória.
"""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import logging
import threading
from typing import Dict, Mapping, Optional, Set

from src.modules.sales_trend.domain.sales_trend import (
    CACHE_TTL_HOURS,
    MIN_RELOAD_INTERVAL_MINUTES,
    MonthlySales,
    TrendCatalogEntry,
)
from src.modules.sales_trend.domain.search_text import normalize_text
from src.modules.sales_trend.domain.suppliers import SupplierGroup, build_supplier_index
from src.modules.sales_trend.repository.errors import (
    TrendDataSourceError,
    TrendInfrastructureException,
)
from src.modules.sales_trend.repository.sales_trend_repository import (
    fetch_active_catalog,
    fetch_monthly_net_sales,
)

logger = logging.getLogger(__name__)

BUSINESS_UTC_OFFSET_HOURS: int = -3


class ReloadTooSoonError(TrendInfrastructureException):
    """TND-005: Recarga solicitada em intervalo inferior ao mínimo permitido (429)."""

    def __init__(self):
        super().__init__(
            code="TND-005",
            message="Recarga solicitada recentemente. Aguarde 15 minutos entre recargas.",
        )


@dataclass(frozen=True)
class SalesTrendSnapshot:
    """Snapshot imutável e autocontido em memória da Tendência de Vendas."""
    reference_date: date
    last_covered_day: date
    loaded_at: datetime
    monthly_sales: MonthlySales
    catalog: Mapping[int, TrendCatalogEntry]
    supplier_index: Mapping[str, SupplierGroup]
    counts: Dict[str, int]


# Estado global do cache
_SNAPSHOT: Optional[SalesTrendSnapshot] = None
_LAST_LOADED_AT: Optional[datetime] = None
_CACHE_LOCK = threading.Lock()
_IS_LOADING: bool = False
_LOAD_DURATION_MS: int = 0


def _utc_now() -> datetime:
    """Retorna o timestamp UTC atual (ponto de injeção para testes)."""
    return datetime.now(timezone.utc)


def business_date(moment: datetime) -> date:
    """Converte momento UTC para a data comercial da Fitoherb (UTC-3)."""
    local_moment = moment + timedelta(hours=BUSINESS_UTC_OFFSET_HOURS)
    return local_moment.date()


def reset_cache() -> None:
    """Reseta o snapshot em memória (usado para isolamento em testes)."""
    global _SNAPSHOT, _LAST_LOADED_AT, _IS_LOADING, _LOAD_DURATION_MS
    with _CACHE_LOCK:
        _SNAPSHOT = None
        _LAST_LOADED_AT = None
        _IS_LOADING = False
        _LOAD_DURATION_MS = 0


def peek_snapshot() -> Optional[SalesTrendSnapshot]:
    """Retorna o snapshot atual sem disparar lock nem carga (leitura não bloqueante para health)."""
    return _SNAPSHOT


def get_cache_status() -> str:
    """Retorna o status do cache: FRIO, CARREGANDO, QUENTE, EXPIRADO."""
    if _IS_LOADING:
        return "CARREGANDO"
    if _SNAPSHOT is None:
        return "FRIO"
    now = _utc_now()
    if now - _SNAPSHOT.loaded_at >= timedelta(hours=CACHE_TTL_HOURS):
        return "EXPIRADO"
    return "QUENTE"


_ORIGINAL_FETCH_ACTIVE_CATALOG = fetch_active_catalog


def _load_active_catalog(force_refresh: bool = False) -> Dict[int, TrendCatalogEntry]:
    """
    Carrega o catálogo ativo reutilizando `src.core.shared_data.get_shared_active_catalog`
    quando disponível, com fallback seguro para `fetch_active_catalog` (preservando mocks em testes).
    """
    if fetch_active_catalog is _ORIGINAL_FETCH_ACTIVE_CATALOG:
        try:
            from src.core.shared_data import get_shared_active_catalog  # type: ignore[import-not-found]
        except ImportError:
            pass
        else:
            shared_df = get_shared_active_catalog(force_refresh=force_refresh)
            if shared_df is not None and hasattr(shared_df, "columns") and "Codigo" in shared_df.columns:
                catalog: Dict[int, TrendCatalogEntry] = {}
                codes = shared_df["Codigo"].tolist()
                descs = shared_df["Descricao"].tolist() if "Descricao" in shared_df.columns else [""] * len(codes)
                supps = shared_df["Fornecedor"].tolist() if "Fornecedor" in shared_df.columns else [None] * len(codes)
                for raw_code, raw_desc, raw_supp in zip(codes, descs, supps):
                    codigo = int(raw_code)
                    desc = str(raw_desc) if raw_desc is not None and str(raw_desc) != "nan" else ""
                    fornec = str(raw_supp) if raw_supp is not None and str(raw_supp) != "nan" and str(raw_supp) != "" else None
                    catalog[codigo] = TrendCatalogEntry(
                        codigo=codigo,
                        descricao=desc,
                        fornecedor=fornec,
                        descricao_normalizada=normalize_text(desc),
                    )
                return catalog
    return fetch_active_catalog()


def _filter_monthly_sales_by_active_skus(
    monthly_sales: MonthlySales,
    active_skus: Set[int],
) -> MonthlySales:
    """Garante que apenas SKUs presentes no catálogo ativo permaneçam em `monthly_sales.series`."""
    if not monthly_sales.series:
        return monthly_sales
    if all(sku in active_skus for sku in monthly_sales.series):
        return monthly_sales
    filtered_series = {sku: series for sku, series in monthly_sales.series.items() if sku in active_skus}
    return MonthlySales(
        first_month=monthly_sales.first_month,
        month_count=monthly_sales.month_count,
        series=filtered_series,
        first_sale_date=monthly_sales.first_sale_date,
    )


def _build_snapshot(force_reload: bool = False) -> SalesTrendSnapshot:
    """Executa a carga do catálogo ativo e do agregado no SQL Server em paralelo."""
    start_time = _utc_now()
    ref_date = business_date(start_time)
    last_covered = ref_date - timedelta(days=1)

    # 1 e 2. Carrega catálogo ativo e agregado mensal em paralelo
    with ThreadPoolExecutor(max_workers=2) as executor:
        f_catalog = executor.submit(_load_active_catalog, force_reload)
        f_sales = executor.submit(
            fetch_monthly_net_sales,
            cutoff_date=ref_date,
            active_skus=None,
        )
        catalog = f_catalog.result()
        raw_monthly_sales = f_sales.result()

    active_skus = set(catalog.keys())
    monthly_sales = _filter_monthly_sales_by_active_skus(raw_monthly_sales, active_skus)

    # 3. Monta índice de fornecedores
    supplier_index = build_supplier_index(catalog)

    duration_ms = int((_utc_now() - start_time).total_seconds() * 1000)

    counts = {
        "active_catalog_skus": len(catalog),
        "retained_sales_skus": len(monthly_sales.series),
        "suppliers_count": len(supplier_index),
        "month_count": monthly_sales.month_count,
        "load_duration_ms": duration_ms,
    }

    logger.info(
        "[SALES_TREND_CACHE] Snapshot criado em %d ms: %d SKUs ativos, %d fornecedores",
        duration_ms,
        len(catalog),
        len(supplier_index),
    )

    return SalesTrendSnapshot(
        reference_date=ref_date,
        last_covered_day=last_covered,
        loaded_at=start_time,
        monthly_sales=monthly_sales,
        catalog=catalog,
        supplier_index=supplier_index,
        counts=counts,
    )


def get_snapshot(force_reload: bool = False) -> SalesTrendSnapshot:
    """
    Retorna o snapshot do cache em memória.
    Utiliza double-checked locking para garantir voo único seguro entre threads concorrentes.
    """
    global _SNAPSHOT, _LAST_LOADED_AT, _IS_LOADING, _LOAD_DURATION_MS

    now = _utc_now()

    # Fast-path: se o cache estiver quente e não for recarga forçada, retorna imediatamente
    if not force_reload and _SNAPSHOT is not None:
        if now - _SNAPSHOT.loaded_at < timedelta(hours=CACHE_TTL_HOURS):
            return _SNAPSHOT

    with _CACHE_LOCK:
        now = _utc_now()

        # Verifica rate-limit de 15 minutos em recargas forçadas
        if force_reload and _LAST_LOADED_AT is not None:
            if now - _LAST_LOADED_AT < timedelta(minutes=MIN_RELOAD_INTERVAL_MINUTES):
                raise ReloadTooSoonError()

        # Double-check após adquirir o lock
        if not force_reload and _SNAPSHOT is not None:
            if now - _SNAPSHOT.loaded_at < timedelta(hours=CACHE_TTL_HOURS):
                return _SNAPSHOT

        _IS_LOADING = True
        try:
            new_snapshot = _build_snapshot(force_reload=force_reload)
            _SNAPSHOT = new_snapshot
            _LAST_LOADED_AT = now
            _LOAD_DURATION_MS = new_snapshot.counts["load_duration_ms"]
            return _SNAPSHOT
        finally:
            _IS_LOADING = False
