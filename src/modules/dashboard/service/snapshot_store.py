"""Ciclo de vida do snapshot diário de vendas (ADR-011 D7): carga preguiçosa, single-flight, TTL e cauda de hoje.

- Snapshot FECHADO: 2025-01-01 até ontem, 6 h de TTL, carregado uma única vez (single-flight) em fatias trimestrais.
  Ao expirar, é recarregado em segundo plano enquanto o antigo continua servindo (a cauda cobre os dias novos).
- CAUDA: dias após o último dia do fechado até hoje, recarregados a cada 60 s (hoje nunca vem do cache de 6 h).
- Aquecimento: `warm_up()` dispara a carga em thread de fundo na primeira requisição, sem bloquear `/today`.
- Intervalos curtos não esperam a carga fria (as consultas SQL atuais respondem em < 1 s); só os longos aguardam.
- Falha de carga: não é cacheada; uma janela de espera evita martelar o banco (as consultas SQL viram fallback).
Sem PII em log: só contagens, durações e datas."""
from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Callable, Iterator, List, Optional, Tuple

from src.modules.dashboard.domain.constants import MIN_DATE
from src.modules.dashboard.domain.exceptions import DashboardDomainError
from src.modules.dashboard.repository.records import GrainRow
from src.modules.dashboard.service.cache import TTL_CLOSED_PERIOD_SECONDS, TTL_TODAY_SECONDS, SingleFlightCache
from src.modules.dashboard.service.sales_snapshot import SalesSnapshot, SnapshotBuilder, SnapshotView

logger = logging.getLogger(__name__)

SNAPSHOT_START = date(MIN_DATE.year, 1, 1)
SNAPSHOT_TTL_SECONDS = TTL_CLOSED_PERIOD_SECONDS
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


@dataclass
class _Loaded:
    snapshot: SalesSnapshot
    loaded_at: float


class SnapshotStore:
    """Entrega `SnapshotView` por intervalo, ou `None` quando o chamador deve usar o SQL (fallback)."""

    def __init__(self, repository: Any, clock: Callable[[], datetime], monotonic: Callable[[], float] = time.monotonic) -> None:
        self._repository = repository
        self._clock = clock
        self._monotonic = monotonic
        self._entry: Optional[_Loaded] = None
        self._load_lock = threading.Lock()  # single-flight da carga completa
        self._guard = threading.Lock()  # protege `_entry`, `_failed_at` e `_worker`
        self._failed_at: Optional[float] = None
        self._worker: Optional[threading.Thread] = None
        self._tails = SingleFlightCache(clock=monotonic)

    # ------------------------------------------------------------------ API pública
    def view(self, start: date, end: date) -> Optional[SnapshotView]:
        """Visão para [start, end] ou `None` (use o SQL): fora da janela, carga fria em intervalo curto, falha recente."""
        if start < SNAPSHOT_START:
            return None
        closed = self._closed_for(start, end)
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
    def _closed_for(self, start: date, end: date) -> Optional[SalesSnapshot]:
        snapshot = self._usable()
        if snapshot is None:
            if (end - start).days + 1 <= SQL_FALLBACK_MAX_DAYS:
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
            return self._load_locked()

    def _load_safely(self, force: bool) -> None:
        """Alvo das threads de fundo; `force=True` recarrega mesmo com snapshot utilizável (renovação por TTL)."""
        if not self._load_lock.acquire(blocking=not force):
            return  # já há carga em andamento
        try:
            if force or self._usable() is None:
                self._load_locked()
        finally:
            self._load_lock.release()

    def _load_locked(self) -> Optional[SalesSnapshot]:
        """Executa a carga com `_load_lock` já adquirido; falha vira `None` + janela de espera (erro não é cacheado)."""
        if self._cooling_down():
            return None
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
