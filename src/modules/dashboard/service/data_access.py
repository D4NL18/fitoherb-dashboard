"""Acesso cacheado aos dados do Dashboard: repositório + caches single-flight + pool de consultas + metas.
Responsabilidade única: entregar agregados (histórico diário, clientes distintos, metas) sem repetir consultas.
Os builders e o serviço consomem esta classe e nunca falam direto com o repositório de vendas diárias."""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from src.modules.dashboard.domain.constants import MIN_DATE
from src.modules.dashboard.domain.exceptions import GoalStoreUnavailableError
from src.modules.dashboard.domain.goals import month_key
from src.modules.dashboard.domain.periods import DateRange
from src.modules.dashboard.repository.records import DailyCost, DailySales
from src.modules.dashboard.service.cache import (
    TTL_CLOSED_PERIOD_SECONDS,
    TTL_TODAY_SECONDS,
    SingleFlightCache,
    ttl_for_range,
)
from src.modules.dashboard.service.goal_resolver import GoalSources
from src.modules.dashboard.service.goals_store import GoalsDocument
from src.modules.dashboard.service.history import DailyHistory
from src.modules.dashboard.service.snapshot_store import SnapshotStore

logger = logging.getLogger(__name__)

MAX_PARALLEL_QUERIES = 8
GOALS_CACHE_SECONDS = 60
HISTORY_START = date(MIN_DATE.year, 1, 1)
ERP_GOALS_TTL_SECONDS = TTL_CLOSED_PERIOD_SECONDS
GOALS_CACHE_KEY = "goals"


class DashboardData:
    """Fachada de dados com cache; `clock` e repositório são injetados (testes usam falsos)."""

    def __init__(self, repository: Any, goals_store: Any, clock: Callable[[], datetime]) -> None:
        self.repository = repository
        self._store = goals_store
        self._clock = clock
        self.responses = SingleFlightCache()  # respostas montadas (overview, today, rankings...)
        self._data = SingleFlightCache()  # agregados crus do repositório
        self._goals_cache = SingleFlightCache()
        self._pool = ThreadPoolExecutor(max_workers=MAX_PARALLEL_QUERIES, thread_name_prefix="dashboard")
        # Snapshot diário em memória (ADR-011 D7): só com repositórios que sabem carregar o grão (os falsos de teste não).
        self._snapshots = SnapshotStore(repository, clock) if hasattr(repository, "sales_grain") else None

    # ------------------------------------------------------------------ infraestrutura
    def now(self) -> datetime:
        return self._clock()

    def today(self) -> date:
        return self._clock().date()

    def parallel(self, tasks: Dict[str, Callable[[], Any]]) -> Dict[str, Any]:
        """Executa tarefas planas no pool. Nunca aninhar `parallel` dentro de uma tarefa (esgotaria as threads)."""
        futures = {name: self._pool.submit(fn) for name, fn in tasks.items()}
        return {name: future.result() for name, future in futures.items()}

    def cached(self, key: Any, ttl: float, loader: Callable[[], Any]) -> Any:
        return self._data.get_or_load(key, ttl, loader)[0]

    def cached_with_age(self, key: Any, ttl: float, loader: Callable[[], Any]) -> Any:
        """Como `cached`, devolvendo também a idade da entrada em segundos."""
        return self._data.get_or_load(key, ttl, loader)

    def clear_all(self) -> None:
        for cache in (self.responses, self._data, self._goals_cache):
            cache.clear()
        if self._snapshots is not None:
            self._snapshots.clear()

    # ------------------------------------------------------------------ snapshot diário
    def warm_up(self) -> None:
        """Aquecimento do snapshot em thread de fundo na primeira requisição (não bloqueia; idempotente)."""
        if self._snapshots is not None:
            self._snapshots.warm_up()

    def source(self, start: date, end: date, *, allow_blocking: bool = True) -> Any:
        """Leitor do intervalo com a API do repositório: snapshot em memória quando cobre o intervalo, senão o SQL."""
        view = self._snapshots.view(start, end, allow_blocking=allow_blocking) if self._snapshots is not None else None
        return view if view is not None else self.repository

    # ------------------------------------------------------------------ vendas e custo diários
    def sales_between(self, start: date, end: date, ttl: Optional[float] = None) -> List[DailySales]:
        today = self.today()
        ttl = ttl or ttl_for_range(end, today)
        # Dia de hoje sempre direto do SQL (60 s); dias fechados usam o snapshot se já estiver pronto,
        # sem bloquear o cold start do /dashboard/overview esperando `_load_blocking()` completo.
        reader = (
            (lambda: self.source(start, end, allow_blocking=False).daily_sales(start, end))
            if end < today
            else (lambda: self.repository.daily_sales(start, end))
        )
        return self.cached(("sales", start, end), ttl, reader)

    def cost_between(self, start: date, end: date, ttl: Optional[float] = None) -> List[DailyCost]:
        ttl = ttl or ttl_for_range(end, self.today())
        return self.cached(("cost", start, end), ttl, lambda: self.repository.daily_cost(start, end))

    def history_tasks(self, today: date) -> Dict[str, Callable[[], Any]]:
        """Cargas do histórico: fechado (até ontem, 6 h) + linha de hoje (60 s). Tarefas planas para `parallel`."""
        yesterday = today - timedelta(days=1)
        return {
            "hist_sales": lambda: self.sales_between(HISTORY_START, yesterday),
            "hist_cost": lambda: self.cost_between(HISTORY_START, yesterday),
            "hist_today_sales": lambda: self.sales_between(today, today, TTL_TODAY_SECONDS),
            "hist_today_cost": lambda: self.cost_between(today, today, TTL_TODAY_SECONDS),
        }

    @staticmethod
    def assemble_history(got: Dict[str, Any]) -> DailyHistory:
        return DailyHistory.build([*got["hist_sales"], *got["hist_today_sales"]], [*got["hist_cost"], *got["hist_today_cost"]])

    def history(self, today: date) -> DailyHistory:
        """Histórico diário; chamar apenas da thread da requisição (não de dentro do pool)."""
        return self.assemble_history(self.parallel(self.history_tasks(today)))

    # ------------------------------------------------------------------ clientes distintos
    def customers(self, span: DateRange) -> int:
        ttl = ttl_for_range(span.end, self.today())
        loader = lambda: self.source(span.start, span.end).distinct_customers(span.start, span.end)
        return self.cached(("customers", span.start, span.end), ttl, loader)

    def customer_buckets(self, span: DateRange, monthly: bool) -> Dict[date, int]:
        key = ("customers_bucket", span.start, span.end, monthly)
        loader = lambda: self.source(span.start, span.end).customers_by_bucket(span.start, span.end, monthly)
        return {row.bucket: row.value for row in self.cached(key, ttl_for_range(span.end, self.today()), loader)}

    # ------------------------------------------------------------------ metas
    def erp_goals(self, year: int) -> Dict[str, float]:
        first, last = date(year - 1, 12, 1), date(year, 12, 1)
        rows = self.cached(("erp_goals", year), ERP_GOALS_TTL_SECONDS, lambda: self.repository.erp_goals(first, last))
        return {month_key(r.month): r.value for r in rows}

    def seller_goals(self, year: int) -> Dict[str, Dict[str, float]]:
        """Metas mensais do ERP por vendedor: {codigo: {YYYY-MM: valor}}; falha de leitura degrada para 'sem meta'."""
        first, last = date(year, 1, 1), date(year, 12, 1)

        def load() -> Dict[str, Dict[str, float]]:
            out: Dict[str, Dict[str, float]] = {}
            for row in self.repository.erp_seller_goals(first, last):
                out.setdefault(row.seller_code, {})[month_key(row.month)] = row.value
            return out

        try:
            return self.cached(("erp_seller_goals", year), ERP_GOALS_TTL_SECONDS, load)
        except Exception:  # noqa: BLE001 - metas são complemento do ranking; nunca derrubam a resposta
            logger.warning("[DASHBOARD] Metas por vendedor indisponíveis; ranking sem meta individual.")
            return {}

    def goals_document(self) -> GoalsDocument:
        return self._goals_cache.get_or_load(GOALS_CACHE_KEY, GOALS_CACHE_SECONDS, self._store.load)[0]

    def goal_sources(self, year: int) -> GoalSources:
        """Metas do dashboard + ERP; falha ao ler as metas degrada para 'sem meta' (log sem detalhes)."""
        try:
            dashboard = self.goals_document().values()
        except GoalStoreUnavailableError:
            logger.warning("[DASHBOARD] Metas indisponíveis; exibindo sem meta do dashboard.")
            dashboard = {}
        return GoalSources(dashboard=dashboard, erp=self.erp_goals(year))

    def save_goal(self, change: Any) -> GoalsDocument:
        """Grava a meta e invalida caches de metas e de respostas montadas."""
        doc = self._store.save_goal(change)
        self._goals_cache.clear()
        self.responses.clear()
        return doc
