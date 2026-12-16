"""Fachada do Dashboard de Vendas (ADR-011): resolve o pedido, consulta o cache e delega a montagem aos builders.
Acesso a dados/cache em `data_access`, séries em `series_builder`, sugestões em `suggestions_builder`.
O serviço devolve dicionários em snake_case (serializados em camelCase pela camada de API) e a idade do cache."""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any, Callable, Dict, List, Optional

from src.modules.dashboard.domain.abc import classify_abc
from src.modules.dashboard.domain.constants import business_tz
from src.modules.dashboard.domain.exceptions import InvalidParametersError
from src.modules.dashboard.domain.goals import GoalInputs, daily_goal_for, month_key, parse_month, prorated_goal, validate_goal, validate_pct
from src.modules.dashboard.domain.periods import Period, full_period_bounds, last_year_range, previous_range, resolve_period, validate_reference_date
from src.modules.dashboard.domain.workdays import is_workday, load_holidays
from src.modules.dashboard.repository.dashboard_repository import DashboardRepository
from src.modules.dashboard.service.cache import TTL_TODAY_SECONDS
from src.modules.dashboard.service.data_access import DashboardData
from src.modules.dashboard.service.geocoding import default_geocoder
from src.modules.dashboard.service.goal_resolver import GoalContext, build_goal_block
from src.modules.dashboard.service.goals_store import GoalChange, GoalsStore
from src.modules.dashboard.service.history import DailyHistory
from src.modules.dashboard.service.lists_builder import (
    AbcQuery,
    AbcSnapshot,
    build_abc_page,
    build_cities,
    build_rankings,
    to_abc_inputs,
)
from src.modules.dashboard.service.overview_builder import (
    CustomerCounts,
    PeriodSpans,
    build_daily_series,
    build_kpis,
    build_monthly,
    goal_curve_for,
    validate_metric,
)
from src.modules.dashboard.service.orders_builder import build_open_orders, build_people_metrics
from src.modules.dashboard.service.pseudonym import pseudonymize, pseudonymize_seller
from src.modules.dashboard.service.series_builder import build_series, hourly_points
from src.modules.dashboard.service.service_models import (
    ReportRequest,
    ResolvedRequest,
    ServiceDependencies,
    ServiceResult,
)
from src.modules.dashboard.service.suggestions_builder import SuggestionContext, build_suggestion_payload
from src.modules.dashboard.service.today_builder import TodayContext, TodayRaw, build_today

__all__ = ["DashboardService", "ReportRequest", "ServiceDependencies", "ServiceResult", "ABC_PRODUCTS", "ABC_CUSTOMERS"]

ABC_PRODUCTS, ABC_CUSTOMERS = "products", "customers"
DIMENSION_SELLER, DIMENSION_SUPPLIER = "SELLER", "SUPPLIER"


class DashboardService:
    """Fachada das consultas do dashboard."""

    def __init__(self, deps: Optional[ServiceDependencies] = None) -> None:
        deps = deps or ServiceDependencies()
        clock = deps.clock or (lambda: datetime.now(business_tz()))
        self._data = DashboardData(deps.repository or DashboardRepository(), deps.goals_store or GoalsStore(), clock)
        self._repo = self._data.repository
        self._geocoder = deps.geocoder or default_geocoder()
        self._cal = deps.calendar or load_holidays()

    # ------------------------------------------------------------------ pedido
    def _resolve(self, req: ReportRequest) -> ResolvedRequest:
        today = self._data.today()
        self._data.warm_up()  # primeira requisição do módulo: carga do snapshot em segundo plano
        period = Period.parse(req.period)
        ref = req.ref or today
        validate_reference_date(ref, today)
        spans = PeriodSpans(resolve_period(period, ref), previous_range(period, ref), last_year_range(period, ref))
        return ResolvedRequest(period, ref, today, spans)

    # ------------------------------------------------------------------ /today
    def get_today(self) -> ServiceResult:
        self._data.warm_up()  # em thread de fundo: /today nunca espera o snapshot
        now = self._data.now()
        data, age = self._data.responses.get_or_load(("today", now.date()), TTL_TODAY_SECONDS, lambda: self._build_today(now))
        return ServiceResult(data, age)

    def _build_today(self, now: datetime) -> dict:
        day, repo = now.date(), self._repo
        raw = self._data.parallel({
            "sales": lambda: self._data.sales_between(day, day, TTL_TODAY_SECONDS),
            "customers": lambda: repo.distinct_customers(day, day),
            "statuses": lambda: repo.orders_by_status(day),
            "composition": lambda: repo.order_composition(day),
            "movements": lambda: repo.invoiced_movements(day),
            "sellers": lambda: repo.seller_discounts(day),
            "day_goal": lambda: self._today_goal(day),
        })
        sales = raw["sales"][0] if raw["sales"] else None
        today_raw = TodayRaw(sales, raw["customers"], raw["statuses"], raw["composition"], raw["movements"], raw["sellers"])
        return build_today(today_raw, TodayContext(now, raw["day_goal"], is_workday(day, self._cal)))

    def _today_goal(self, day: date) -> Optional[float]:
        revenue: Dict[date, float] = {}
        if day.day != 1:
            revenue = {s.day: s.revenue for s in self._data.sales_between(day.replace(day=1), day - timedelta(days=1))}
        return daily_goal_for(day, GoalInputs(self._data.goal_sources(day.year).effective(), revenue, self._cal))

    # ------------------------------------------------------------------ pedidos do dia
    def get_open_orders(self) -> ServiceResult:
        """Pedidos de hoje ainda em fluxo, com cliente, vendedor e responsáveis por etapa (cache de 60 s)."""
        day = self._data.today()
        data, age = self._data.responses.get_or_load(
            ("open_orders", day), TTL_TODAY_SECONDS, lambda: build_open_orders(self._repo.open_orders(day), day),
        )
        return ServiceResult(data, age)

    def get_orders_by_person(self, req: ReportRequest) -> ServiceResult:
        """Pedidos do período por pessoa e papel (digitou, vendeu, separou, conferiu, embalou)."""
        r = self._resolve(req)
        current = r.spans.current
        data, age = self._data.responses.get_or_load(
            ("orders_by_person", r.period, r.ref), r.ttl,
            lambda: build_people_metrics(self._repo.orders_by_person(current.start, current.end)),
        )
        return ServiceResult(data, age, r.reference)

    # ------------------------------------------------------------------ /overview
    def get_overview(self, req: ReportRequest) -> ServiceResult:
        r = self._resolve(req)
        data, age = self._data.responses.get_or_load(("overview", r.period, r.ref), r.ttl, lambda: self._build_overview(r))
        return ServiceResult(data, age, r.reference)

    def _build_overview(self, r: ResolvedRequest) -> dict:
        spans = r.spans
        got = self._data.parallel({
            **self._data.history_tasks(r.today),
            "cur": lambda: self._data.customers(spans.current),
            "prev": lambda: self._data.customers(spans.previous) if spans.previous else None,
            "ly": lambda: self._data.customers(spans.last_year),
            "sources": lambda: self._data.goal_sources(r.ref.year),
        })
        history, sources = self._data.assemble_history(got), got["sources"]
        goals = sources.effective()
        achieved = history.totals(spans.current).revenue
        ctx = GoalContext(r.period, r.ref, spans.current, r.today, self._data.now(), achieved, history.revenue_by_day(), self._cal)
        return {
            "kpis": build_kpis(history, spans, CustomerCounts(got["cur"], got["prev"], got["ly"])),
            "goal": build_goal_block(ctx, sources),
            "series": self._overview_series(r, history, goals),
            "monthly": build_monthly(history, r.ref, goals),
        }

    def _overview_series(self, r: ResolvedRequest, history: DailyHistory, goals: Dict[str, float]) -> List[dict]:
        if r.period is Period.DIA:
            return [{"label": p["label"], "revenue": p["value"], "previous": None, "last_year": None, "goal_cumulative": None}
                    for p in hourly_points(self._data, r.ref)]
        if r.period is Period.ANO:
            monthly = build_monthly(history, r.ref, goals)[: r.ref.month]
            return [{"label": m["month"], "revenue": m["revenue"], "previous": None, "last_year": m["last_year"], "goal_cumulative": None} for m in monthly]
        month_goal = goals.get(month_key(r.ref)) if r.period is Period.MES else None
        return build_daily_series(history, r.spans, goal_curve_for(month_goal, r.ref, self._cal))

    # ------------------------------------------------------------------ /series/{metric}
    def get_series(self, metric: str, req: ReportRequest) -> ServiceResult:
        validate_metric(metric)
        r = self._resolve(req)
        data, age = self._data.responses.get_or_load(("series", metric, r.period, r.ref), r.ttl, lambda: build_series(self._data, metric, r))
        return ServiceResult(data, age, r.reference)

    # ------------------------------------------------------------------ rankings, cidades, ABC
    def get_rankings(self, req: ReportRequest, dimension: str, limit: Optional[int] = None) -> ServiceResult:
        r = self._resolve(req)
        dim = dimension.upper()
        if dim not in (DIMENSION_SELLER, DIMENSION_SUPPLIER):
            raise InvalidParametersError(fields=("dimension",))
        is_seller = dim == DIMENSION_SELLER
        method = "seller_ranking" if is_seller else "supplier_ranking"
        key_of = pseudonymize_seller if is_seller else str  # OBS-2: o código do vendedor no ERP nunca sai na chave

        def load() -> dict:
            cur, ly = r.spans.current, r.spans.last_year
            fetch = lambda span: getattr(self._data.source(span.start, span.end), method)(span.start, span.end)
            got = self._data.parallel({"cur": lambda: fetch(cur), "ly": lambda: fetch(ly)})
            return build_rankings(got["cur"], got["ly"], limit, key_of, self._seller_goal_of(r) if is_seller else None)

        data, age = self._data.responses.get_or_load(("rankings", r.period, r.ref, dim, limit), r.ttl, load)
        return ServiceResult(data, age, r.reference)

    def _seller_goal_of(self, r: Any) -> Callable[[str], Optional[float]]:
        """Meta (ERP, `MetaMes`) do vendedor para o período do ranking: semana proporcional aos dias úteis, mês e ano
        inteiros; sem meta para o dia. A chave é o código cru do vendedor (a mesma de `RankRow.key`)."""
        if r.period is Period.DIA:
            return lambda _code: None  # sem meta do dia: no ranking diário a barra volta a ser proporcional ao líder
        first, last = full_period_bounds(r.period, r.ref)
        by_seller = self._data.seller_goals(r.ref.year)

        def goal_of(seller_code: str) -> Optional[float]:
            months = by_seller.get(str(seller_code).strip().upper())
            return prorated_goal(months, first, last, self._cal) if months else None

        return goal_of

    def get_cities(self, req: ReportRequest, uf: Optional[str]) -> ServiceResult:
        r = self._resolve(req)
        span = r.spans.current
        rows, age = self._data.cached_with_age(("cities", span.start, span.end), r.ttl, lambda: self._data.source(span.start, span.end).cities(span.start, span.end))
        return ServiceResult(build_cities(rows, self._geocoder, uf), age, r.reference)

    def get_abc(self, kind: str, req: ReportRequest, query: AbcQuery) -> ServiceResult:
        if kind not in (ABC_PRODUCTS, ABC_CUSTOMERS):
            raise InvalidParametersError(fields=("kind",))
        r = self._resolve(req)
        span = r.spans.current

        def load() -> AbcSnapshot:
            source = self._data.source(span.start, span.end)
            fetch = source.abc_products if kind == ABC_PRODUCTS else source.abc_customers
            items, counts = classify_abc(to_abc_inputs(fetch(span.start, span.end)))
            return AbcSnapshot(items, counts)

        snapshot, age = self._data.cached_with_age(("abc", kind, span.start, span.end), r.ttl, load)
        code_of = pseudonymize if kind == ABC_CUSTOMERS else str
        data, total_items = build_abc_page(snapshot, query, code_of)
        meta = {"page": query.offset // query.limit + 1, "limit": query.limit, "total_items": total_items}
        return ServiceResult(data, age, r.reference, meta)

    # ------------------------------------------------------------------ metas
    def get_goals(self, year: Optional[int] = None) -> ServiceResult:
        """Metas do ano; sem `year`, usa o ano do relógio comercial (America/Bahia)."""
        target_year = year or self._data.today().year
        doc = self._data.goals_document()
        items = [
            {"month": g.month, "value": g.value, "updated_at": g.updated_at, "updated_by": g.updated_by}
            for g in sorted(doc.goals.values(), key=lambda g: g.month) if g.month.startswith(f"{target_year:04d}-")
        ]
        return ServiceResult({"items": items}, 0, None, {"version": str(doc.version)})

    def get_suggestions(self, month: str, ly_pct: float, avg3_pct: float) -> ServiceResult:
        target = parse_month(month)
        validate_pct(ly_pct, "lyPct")
        validate_pct(avg3_pct, "avg3Pct")
        today = self._data.today()
        ctx = SuggestionContext(self._data.goal_sources(target.year), ly_pct, avg3_pct, today, self._cal)
        return ServiceResult(build_suggestion_payload(target, self._data.history(today), ctx), 0)

    def put_goal(self, change: GoalChange) -> ServiceResult:
        """Valida (DSH-002) e grava a meta do mês; `change.month` é `YYYY-MM`."""
        target = parse_month(change.month)
        validate_goal(target, change.value, self._data.today())
        doc = self._data.save_goal(GoalChange(month_key(target), change.value, change.updated_by, change.expected_version))
        record = doc.goals[month_key(target)]
        data = {"month": record.month, "value": record.value, "updated_at": record.updated_at}
        return ServiceResult(data, 0, None, {"version": str(doc.version)})

    # ------------------------------------------------------------------ diagnóstico (script de validação)
    def clear_caches(self) -> None:
        self._data.clear_all()
