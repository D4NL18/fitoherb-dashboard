/**
 * Fábricas de dados falsos do contrato do Dashboard de Vendas, usadas apenas pelos specs.
 * Tudo é sintético: vendedores `VENDEDOR 1..3` e valores arredondados, sem nenhum número igual a dados reais do ERP (LGPD, OBS-1).
 */
import {
  AbcData,
  AbcItem,
  CitiesData,
  Comparison,
  DashboardEnvelope,
  DashboardMeta,
  GoalSuggestionsData,
  OverviewData,
  RankingData,
  SeriesData,
  SeriesMetric,
  TodayData,
  TodayForecast,
} from '../models/dashboard.models';

export const META: DashboardMeta = { generatedAt: '2026-12-09T15:42:00-03:00', cacheAgeSeconds: 12 };

export function envelope<T>(data: T, meta: Partial<DashboardMeta> = {}): DashboardEnvelope<T> {
  return { data, meta: { ...META, ...meta } };
}

export function makeComparison(value: number, overrides: Partial<Comparison> = {}): Comparison {
  return {
    value,
    previous: { value: value * 0.9, deltaAbs: value * 0.1, deltaPct: 0.1111, start: '2026-11-01', end: '2026-11-09' },
    lastYear: { value: value * 0.8, deltaAbs: value * 0.2, deltaPct: 0.25, start: '2025-12-01', end: '2025-12-09' },
    ...overrides,
  };
}

export function makeForecast(overrides: Partial<TodayForecast> = {}): TodayForecast {
  return {
    invoiced: 180000,
    toInvoice: 100000,
    total: 280000,
    dayGoal: 140000,
    invoicedGoalPct: 1.2857,
    totalGoalPct: 2,
    status: 'ON_TRACK',
    pacePerHour: 30000,
    projection18h: 350000,
    projection18hGoalPct: 2.5,
    hoursLeft: 2,
    ...overrides,
  };
}

export function makeToday(overrides: Partial<TodayData> = {}): TodayData {
  return {
    forecast: makeForecast(),
    invoices: { count: 130, invoicedValue: 180000 },
    openOrders: {
      count: 50,
      value: 100000,
      byStage: [
        { stage: 'ANALISE', label: 'aguard. análise', count: 4 },
        { stage: 'SEPARACAO', label: 'aguard. separação', count: 10 },
      ],
    },
    avgTicket: 1400,
    customersServed: 110,
    composition: {
      grossSales: 300000,
      discounts: 15000,
      discountPct: 0.05,
      icmsSt: 50,
      netSales: 285000,
      promoSales: 140000,
      promoPct: 0.49,
      cmv: 180000,
      cmvPct: 0.63,
      icmsCost: 0,
      spread: 0,
      grossMargin: 105000,
      grossMarginPct: 0.37,
    },
    discountBySeller: [
      { seller: 'VENDEDOR 1', revenue: 40000, discount: 5000, discountPct: 0.11, promoSales: 20000, promoPct: 0.5 },
      { seller: 'VENDEDOR 2', revenue: 20000, discount: 9000, discountPct: 0.35, promoSales: 1000, promoPct: 0.05 },
      { seller: 'VENDEDOR 3', revenue: 10000, discount: 1000, discountPct: 0.09, promoSales: 2000, promoPct: 0.2 },
    ],
    ...overrides,
  };
}

export function makeOverview(overrides: Partial<OverviewData> = {}): OverviewData {
  return {
    kpis: {
      revenue: makeComparison(1234567.89),
      grossMargin: makeComparison(456789),
      grossMarginPct: {
        value: 0.37,
        previous: { value: 0.362, deltaAbs: 0.008, deltaPct: 0.022, start: '2026-11-01', end: '2026-11-09' },
        lastYear: { value: 0.382, deltaAbs: -0.012, deltaPct: -0.031, start: '2025-12-01', end: '2025-12-09' },
      },
      avgTicket: makeComparison(1402),
      customers: makeComparison(465),
      ordersPerCustomer: makeComparison(1.9),
      skusPerOrder: makeComparison(8.4),
      orders: makeComparison(880),
    },
    goal: {
      value: 4800000,
      source: 'DASHBOARD',
      achieved: 1234567.89,
      achievedPct: 0.257,
      expectedPctToDate: 0.333,
      workdaysLeft: 15,
      dailyGoal: 237000,
    },
    series: [
      { label: '2026-12-01', revenue: 100, previous: 80, lastYear: 70, goalCumulative: 200 },
      { label: '2026-12-02', revenue: 150, previous: 90, lastYear: 75, goalCumulative: 400 },
      { label: '2026-12-03', revenue: null, previous: 100, lastYear: 80, goalCumulative: 600 },
    ],
    monthly: Array.from({ length: 12 }, (_, i) => ({
      month: `2026-${String(i + 1).padStart(2, '0')}`,
      revenue: i < 11 ? 3_000_000 + i * 100_000 : 1_234_567,
      lastYear: 2_800_000,
      goal: 4_000_000,
      marginPct: 0.35 + i * 0.002,
    })),
    ...overrides,
  };
}

export function makeRanking(count = 12): RankingData {
  return {
    items: Array.from({ length: count }, (_, i) => ({
      rank: i + 1,
      key: `chave-opaca-${i + 1}`,
      name: `VENDEDOR ${i + 1}`,
      revenue: 125_700 - i * 8_000,
      share: 0.2 - i * 0.01,
      orders: 100 - i,
      lastYearDeltaPct: i % 2 === 0 ? 0.12 : -0.04,
    })),
    others: { revenue: 50_000, share: 0.05, count: 4 },
    total: 1_000_000,
  };
}

export function makeCities(): CitiesData {
  const salvador = { rank: 1, city: 'SALVADOR', uf: 'BA', revenue: 125_700, share: 0.16, orders: 104, lat: -12.97, lng: -38.5 };
  return {
    items: [
      salvador,
      { rank: 2, city: 'ARACAJU', uf: 'SE', revenue: 60_000, share: 0.06, orders: 40, lat: -10.91, lng: -37.07 },
      { rank: 3, city: 'LUGAR SEM COORDENADA', uf: 'BA', revenue: 5_000, share: 0.01, orders: 3, lat: null, lng: null },
    ],
    ufs: [
      { uf: 'BA', share: 0.94 },
      { uf: 'SE', share: 0.06 },
    ],
    totals: { cities: 3, ufs: 2, withoutCoords: 1 },
    topCity: salvador,
  };
}

export function makeAbcItems(count: number, offset = 0): AbcItem[] {
  return Array.from({ length: count }, (_, i) => ({
    rank: offset + i + 1,
    code: `P${offset + i + 1}`,
    name: `PRODUTO ${offset + i + 1}`,
    revenue: 10_000 - (offset + i) * 10,
    share: 0.01,
    cumulativeShare: Math.min(0.01 * (offset + i + 1), 1),
    cls: 'A',
  }));
}

export function makeAbc(count = 50, total = 120): AbcData {
  return { items: makeAbcItems(count), counts: { A: 211, B: 341, C: 464 }, total };
}

export function makeSuggestions(): GoalSuggestionsData {
  return {
    month: '2026-12',
    history: {
      sameMonthPreviousYears: [{ year: 2025, revenue: 3_710_000, goal: 3_330_000, achievedPct: 1.11 }],
      previousMonths: [
        { month: '2026-11', revenue: 4_520_000, isPartial: false },
        { month: '2026-10', revenue: 4_900_000, isPartial: false },
        { month: '2026-09', revenue: 4_610_000, isPartial: false },
      ],
    },
    erpSellersGoal: 3_360_000,
    suggestions: [
      { id: 'LY_PLUS', label: 'Ano anterior +10%', pct: 0.1, value: 4_081_000 },
      { id: 'AVG3_PLUS', label: 'Média 3 meses +5%', pct: 0.05, value: 4_960_000 },
      { id: 'ERP', label: 'Meta ERP (vendedores)', pct: null, value: 3_360_000 },
    ],
    workdays: 21,
  };
}

export function makeSeries(metric: SeriesMetric = 'revenue'): SeriesData {
  return {
    metric,
    granularity: 'DAY',
    points: [
      { label: '2026-12-01', value: 10, previous: 8, lastYear: null },
      { label: '2026-12-02', value: 12, previous: 9, lastYear: null },
    ],
  };
}
