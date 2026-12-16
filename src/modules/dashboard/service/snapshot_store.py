"""Ciclo de vida do snapshot diário de vendas (ADR-011 D7): carga preguiçosa, single-flight, TTL e cauda de hoje.

- Snapshot FECHADO: 2025-01-01 até ontem, 6 h de TTL, carregado uma única vez (single-flight) em fatias trimestrais.
  Ao expirar, é recarregado em segundo plano enquanto o antigo continua servindo (a cauda cobre os dias novos).
- CAUDA: dias após o último dia do fechado até hoje, recarregados a cada 60 s (hoje nunca vem do cache de 6 h).
- Aquecimento: `warm_up()` dispara a carga em thread de fundo na primeira requisição, sem bloquear `/today`.
- Intervalos curtos não esperam a carga fria (as consultas SQL atuais respondem em < 1 s); só os longos aguardam.
- Falha de carga: não é cacheada; uma janela de espera evita martelar o banco (as consultas SQL viram fallback).
Sem PII em log: só contagens, durações e datas."""
from __future__ import annotations

from array import array
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from src.core.shared_data import GcsSnapshotStore
from src.modules.dashboard.domain.constants import MIN_DATE
from src.modules.dashboard.domain.exceptions import DashboardDomainError
from src.modules.dashboard.repository.records import (
    CustomerInfo,
    DailySales,
    GrainRow,
    ProductInfo,
    SalesDictionaries,
)
from src.modules.dashboard.service.cache import TTL_CLOSED_PERIOD_SECONDS, TTL_TODAY_SECONDS, SingleFlightCache
from src.modules.dashboard.service.sales_snapshot import DimTable, SalesSnapshot, SnapshotBuilder, SnapshotView

logger = logging.getLogger(__name__)

SNAPSHOT_START = date(MIN_DATE.year, 1, 1)
SNAPSHOT_TTL_SECONDS = TTL_CLOSED_PERIOD_SECONDS
SNAPSHOT_GCS_BLOB = "snapshots/dashboard_grain.json.gz"
SNAPSHOT_GCS_MAX_AGE_SECONDS = 86400.0  # 24 h
SNAPSHOT_FORMAT_VERSION = 1
TAIL_TTL_SECONDS = TTL_TODAY_SECONDS
SLICE_MONTHS = 3  # cada consulta ao grão cobre no máximo um trimestre (~3 s; limite por consulta é 25 s)
MAX_TAIL_DAYS = 10  # o snapshot fechado só serve com a cauda cobrindo até 10 dias novos
SQL_FALLBACK_MAX_DAYS = 62  # carga fria: intervalos até ~2 meses vão direto ao SQL (rápido), sem esperar o snapshot
FAILURE_COOLDOWN_SECONDS = 30
MONTHS_IN_YEAR = 12


def iter_slices(start: date, end: date, months: int = SLICE_MONTHS) -> Iterator[Tuple[date, date]]:
    """Fatias contíguas [início, fim] de `months` meses (alinhadas ao calendário) cobrindo [start, end]."""
    cursor = start
    while cursor <= end:
        index = (cursor.year * MONTHS_IN_YEAR + cursor.month - 1) // months * months + months
        boundary = date(index // MONTHS_IN_YEAR, index % MONTHS_IN_YEAR + 1, 1)
        slice_end = min(end, boundary - timedelta(days=1))
        yield cursor, slice_end
        cursor = slice_end + timedelta(days=1)


def _fetch_slice(repository: Any, start: date, end: date) -> List[GrainRow]:
    rows: List[GrainRow] = []
    repository.sales_grain(start, end, rows.extend)
    return rows


def load_snapshot(repository: Any, start: date, end: date) -> SalesSnapshot:
    """Carrega [start, end]: dicionários primeiro (mapeiam produto->fornecedor e cliente->cidade; leitura de cadastros, ms),
    depois as fatias do grão. A fatia seguinte é buscada em outra thread enquanto a atual é agregada (SQL e Python em
    paralelo); no máximo duas fatias de ~100 mil linhas existem ao mesmo tempo, em ordem cronológica."""
    started = time.monotonic()
    builder = SnapshotBuilder(repository.sales_dictionaries())
    slices = list(iter_slices(start, end))
    rows = 0
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix="dashboard-snapshot-fetch") as fetcher:
        pending = fetcher.submit(_fetch_slice, repository, *slices[0])
        for index in range(len(slices)):
            batch = pending.result()
            if index + 1 < len(slices):
                pending = fetcher.submit(_fetch_slice, repository, *slices[index + 1])
            builder.add_rows(batch)
            builder.close_slice()
            rows += len(batch)
            del batch
    snapshot = builder.build(start, end)
    logger.info(
        "[DASHBOARD_SNAPSHOT] %s..%s: %d linhas do grão -> %d entradas em %.1f s",
        start, end, rows, snapshot.row_count(), time.monotonic() - started,
    )
    return snapshot


def _serialize_dim_table(table: DimTable) -> dict:
    labels: List[Any] = [list(lbl) if isinstance(lbl, tuple) else lbl for lbl in table._labels]
    return {
        "days": list(table.days),
        "keys": list(table.keys),
        "cents": list(table.cents),
        "orders": list(table.orders),
        "labels": labels,
    }


def _deserialize_dim_table(data: dict) -> DimTable:
    table = DimTable()
    table.days = array("i", data.get("days", []))
    table.keys = array("q", data.get("keys", []))
    table.cents = array("q", data.get("cents", []))
    table.orders = array("i", data.get("orders", []))
    raw_labels = data.get("labels", [])
    for lbl in raw_labels:
        normalized = tuple(lbl) if isinstance(lbl, list) else lbl
        table.intern(normalized)
    return table


def serialize_snapshot(snapshot: SalesSnapshot) -> dict:
    """Serializa `SalesSnapshot` para dicionário JSON compacto (salvo como `.json.gz` no GCS L2)."""
    return {
        "v": SNAPSHOT_FORMAT_VERSION,
        "first_day": snapshot.first_day.isoformat(),
        "last_day": snapshot.last_day.isoformat(),
        "daily": [
            [day.isoformat(), ds.revenue, ds.invoices, ds.sku_lines]
            for day, ds in sorted(snapshot.daily.items())
        ],
        "names": {
            "customers": {
                str(k): [v.name, v.city, v.uf] for k, v in snapshot.names.customers.items()
            },
            "products": {
                str(k): [v.name, v.supplier] for k, v in snapshot.names.products.items()
            },
            "sellers": {str(k): v for k, v in snapshot.names.sellers.items()},
        },
        "customers": _serialize_dim_table(snapshot.customers),
        "sellers": _serialize_dim_table(snapshot.sellers),
        "suppliers": _serialize_dim_table(snapshot.suppliers),
        "cities": _serialize_dim_table(snapshot.cities),
        "products": _serialize_dim_table(snapshot.products),
    }


def deserialize_snapshot(payload: dict) -> Optional[SalesSnapshot]:
    """Reconstrói `SalesSnapshot` a partir de dicionário JSON lido do GCS L2."""
    try:
        if int(payload.get("v", 0)) != SNAPSHOT_FORMAT_VERSION:
            return None
        first_day = date.fromisoformat(str(payload["first_day"]))
        last_day = date.fromisoformat(str(payload["last_day"]))
        daily: Dict[date, DailySales] = {}
        for item in payload.get("daily", []):
            d = date.fromisoformat(str(item[0]))
            daily[d] = DailySales(d, float(item[1]), int(item[2]), int(item[3]))
        raw_names = payload.get("names", {})
        names = SalesDictionaries(
            customers={
                int(k): CustomerInfo(str(v[0]), str(v[1]), str(v[2]))
                for k, v in raw_names.get("customers", {}).items()
            },
            products={
                int(k): ProductInfo(str(v[0]), str(v[1]))
                for k, v in raw_names.get("products", {}).items()
            },
            sellers={int(k): str(v) for k, v in raw_names.get("sellers", {}).items()},
        )
        return SalesSnapshot(
            first_day=first_day,
            last_day=last_day,
            daily=daily,
            names=names,
            customers=_deserialize_dim_table(payload.get("customers", {})),
            sellers=_deserialize_dim_table(payload.get("sellers", {})),
            suppliers=_deserialize_dim_table(payload.get("suppliers", {})),
            cities=_deserialize_dim_table(payload.get("cities", {})),
            products=_deserialize_dim_table(payload.get("products", {})),
        )
    except Exception as exc:
        logger.warning("[DASHBOARD_SNAPSHOT] falha ao desserializar snapshot GCS: %s", type(exc).__name__)
        return None


@dataclass
class _Loaded:
    snapshot: SalesSnapshot
    loaded_at: float


class SnapshotStore:
    """Entrega `SnapshotView` por intervalo, ou `None` quando o chamador deve usar o SQL (fallback)."""

    def __init__(
        self,
        repository: Any,
        clock: Callable[[], datetime],
        monotonic: Callable[[], float] = time.monotonic,
        gcs_store: Optional[GcsSnapshotStore] = None,
    ) -> None:
        self._repository = repository
        self._clock = clock
        self._monotonic = monotonic
        self._gcs = gcs_store if gcs_store is not None else GcsSnapshotStore()
        self._entry: Optional[_Loaded] = None
        self._load_lock = threading.Lock()  # single-flight da carga completa
        self._guard = threading.Lock()  # protege `_entry`, `_failed_at` e `_worker`
        self._failed_at: Optional[float] = None
        self._worker: Optional[threading.Thread] = None
        self._tails = SingleFlightCache(clock=monotonic)

    # ------------------------------------------------------------------ API pública
    def view(self, start: date, end: date, *, allow_blocking: bool = True) -> Optional[SnapshotView]:
        """Visão para [start, end] ou `None` (use o SQL): fora da janela, carga fria em intervalo curto/não-bloqueante, falha recente."""
        if start < SNAPSHOT_START:
            return None
        closed = self._closed_for(start, end, allow_blocking=allow_blocking)
        if closed is None:
            return None
        today = self._clock().date()
        if end <= closed.last_day or closed.last_day >= today:
            return SnapshotView(closed)
        tail = self._tail(closed)
        return None if tail is None else SnapshotView(closed, tail)

    def warm_up(self) -> None:
        """Dispara a carga em thread de fundo (idempotente, não bloqueia). Usado na primeira requisição do módulo."""
        with self._guard:
            running = self._worker is not None and self._worker.is_alive()
            if running or self._usable() is not None or self._cooling_down():
                return
            self._worker = threading.Thread(target=self._load_safely, args=(False,), name="dashboard-snapshot", daemon=True)
            self._worker.start()

    def refresh_and_persist(self) -> Optional[SalesSnapshot]:
        """Recarrega do SQL Server e grava o snapshot L2 no GCS de forma síncrona (usado pelo warmup agendado)."""
        with self._load_lock:
            return self._load_locked(prefer_gcs=False, sync_gcs_write=True)

    def wait_for_worker(self, timeout: Optional[float] = None) -> None:
        """Aguarda a thread de aquecimento/recarga (usado em testes e diagnóstico)."""
        worker = self._worker
        if worker is not None:
            worker.join(timeout)

    def clear(self) -> None:
        with self._guard:
            self._entry, self._failed_at = None, None
        self._tails.clear()

    # ------------------------------------------------------------------ snapshot fechado
    def _closed_for(self, start: date, end: date, *, allow_blocking: bool = True) -> Optional[SalesSnapshot]:
        snapshot = self._usable()
        if snapshot is None:
            if not allow_blocking or (end - start).days + 1 <= SQL_FALLBACK_MAX_DAYS:
                self.warm_up()
                return None
            return self._load_blocking()
        self._refresh_if_expired()
        return snapshot

    def _usable(self) -> Optional[SalesSnapshot]:
        entry = self._entry
        if entry is None:
            return None
        gap_days = (self._clock().date() - entry.snapshot.last_day).days
        return entry.snapshot if gap_days <= MAX_TAIL_DAYS + 1 else None

    def _cooling_down(self) -> bool:
        failed_at = self._failed_at
        return failed_at is not None and self._monotonic() - failed_at < FAILURE_COOLDOWN_SECONDS

    def _load_blocking(self) -> Optional[SalesSnapshot]:
        """Carga única (single-flight): quem chega depois aguarda a que está em andamento e reaproveita o resultado."""
        with self._load_lock:
            existing = self._usable()
            if existing is not None:
                return existing
            return self._load_locked(prefer_gcs=True, sync_gcs_write=False)

    def _load_safely(self, force: bool) -> None:
        """Alvo das threads de fundo; `force=True` recarrega mesmo com snapshot utilizável (renovação por TTL)."""
        if not self._load_lock.acquire(blocking=not force):
            return  # já há carga em andamento
        try:
            if force or self._usable() is None:
                self._load_locked(prefer_gcs=not force, sync_gcs_write=False)
        finally:
            self._load_lock.release()

    def _try_load_from_gcs(self) -> Optional[SalesSnapshot]:
        if not self._gcs.is_configured:
            return None
        started = time.monotonic()
        payload = self._gcs.read_json_gz(SNAPSHOT_GCS_BLOB, max_age_seconds=SNAPSHOT_GCS_MAX_AGE_SECONDS)
        if payload is None:
            return None
        snapshot = deserialize_snapshot(payload)
        if snapshot is None:
            return None
        gap_days = (self._clock().date() - snapshot.last_day).days
        if snapshot.first_day > SNAPSHOT_START or gap_days > MAX_TAIL_DAYS + 1:
            return None
        logger.info(
            "[DASHBOARD_SNAPSHOT] carregado do GCS L2 (%s..%s, %d entradas) em %.2f s",
            snapshot.first_day, snapshot.last_day, snapshot.row_count(), time.monotonic() - started,
        )
        return snapshot

    def _persist_to_gcs(self, snapshot: SalesSnapshot, *, sync: bool) -> None:
        if not self._gcs.is_configured:
            return
        payload = serialize_snapshot(snapshot)
        if sync:
            self._gcs.write_json_gz(SNAPSHOT_GCS_BLOB, payload)
            return
        threading.Thread(
            target=self._gcs.write_json_gz,
            args=(SNAPSHOT_GCS_BLOB, payload),
            name="dashboard-snapshot-gcs-write",
            daemon=True,
        ).start()

    def _load_locked(self, *, prefer_gcs: bool = True, sync_gcs_write: bool = False) -> Optional[SalesSnapshot]:
        """Executa a carga com `_load_lock` já adquirido; tenta GCS L2 antes do SQL Server e grava no GCS após carga SQL."""
        if self._cooling_down():
            return None
        if prefer_gcs:
            gcs_snapshot = self._try_load_from_gcs()
            if gcs_snapshot is not None:
                with self._guard:
                    self._entry, self._failed_at = _Loaded(gcs_snapshot, self._monotonic()), None
                return gcs_snapshot

        end = self._clock().date() - timedelta(days=1)
        try:
            snapshot = load_snapshot(self._repository, SNAPSHOT_START, end)
        except DashboardDomainError as exc:
            logger.warning("[DASHBOARD_SNAPSHOT] carga falhou (%s); usando consultas SQL", exc.code)
            with self._guard:
                self._failed_at = self._monotonic()
            return None
        with self._guard:
            self._entry, self._failed_at = _Loaded(snapshot, self._monotonic()), None
        self._persist_to_gcs(snapshot, sync=sync_gcs_write)
        return snapshot

    def _refresh_if_expired(self) -> None:
        entry = self._entry
        if entry is None or self._monotonic() - entry.loaded_at < SNAPSHOT_TTL_SECONDS or self._cooling_down():
            return
        with self._guard:
            if self._worker is not None and self._worker.is_alive():
                return
            self._worker = threading.Thread(target=self._load_safely, args=(True,), name="dashboard-snapshot", daemon=True)
            self._worker.start()

    # ------------------------------------------------------------------ cauda (dias após o fechado até hoje)
    def _tail(self, closed: SalesSnapshot) -> Optional[SalesSnapshot]:
        today = self._clock().date()
        first = closed.last_day + timedelta(days=1)
        try:
            tail, _ = self._tails.get_or_load(
                (first, today), TAIL_TTL_SECONDS, lambda: load_snapshot(self._repository, first, today)
            )
        except DashboardDomainError as exc:
            logger.warning("[DASHBOARD_SNAPSHOT] cauda do dia falhou (%s); usando consultas SQL", exc.code)
            return None
        return tail


__all__ = ["SnapshotStore", "load_snapshot", "iter_slices", "SNAPSHOT_START"]
