/**
 * Página inicial "Dashboard de Vendas" (P-174..P-193): Relatório do dia, Período (filtro global, meta, KPIs e gráficos)
 * e as seções diferidas Quem vende, Onde vende e Curva ABC (`@defer (on viewport)` com skeleton de mesma geometria).
 * Componente de composição: toda a lógica de estado está em `DashboardStore`; formatação em utils/pipes.
 */
import { HttpClient } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, Injector, OnInit, ViewEncapsulation, computed, effect, inject } from '@angular/core';
import { DataPrefetcherService } from '../../../core/http/data-prefetcher.service';
import { AnalyticsService } from '../../analytics/services/analytics.service';
import { FinanceService } from '../../finance/services/finance.service';
import { InventoryService } from '../../inventory/services/inventory.service';
import { AbcSectionComponent, WhereSectionComponent, WhoSectionComponent } from '../components/sections/sections.component';
import { BlockErrorComponent } from '../components/block-error/block-error.component';
import { DashboardHeaderComponent } from '../components/dashboard-header/dashboard-header.component';
import { EmptyStateComponent } from '../components/empty-state/empty-state.component';
import { KpiCardComponent } from '../components/kpi-card/kpi-card.component';
import { KpiDetailModalComponent } from '../components/kpi-detail-modal/kpi-detail-modal.component';
import { MonthlyRevenueChartComponent } from '../components/monthly-revenue-chart/monthly-revenue-chart.component';
import { OrdersPeopleModalComponent } from '../components/orders-people-modal/orders-people-modal.component';
import { PeriodEvolutionChartComponent } from '../components/period-evolution-chart/period-evolution-chart.component';
import { PeriodFilterComponent } from '../components/period-filter/period-filter.component';
import { RevenueGoalCardComponent } from '../components/revenue-goal-card/revenue-goal-card.component';
import { SectionSkeletonComponent } from '../components/section-skeleton/section-skeleton.component';
import { TodayCompositionCardComponent } from '../components/today-composition-card/today-composition-card.component';
import { TodayForecastCardComponent } from '../components/today-forecast-card/today-forecast-card.component';
import { TodayOpsGridComponent } from '../components/today-ops-grid/today-ops-grid.component';
import { DashboardStore } from '../store/dashboard.store';
import { DASHBOARD_HELP } from '../utils/dashboard-help-copy';
import { DEFAULT_BUSINESS_HOURS } from '../utils/dashboard-constants';
import { formatClock, formatDayMonth } from '../utils/dashboard-dates';
import { countMonthsWithoutGoal } from '../utils/goal-view';
import { buildKpiCards } from '../utils/kpi-view';
import { buildDetailTitle } from '../utils/metric-format';

@Component({
  selector: 'app-dashboard-page',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  encapsulation: ViewEncapsulation.None,
  providers: [DashboardStore],
  imports: [
    DashboardHeaderComponent,
    TodayForecastCardComponent,
    TodayOpsGridComponent,
    TodayCompositionCardComponent,
    PeriodFilterComponent,
    RevenueGoalCardComponent,
    KpiCardComponent,
    MonthlyRevenueChartComponent,
    PeriodEvolutionChartComponent,
    KpiDetailModalComponent,
    OrdersPeopleModalComponent,
    BlockErrorComponent,
    EmptyStateComponent,
    SectionSkeletonComponent,
    WhoSectionComponent,
    WhereSectionComponent,
    AbcSectionComponent,
  ],
  styleUrl: './dashboard-page.component.scss',
  template: `
    <div class="dsh-page">
      <app-dsh-header
        [updatedLabel]="updatedLabel()"
        [isRefreshing]="isRefreshing()"
        (refresh)="store.refreshAll()"
      />

      <!-- ① Relatório do dia (sempre "hoje") -->
      <section class="dsh-section" aria-labelledby="dsh-today-heading">
        <div class="dsh-section__head"><h2 id="dsh-today-heading" class="dsh-section__title">Relatório do dia</h2></div>
        @if (store.today().error; as error) {
          <app-dsh-block-error [error]="error" [staleAt]="store.today().data ? store.today().updatedAt : null" [isRetrying]="store.today().isLoading" (retry)="store.loadToday()" />
        }
        @if (store.today().data; as today) {
          @if (isTodayEmpty()) {
            <div class="dsh-card">
              <app-dsh-empty-state
                title="Ainda sem vendas hoje"
                text="Os números do dia aparecem aqui assim que o primeiro pedido for faturado ou ficar em aberto."
                ctaLabel="Atualizar agora"
                (cta)="store.loadToday()"
              />
            </div>
          } @else {
          <div class="dsh-grid">
            <div class="dsh-span-7">
              <app-dsh-today-forecast-card [forecast]="today.forecast" [businessEnd]="businessEnd()" />
            </div>
            <div class="dsh-span-5">
              <app-dsh-today-ops-grid [invoices]="today.invoices" [openOrders]="today.openOrders" [avgTicket]="today.avgTicket" [customersServed]="today.customersServed" [details]="store.openOrderDetails()" (detailsWanted)="store.loadOrderDetails()" />
            </div>
            <div class="dsh-span-12">
              <app-dsh-today-composition-card [composition]="today.composition" [monthMarginPct]="monthMarginPct()" />
            </div>
          </div>
          }
        } @else if (store.today().isLoading) {
          <div class="dsh-grid" aria-busy="true">
            <div class="dsh-span-7"><app-dsh-skeleton label="Carregando previsão do dia" [lines]="4" style="--dsh-skel-height: 280px" /></div>
            <div class="dsh-span-5"><app-dsh-skeleton label="Carregando cartões operacionais" [lines]="4" style="--dsh-skel-height: 280px" /></div>
            <div class="dsh-span-12"><app-dsh-skeleton label="Carregando composição da venda" [lines]="2" style="--dsh-skel-height: 150px" /></div>
          </div>
        }
      </section>

      <!-- Período: o filtro sticky é o "título" da seção; o h2 fica só para leitores de tela -->
      <app-dsh-period-filter
        [period]="store.period()"
        [date]="store.referenceDate()"
        [minDate]="store.minDate"
        [maxDate]="store.maxDate()"
        [phrase]="store.comparisonPhrase()"
        (periodChange)="store.setPeriod($event)"
        (dateChange)="store.setDate($event)"
      />

      <section class="dsh-section" aria-labelledby="dsh-period-heading">
        <h2 id="dsh-period-heading" class="dsh-sr-only">Período</h2>
        @if (store.overview().error; as error) {
          <app-dsh-block-error [error]="error" [staleAt]="store.overview().data ? store.overview().updatedAt : null" [isRetrying]="store.overview().isLoading" (retry)="store.loadOverview()" />
        }
        @if (store.overview().data; as overview) {
          @if (isPeriodEmpty()) {
            <div class="dsh-card">
              <app-dsh-empty-state [title]="emptyTitle()" text="Escolha outro período ou volte uma semana para comparar." ctaLabel="Ver semana anterior" (cta)="store.viewPreviousWeek()" />
            </div>
          } @else {
            <div class="dsh-grid" [class.is-refreshing]="store.overview().isLoading" [attr.aria-busy]="store.overview().isLoading">
              <div class="dsh-span-8">
                <app-dsh-revenue-goal-card
                  [revenue]="overview.kpis.revenue"
                  [goal]="overview.goal"
                  [period]="store.period()"
                  [referenceDate]="store.referenceDate()"
                  [missingMonths]="missingGoalMonths()"
                  [toInvoice]="periodToInvoice()"
                />
              </div>
              @if (kpiCards()[0]; as margin) {
                <div class="dsh-span-4">
                  <app-dsh-kpi-card [title]="margin.title" [help]="margin.helpKey ? help[margin.helpKey] : null" [valueText]="margin.valueText" [secondaryText]="margin.secondaryText" [deltas]="margin.deltas" [sparkline]="margin.sparkline" [footnote]="margin.footnote ?? null" (activate)="margin.metric ? store.openDetail(margin.metric) : store.openPeople()" />
                </div>
              }
              <div class="dsh-span-12 dsh-kpi-row">
                @for (card of kpiRest(); track card.key) {
                  <app-dsh-kpi-card
                    [title]="card.title"
                    [help]="card.helpKey ? help[card.helpKey] : null"
                    [valueText]="card.valueText"
                    [secondaryText]="card.secondaryText"
                    [deltas]="card.deltas"
                    [sparkline]="card.sparkline"
                    (activate)="card.metric ? store.openDetail(card.metric) : store.openPeople()"
                  />
                }
              </div>
              <div class="dsh-span-6">
                <app-dsh-monthly-revenue-chart [points]="overview.monthly" [currentMonth]="store.referenceDate().slice(0, 7)" (monthSelect)="store.selectMonth($event)" />
              </div>
              <div class="dsh-span-6">
                <app-dsh-period-evolution-chart [series]="overview.series" [period]="store.period()" />
              </div>
            </div>
          }
        } @else if (store.overview().isLoading) {
          <div class="dsh-grid" aria-busy="true">
            <div class="dsh-span-8"><app-dsh-skeleton label="Carregando faturamento e meta" [lines]="3" style="--dsh-skel-height: 240px" /></div>
            <div class="dsh-span-4"><app-dsh-skeleton label="Carregando margem" [lines]="2" style="--dsh-skel-height: 240px" /></div>
            @for (n of kpiSkeletons; track n) {
              <div class="dsh-span-3"><app-dsh-skeleton label="Carregando indicador" [lines]="1" style="--dsh-skel-height: 130px" /></div>
            }
            <div class="dsh-span-6"><app-dsh-skeleton label="Carregando gráfico mensal" [lines]="3" style="--dsh-skel-height: 300px" /></div>
            <div class="dsh-span-6"><app-dsh-skeleton label="Carregando evolução" [lines]="3" style="--dsh-skel-height: 300px" /></div>
          </div>
        }
      </section>

      <!-- Quem vende, Onde vende e Curva ABC diferidos: só carregam (JS e dados) ao entrar na viewport.
           Cada placeholder reproduz a geometria final (título + colunas) para não haver salto de layout. -->
      @defer (on viewport) {
        <app-dsh-who-section />
      } @placeholder {
        <section class="dsh-section dsh-defer-placeholder" aria-label="Quem vende">
          <h2 class="dsh-section__title">Quem vende</h2>
          <div class="dsh-grid">
            <div class="dsh-span-6"><app-dsh-skeleton label="Carregando ranking de vendedores" [lines]="6" style="--dsh-skel-height: 560px" /></div>
            <div class="dsh-span-6"><app-dsh-skeleton label="Carregando ranking de fornecedores" [lines]="6" style="--dsh-skel-height: 560px" /></div>
          </div>
        </section>
      }

      @defer (on viewport) {
        <app-dsh-where-section />
      } @placeholder {
        <section class="dsh-section dsh-defer-placeholder" aria-label="Onde vende">
          <h2 class="dsh-section__title">Onde vende</h2>
          <div class="dsh-card dsh-map-skeleton" role="status" aria-busy="true">
            <span class="dsh-sr-only">Carregando mapa de vendas</span>
            <span class="skeleton-box dsh-skel is-title"></span>
            <div class="dsh-map-skeleton__layout" aria-hidden="true">
              <span class="skeleton-box dsh-skel is-block dsh-map-skeleton__map"></span>
              <div class="dsh-map-skeleton__list">
                <span class="skeleton-box dsh-skel is-row"></span>
                <span class="skeleton-box dsh-skel is-row"></span>
                <span class="skeleton-box dsh-skel is-row"></span>
                <span class="skeleton-box dsh-skel is-row"></span>
              </div>
            </div>
          </div>
        </section>
      }

      @defer (on viewport) {
        <app-dsh-abc-section />
      } @placeholder {
        <section class="dsh-section dsh-defer-placeholder" aria-label="Curva ABC">
          <h2 class="dsh-section__title">Curva ABC</h2>
          <div class="dsh-grid">
            <div class="dsh-span-12"><app-dsh-skeleton label="Carregando curva ABC de produtos" [lines]="6" style="--dsh-skel-height: 600px" /></div>
            <div class="dsh-span-12"><app-dsh-skeleton label="Carregando curva ABC de clientes" [lines]="6" style="--dsh-skel-height: 600px" /></div>
          </div>
        </section>
      }
    </div>

    @if (store.isPeopleOpen()) {
      <app-dsh-orders-people-modal [block]="store.ordersByPerson()" [reference]="store.peopleReference()" (retry)="store.loadPeople()" (closed)="store.closePeople()" />
    }

    @if (store.detailMetric(); as metric) {
      <app-dsh-kpi-detail-modal
        [metric]="metric"
        [title]="detailTitle()"
        [block]="store.detail()"
        [summary]="detailSummary()"
        [period]="store.period()"
        (retry)="store.retryDetail()"
        (closed)="store.closeDetail()"
      />
    }
  `,
})
export class DashboardPageComponent implements OnInit {
  protected readonly store = inject(DashboardStore);
  private readonly prefetcher = inject(DataPrefetcherService);
  private readonly httpClient = inject(HttpClient, { optional: true });
  private readonly injector = inject(Injector);
  private prefetchScheduled = false;
  protected readonly help = DASHBOARD_HELP;
  protected readonly kpiSkeletons = [0, 1, 2, 3, 4];

  constructor() {
    effect(() => {
      const hasAboveFoldData = Boolean(this.store.today().data || this.store.overview().data);
      if (hasAboveFoldData && !this.prefetchScheduled && this.httpClient) {
        this.prefetchScheduled = true;
        const inventoryService = this.injector.get(InventoryService);
        const analyticsService = this.injector.get(AnalyticsService);
        const financeService = this.injector.get(FinanceService);
        this.prefetcher.scheduleIdlePrefetch([
          () => inventoryService.getSuppliers(),
          () => analyticsService.getCatalogProducts(),
          () => financeService.getCashFlow(),
        ]);
      }
    });
  }

  protected readonly updatedLabel = computed(() => {
    const at = this.store.today().updatedAt;
    return at ? formatClock(at) : null;
  });
  /** Pedidos em aberto a faturar, só quando o período filtrado inclui hoje (data de referência = hoje). */
  protected readonly periodToInvoice = computed(() => {
    if (this.store.referenceDate() !== this.store.maxDate()) return null;
    const value = this.store.today().data?.openOrders.value ?? 0;
    return value > 0 ? value : null;
  });
  protected readonly isRefreshing = computed(() => this.store.today().isLoading || this.store.overview().isLoading);
  protected readonly businessEnd = computed(() => this.store.todayMeta()?.businessHours?.end ?? DEFAULT_BUSINESS_HOURS.end);

  protected readonly monthMarginPct = computed(() =>
    this.store.period() === 'MES' ? (this.store.overview().data?.kpis.grossMarginPct.value ?? null) : null,
  );
  protected readonly kpiCards = computed(() => {
    const data = this.store.overview().data;
    return data ? buildKpiCards(data.kpis, this.store.period(), data.monthly) : [];
  });
  /** Demais KPIs (após a margem): ficam numa linha própria de colunas iguais. */
  protected readonly kpiRest = computed(() => this.kpiCards().slice(1));
  protected readonly missingGoalMonths = computed(() => countMonthsWithoutGoal(this.store.overview().data?.monthly ?? []));
  protected readonly isPeriodEmpty = computed(() => {
    const kpis = this.store.overview().data?.kpis;
    return !!kpis && (kpis.revenue.value ?? 0) === 0 && (kpis.orders.value ?? 0) === 0;
  });
  protected readonly emptyTitle = computed(() => {
    const ref = this.store.overviewReference();
    if (!ref) return 'Nenhuma venda no período';
    return ref.start === ref.end
      ? `Nenhuma venda em ${formatDayMonth(ref.start)}`
      : `Nenhuma venda entre ${formatDayMonth(ref.start)} e ${formatDayMonth(ref.end)}`;
  });

  /** Sem nada faturado nem a faturar: a cascata de zeros dá lugar a um estado vazio (Design Plan §4). */
  protected readonly isTodayEmpty = computed(() => {
    const forecast = this.store.today().data?.forecast;
    return !!forecast && forecast.invoiced === 0 && forecast.toInvoice === 0;
  });

  protected readonly detailTitle = computed(() => {
    const metric = this.store.detailMetric();
    return metric ? buildDetailTitle(metric, this.store.period(), this.store.detailReference()) : '';
  });
  protected readonly detailSummary = computed(() => {
    const metric = this.store.detailMetric();
    const kpis = this.store.overview().data?.kpis;
    return metric && kpis ? kpis[metric] : null;
  });

  ngOnInit(): void {
    this.store.init();
  }
}
