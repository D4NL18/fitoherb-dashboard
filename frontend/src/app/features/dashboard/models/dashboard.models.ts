/**
 * Tipos do contrato REST do Dashboard de Vendas (`/api/v1/dashboard/*`, api_contracts/dashboard-vendas.md v1.2.0).
 * Moeda em R$ (number, 2 casas) e percentuais em fração (0.3787 = 37,87%). Regras P-174..P-193.
 */

/** Períodos do filtro global (P-174). */
export type DashboardPeriod = 'DIA' | 'SEMANA' | 'MES' | 'ANO';

export const DASHBOARD_PERIODS: readonly DashboardPeriod[] = ['DIA', 'SEMANA', 'MES', 'ANO'];

export const DEFAULT_DASHBOARD_PERIOD: DashboardPeriod = 'MES';

/** Selo da previsão do dia (P-187). */
export type ForecastStatus = 'ON_TRACK' | 'ATTENTION' | 'BELOW' | 'NO_GOAL';

/** Origem da meta exibida (P-185). */
export type GoalSource = 'DASHBOARD' | 'ERP_SELLERS' | 'NONE';

/** Etapas conhecidas de pedidos em aberto (D-01; o backend pode enviar outras). */
export type OpenOrderStage = 'DIGITACAO' | 'ANALISE' | 'SEPARACAO' | 'EM_SEPARACAO' | 'FATURAMENTO' | string;

export type SeriesMetric = 'revenue' | 'grossMargin' | 'avgTicket' | 'customers' | 'ordersPerCustomer' | 'skusPerOrder';

export type SeriesGranularity = 'HOUR' | 'DAY' | 'MONTH';

export type RankingDimension = 'SELLER' | 'SUPPLIER';

export type AbcKind = 'products' | 'customers';

export type AbcClass = 'A' | 'B' | 'C';

export type DashboardErrorCode = 'DSH-001' | 'DSH-002' | 'DSH-003' | 'DSH-004' | 'DSH-005' | 'DSH-006';

/** Envelope padrão `{ data, meta }`. */
export interface DashboardEnvelope<TData, TMeta = DashboardMeta> {
  data: TData;
  meta: TMeta;
}

export interface DashboardReference {
  period: DashboardPeriod;
  date: string;
  start: string;
  end: string;
}

export interface DashboardMeta {
  generatedAt: string;
  cacheAgeSeconds: number;
  reference?: DashboardReference;
}

export interface BusinessHours {
  start: string;
  end: string;
}

export interface TodayMeta extends DashboardMeta {
  businessHours?: BusinessHours;
}

/** Comparação de um período com o anterior e o ano anterior (P-175, P-176). */
export interface ComparisonDelta {
  value: number;
  deltaAbs: number;
  deltaPct: number | null;
  start: string;
  end: string;
}

export interface Comparison {
  value: number | null;
  previous: ComparisonDelta | null;
  lastYear: ComparisonDelta | null;
}

// ---------------------------------------------------------------- /today

export interface TodayForecast {
  invoiced: number;
  toInvoice: number;
  total: number;
  dayGoal: number | null;
  invoicedGoalPct: number | null;
  totalGoalPct: number | null;
  status: ForecastStatus;
  pacePerHour: number | null;
  projection18h: number | null;
  projection18hGoalPct: number | null;
  hoursLeft: number;
}

export interface TodayInvoices {
  count: number;
  invoicedValue: number;
}

export interface OpenOrderStageCount {
  stage: OpenOrderStage;
  label: string;
  count: number;
}

/** Pedido de hoje em fluxo (`GET /orders/open`): cliente, vendedor e quem fez cada etapa. */
export interface OpenOrderItem {
  number: number;
  stage: OpenOrderStage;
  customer: string;
  seller: string;
  operator: string | null;
  separator: string | null;
  checker: string | null;
  packer: string | null;
  total: number;
  /** HH:MM do início quando é do próprio dia. */
  startedAt: string | null;
}

export interface OpenOrderStageSummary {
  stage: OpenOrderStage;
  label: string;
  count: number;
  total: number;
}

export interface OpenOrdersData {
  stages: OpenOrderStageSummary[];
  orders: OpenOrderItem[];
}

/** Pedidos de hoje por pessoa e papel (`GET /orders/people`). */
export interface PersonOrders {
  name: string;
  orders: number;
  total: number;
}

export interface PeopleRole {
  role: 'OPERATOR' | 'SELLER' | 'SEPARATOR' | 'CHECKER' | 'PACKER';
  label: string;
  people: PersonOrders[];
}

export interface PeopleData {
  roles: PeopleRole[];
}

export interface TodayOpenOrders {
  count: number;
  value: number;
  byStage: OpenOrderStageCount[];
}

export interface TodayComposition {
  grossSales: number;
  discounts: number;
  discountPct: number | null;
  icmsSt: number;
  netSales: number;
  promoSales: number;
  promoPct: number | null;
  cmv: number;
  cmvPct: number | null;
  icmsCost: number;
  spread: number;
  grossMargin: number;
  grossMarginPct: number | null;
}

export interface SellerDiscount {
  seller: string;
  revenue: number;
  discount: number;
  discountPct: number | null;
  promoSales: number;
  promoPct: number | null;
}

export interface TodayData {
  forecast: TodayForecast;
  invoices: TodayInvoices;
  openOrders: TodayOpenOrders;
  avgTicket: number | null;
  customersServed: number;
  composition: TodayComposition;
  discountBySeller: SellerDiscount[];
}

// ---------------------------------------------------------------- /overview

export interface OverviewKpis {
  revenue: Comparison;
  grossMargin: Comparison;
  grossMarginPct: Comparison;
  supplierBonuses?: number;
  grossMarginWithBonuses?: number | null;
  grossMarginWithBonusesPct?: number | null;
  avgTicket: Comparison;
  customers: Comparison;
  ordersPerCustomer: Comparison;
  skusPerOrder: Comparison;
  orders: Comparison;
}

export interface OverviewGoal {
  value: number | null;
  source: GoalSource;
  achieved: number;
  achievedPct: number | null;
  expectedPctToDate: number | null;
  workdaysLeft: number;
  dailyGoal: number | null;
  /** `true` no ANO quando há meses sem meta cadastrada (P-185, "meta incompleta"). */
  incomplete?: boolean;
}

export interface OverviewSeriesPoint {
  label: string;
  revenue: number | null;
  previous: number | null;
  lastYear: number | null;
  goalCumulative: number | null;
}

export interface MonthlyRevenuePoint {
  month: string;
  revenue: number | null;
  lastYear: number | null;
  goal: number | null;
  marginPct: number | null;
}

export interface OverviewData {
  kpis: OverviewKpis;
  goal: OverviewGoal;
  series: OverviewSeriesPoint[];
  monthly: MonthlyRevenuePoint[];
}

// ---------------------------------------------------------------- /series/{metric}

export interface SeriesPoint {
  label: string;
  value: number | null;
  previous: number | null;
  lastYear: number | null;
}

/** Ponto do gráfico agrupado (semana): `label` = primeiro dia, `end` = último dia (ISO). */
export interface ChartPoint extends SeriesPoint {
  end: string | null;
}

export interface SeriesData {
  metric: SeriesMetric;
  granularity: SeriesGranularity;
  /** Pontos da tabela (um por dia/hora/mês). */
  points: SeriesPoint[];
  /** No `MES` o gráfico agrupa por semana; nos demais períodos vem `null` e o gráfico usa `points`. */
  chartGranularity?: 'WEEK' | null;
  chartPoints?: ChartPoint[] | null;
}

// ---------------------------------------------------------------- /rankings

export interface RankingItem {
  rank: number;
  /** Pseudônimo opaco: serve só como chave de lista (`track`); nunca exibir nem usar como identificador do vendedor. */
  key: string;
  name: string;
  revenue: number;
  share: number;
  orders: number;
  lastYearDeltaPct: number | null;
  /** Só no ranking de vendedores: meta do período (null = sem meta cadastrada). */
  goal?: number | null;
  /** Só no ranking de vendedores: fração faturado / meta (0,75 = 75%; pode passar de 1). */
  goalPct?: number | null;
}

export interface RankingOthers {
  revenue: number;
  share: number;
  count: number;
}

export interface RankingData {
  items: RankingItem[];
  others: RankingOthers | null;
  total: number;
}

// ---------------------------------------------------------------- /cities

export interface CityItem {
  rank: number;
  city: string;
  uf: string;
  revenue: number;
  share: number;
  orders: number;
  lat: number | null;
  lng: number | null;
}

export interface UfShare {
  uf: string;
  share: number;
}

export interface CityTotals {
  cities: number;
  ufs: number;
  withoutCoords: number;
}

/** Praça de maior faturamento (o backend devolve só cidade, UF e participação). */
export interface TopCity {
  city: string;
  uf: string;
  share: number;
}

export interface CitiesData {
  items: CityItem[];
  ufs: UfShare[];
  totals: CityTotals;
  topCity: TopCity | null;
}

// ---------------------------------------------------------------- /abc/{kind}

export interface AbcItem {
  rank: number;
  code: string;
  name: string;
  supplier?: string | null;
  revenue: number;
  share: number;
  cumulativeShare: number;
  cls: AbcClass;
}

export interface AbcCounts {
  A: number;
  B: number;
  C: number;
}

export interface AbcData {
  items: AbcItem[];
  counts: AbcCounts;
  total: number;
}

export interface AbcMeta extends DashboardMeta {
  page: number;
  limit: number;
  totalItems: number;
}

export interface AbcQuery {
  q: string;
  cls: AbcClass | null;
}

// ---------------------------------------------------------------- /goals

export interface GoalItem {
  month: string;
  value: number;
  updatedAt: string;
  updatedBy: string;
}

export interface GoalsData {
  items: GoalItem[];
}

export interface GoalsMeta extends DashboardMeta {
  version?: string;
}

export interface SameMonthHistory {
  year: number;
  revenue: number;
  goal: number | null;
  achievedPct: number | null;
}

export interface PreviousMonthHistory {
  month: string;
  revenue: number;
  isPartial: boolean;
}

export type GoalSuggestionId = 'LY_PLUS' | 'LY_PLUS_15' | 'AVG3_PLUS' | 'ERP' | string;

export interface GoalSuggestion {
  id: GoalSuggestionId;
  label: string;
  pct: number | null;
  value: number;
}

export interface GoalSuggestionsData {
  month: string;
  history: {
    sameMonthPreviousYears: SameMonthHistory[];
    previousMonths: PreviousMonthHistory[];
  };
  erpSellersGoal: number | null;
  suggestions: GoalSuggestion[];
  /** Dias úteis do mês-alvo (extensão opcional do contrato; sem ele a UI estima só pelos dias de semana). */
  workdays?: number;
}

export interface GoalSaveRequest {
  value: number;
  expectedVersion?: string;
}

export interface GoalSaveData {
  month: string;
  value: number;
  updatedAt: string;
}

export interface GoalSaveMeta {
  version: string;
}

// ---------------------------------------------------------------- erros e estado de UI

export interface DashboardError {
  code: DashboardErrorCode | null;
  message: string;
  status: number;
  fields: string[];
}

/** Estado por bloco: um bloco com erro não derruba os outros (Design Plan §4). */
export interface BlockState<T> {
  isLoading: boolean;
  error: DashboardError | null;
  data: T | null;
  updatedAt: Date | null;
}

export function createBlockState<T>(): BlockState<T> {
  return { isLoading: false, error: null, data: null, updatedAt: null };
}

export interface AbcBlockState extends BlockState<AbcData> {
  query: AbcQuery;
  /** Página atual (1-based) da lista paginada no servidor. */
  page: number;
  totalItems: number;
}

export function createAbcBlockState(): AbcBlockState {
  return { ...createBlockState<AbcData>(), query: { q: '', cls: null }, page: 1, totalItems: 0 };
}

/** Faixa de datas ISO (YYYY-MM-DD) inclusiva. */
export interface DateRange {
  start: string;
  end: string;
}
