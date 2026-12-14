/**
 * Store de Signals do Dashboard de Vendas (P-174..P-193).
 * - Filtro global (período + data de referência) sincronizado na URL (`?p=MES&d=YYYY-MM-DD`).
 * - Estado por bloco `{ isLoading, error, data, updatedAt }`: um bloco com erro não derruba os demais; os dados
 *   anteriores são mantidos em caso de falha de atualização.
 * - Auto-refresh do Relatório do Dia a cada 5 min, pausado enquanto a aba está oculta (P-192).
 * Os blocos ③④⑤ (rankings, mapa, Curva ABC) só carregam depois de ativados pelo `@defer (on viewport)`.
 * Não usa localStorage.
 */
import { DestroyRef, Injectable, WritableSignal, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router } from '@angular/router';
import { Observable, Subscription, interval } from 'rxjs';
import {
  AbcBlockState,
  AbcKind,
  AbcQuery,
  BlockState,
  CitiesData,
  DEFAULT_DASHBOARD_PERIOD,
  DashboardEnvelope,
  DashboardPeriod,
  DashboardReference,
  OpenOrdersData,
  OverviewData,
  PeopleData,
  RankingData,
  RankingDimension,
  SeriesData,
  SeriesMetric,
  TodayData,
  TodayMeta,
  createAbcBlockState,
  createBlockState,
} from '../models/dashboard.models';
import { DashboardApiService, PeriodQuery } from '../services/dashboard-api.service';
import { PageVisibilityService } from '../services/page-visibility.service';
import { ABC_PAGE_SIZE, DASHBOARD_MIN_DATE, ORDER_DETAILS_TTL_MS, DAYS_PER_WEEK, RANKING_REQUEST_LIMIT, TODAY_REFRESH_MS } from '../utils/dashboard-constants';
import { addDays, isValidDashboardDate, lastDayOfMonth, parseIsoMonth, toIsoDate, todayIso } from '../utils/dashboard-dates';
import { toDashboardError } from '../utils/dashboard-error';
import { buildComparisonPhrase } from '../utils/comparison-phrase';
import { parseFilterParams, toFilterQueryParams } from '../utils/dashboard-url';

export type DashboardSection = 'who' | 'where' | 'abc';

@Injectable()
export class DashboardStore {
  private readonly api = inject(DashboardApiService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly visibility = inject(PageVisibilityService);
  private readonly destroyRef = inject(DestroyRef);

  // ---- filtro global
  readonly period = signal<DashboardPeriod>(DEFAULT_DASHBOARD_PERIOD);
  readonly referenceDate = signal<string>(todayIso());
  readonly minDate = DASHBOARD_MIN_DATE;
  readonly maxDate = signal<string>(todayIso());

  // ---- blocos
  readonly today = signal<BlockState<TodayData>>(createBlockState());
  readonly todayMeta = signal<TodayMeta | null>(null);
  readonly overview = signal<BlockState<OverviewData>>(createBlockState());
  readonly overviewReference = signal<DashboardReference | null>(null);
  readonly sellers = signal<BlockState<RankingData>>(createBlockState());
  readonly suppliers = signal<BlockState<RankingData>>(createBlockState());
  readonly cities = signal<BlockState<CitiesData>>(createBlockState());
  readonly abcProducts = signal<AbcBlockState>(createAbcBlockState());
  readonly abcCustomers = signal<AbcBlockState>(createAbcBlockState());
  readonly openOrderDetails = signal<BlockState<OpenOrdersData>>(createBlockState());
  readonly ordersByPerson = signal<BlockState<PeopleData>>(createBlockState());
  readonly detail = signal<BlockState<SeriesData>>(createBlockState());
  readonly detailMetric = signal<SeriesMetric | null>(null);
  /** Modal "Pedidos por pessoa" do período filtrado (aberto pelo cartão Pedidos). */
  readonly isPeopleOpen = signal(false);
  readonly peopleReference = signal<DashboardReference | null>(null);
  readonly detailReference = signal<DashboardReference | null>(null);


  readonly comparisonPhrase = computed(() =>
    buildComparisonPhrase(this.period(), this.overview().data?.kpis.revenue ?? null),
  );

  private readonly activeSections = new Set<DashboardSection>();
  private readonly subscriptions = new Map<string, Subscription>();
  private hasInitialized = false;

  constructor() {
    this.destroyRef.onDestroy(() => this.subscriptions.forEach((s) => s.unsubscribe()));
  }

  /** Lê o filtro da URL, carrega os blocos iniciais e liga o auto-refresh. Chamado uma vez pela página. */
  init(): void {
    this.route.queryParamMap.pipe(takeUntilDestroyed(this.destroyRef)).subscribe((params) => {
      const today = todayIso();
      this.maxDate.set(today);
      const parsed = parseFilterParams({ p: params.get('p'), d: params.get('d') }, today);
      const isChanged = parsed.period !== this.period() || parsed.date !== this.referenceDate();
      this.period.set(parsed.period);
      this.referenceDate.set(parsed.date);
      if (!this.hasInitialized) {
        this.hasInitialized = true;
        this.loadToday();
        this.loadPeriodBlocks();
      } else if (isChanged) {
        this.loadPeriodBlocks();
      }
    });
    this.startAutoRefresh();
  }

  // ------------------------------------------------------------------ filtro

  setPeriod(period: DashboardPeriod): void {
    if (period === this.period()) return;
    this.period.set(period);
    this.syncUrl();
    this.loadPeriodBlocks();
  }

  setDate(date: string): void {
    if (date === this.referenceDate() || !isValidDashboardDate(date, todayIso())) return;
    this.referenceDate.set(date);
    this.syncUrl();
    this.loadPeriodBlocks();
  }

  /** Clique numa barra do gráfico mensal: muda o filtro para "Mês" daquele mês (Design Plan §3.8). */
  selectMonth(isoMonth: string): void {
    const parts = parseIsoMonth(isoMonth);
    const today = todayIso();
    if (!parts || isoMonth > today.slice(0, 7)) return;
    const date = isoMonth === today.slice(0, 7) ? today : toIsoDate(parts.year, parts.month, lastDayOfMonth(parts.year, parts.month));
    if (date < DASHBOARD_MIN_DATE) return;
    this.period.set('MES');
    this.referenceDate.set(date);
    this.syncUrl();
    this.loadPeriodBlocks();
  }

  /** CTA do estado vazio: volta uma semana e passa para o filtro "Semana" (Design Plan §4). */
  viewPreviousWeek(): void {
    const target = addDays(this.referenceDate(), -DAYS_PER_WEEK);
    const date = target < DASHBOARD_MIN_DATE ? DASHBOARD_MIN_DATE : target;
    this.period.set('SEMANA');
    this.referenceDate.set(date);
    this.syncUrl();
    this.loadPeriodBlocks();
  }

  // ------------------------------------------------------------------ carga

  refreshAll(): void {
    this.loadToday();
    this.loadPeriodBlocks();
  }

  loadToday(): void {
    this.run('today', this.today, this.api.getToday(), (env) => this.todayMeta.set(env.meta));
  }

  loadOverview(): void {
    this.run('overview', this.overview, this.api.getOverview(this.query()), (env) =>
      this.overviewReference.set(env.meta.reference ?? null),
    );
  }

  /** Ativa um bloco diferido (③④⑤): carrega na primeira vez e a cada troca de período depois. */
  activateSection(section: DashboardSection): void {
    if (this.activeSections.has(section)) return;
    this.activeSections.add(section);
    this.loadSection(section);
  }

  retrySection(section: DashboardSection): void {
    this.loadSection(section);
  }

  loadRankings(dimension: RankingDimension): void {
    const isSeller = dimension === 'SELLER';
    this.run(
      isSeller ? 'sellers' : 'suppliers',
      isSeller ? this.sellers : this.suppliers,
      this.api.getRankings(this.query(), dimension, RANKING_REQUEST_LIMIT),
    );
  }

  /** Detalhes dos pedidos em aberto (lista por etapa e pedidos por pessoa), carregados no hover e renovados após 60 s. */
  loadOrderDetails(): void {
    this.loadIfStale('order-details', this.openOrderDetails, () => this.api.getOpenOrders());
  }

  private loadIfStale<T>(key: string, target: WritableSignal<BlockState<T>>, request: () => Observable<DashboardEnvelope<T, unknown>>): void {
    const state = target();
    const isFresh = !!state.updatedAt && Date.now() - state.updatedAt.getTime() < ORDER_DETAILS_TTL_MS;
    if (state.isLoading || (isFresh && !state.error)) return;
    this.run(key, target, request());
  }

  loadCities(): void {
    this.run('cities', this.cities, this.api.getCities(this.query()));
  }

  setAbcQuery(kind: AbcKind, patch: Partial<AbcQuery>): void {
    const target = this.abcSignal(kind);
    target.update((s) => ({ ...s, query: { ...s.query, ...patch } }));
    this.loadAbc(kind, 1);
  }

  /** Carrega uma página (1-based) da Curva ABC; a lista mostra só essa página (paginação no servidor). */
  loadAbc(kind: AbcKind, page = 1): void {
    const target = this.abcSignal(kind);
    const current = target();
    target.update((s) => ({ ...s, isLoading: true, error: null }));
    this.replaceSubscription(
      `abc-${kind}`,
      this.api
        .getAbc({ ...this.query(), kind, q: current.query.q, cls: current.query.cls, limit: ABC_PAGE_SIZE, offset: (page - 1) * ABC_PAGE_SIZE })
        .subscribe({
          next: (env) =>
            target.update((s) => ({
              ...s,
              isLoading: false,
              error: null,
              updatedAt: new Date(),
              page,
              totalItems: env.meta.totalItems ?? env.data.total,
              data: env.data,
            })),
          error: (err: unknown) => target.update((s) => ({ ...s, isLoading: false, error: toDashboardError(err) })),
        }),
    );
  }

  /** Drill-down de um KPI (P-193). */
  openDetail(metric: SeriesMetric): void {
    this.detailMetric.set(metric);
    this.detail.set(createBlockState());
    this.run('detail', this.detail, this.api.getSeries(metric, this.query()), (env) =>
      this.detailReference.set(env.meta.reference ?? null),
    );
  }

  retryDetail(): void {
    const metric = this.detailMetric();
    if (metric) this.openDetail(metric);
  }

  openPeople(): void {
    this.isPeopleOpen.set(true);
    this.loadPeople();
  }

  loadPeople(): void {
    this.ordersByPerson.set(createBlockState());
    this.run('people', this.ordersByPerson, this.api.getOrdersByPerson(this.query()), (env) =>
      this.peopleReference.set(env.meta.reference ?? null),
    );
  }

  closePeople(): void {
    this.subscriptions.get('people')?.unsubscribe();
    this.isPeopleOpen.set(false);
  }

  closeDetail(): void {
    this.subscriptions.get('detail')?.unsubscribe();
    this.detailMetric.set(null);
  }

  /** Recarrega faturamento/meta e o relatório do dia após salvar uma meta. */
  reloadAfterGoalChange(): void {
    this.loadToday();
    this.loadOverview();
  }

  // ------------------------------------------------------------------ internos

  private query(): PeriodQuery {
    return { period: this.period(), date: this.referenceDate() };
  }

  private loadPeriodBlocks(): void {
    this.loadOverview();
    this.activeSections.forEach((section) => this.loadSection(section));
  }

  private loadSection(section: DashboardSection): void {
    switch (section) {
      case 'who':
        this.loadRankings('SELLER');
        this.loadRankings('SUPPLIER');
        break;
      case 'where':
        this.loadCities();
        break;
      default:
        this.loadAbc('products');
        this.loadAbc('customers');
    }
  }

  private abcSignal(kind: AbcKind): WritableSignal<AbcBlockState> {
    return kind === 'products' ? this.abcProducts : this.abcCustomers;
  }

  private syncUrl(): void {
    void this.router.navigate([], {
      relativeTo: this.route,
      queryParams: toFilterQueryParams({ period: this.period(), date: this.referenceDate() }),
      queryParamsHandling: 'merge',
    });
  }

  private run<T, M>(
    key: string,
    target: WritableSignal<BlockState<T>>,
    request$: Observable<DashboardEnvelope<T, M>>,
    onSuccess?: (envelope: DashboardEnvelope<T, M>) => void,
  ): void {
    target.update((s) => ({ ...s, isLoading: true, error: null }));
    this.replaceSubscription(
      key,
      request$.subscribe({
        next: (env) => {
          target.set({ isLoading: false, error: null, data: env.data, updatedAt: new Date() });
          onSuccess?.(env);
        },
        error: (err: unknown) => target.update((s) => ({ ...s, isLoading: false, error: toDashboardError(err) })),
      }),
    );
  }

  private replaceSubscription(key: string, next: Subscription): void {
    this.subscriptions.get(key)?.unsubscribe();
    this.subscriptions.set(key, next);
  }

  /**
   * Atualização automática da tela inteira (relatório do dia + blocos do período já abertos): a cada 5 minutos com a
   * aba visível e sempre que a aba volta a ficar visível. Com a aba oculta não há requisições.
   */
  private startAutoRefresh(): void {
    interval(TODAY_REFRESH_MS)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe(() => {
        if (this.visibility.isVisible()) this.refreshAll();
      });
    this.visibility.changes$.pipe(takeUntilDestroyed(this.destroyRef)).subscribe((isVisible) => {
      if (isVisible) this.refreshAll();
    });
  }
}
