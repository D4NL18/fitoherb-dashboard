/**
 * Monta os cartões de KPI do período (Design Plan §3.7) a partir de `OverviewData`: textos formatados, comparativos
 * (% ou p.p. para margem) e série de sparkline quando a API a fornece. Lógica pura para manter o card "burro".
 */
import { Comparison, DashboardPeriod, MonthlyRevenuePoint, OverviewKpis, SeriesMetric } from '../models/dashboard.models';
import { DeltaView, buildDelta, lastYearLabel, previousLabel } from './delta';
import { formatCompactMoney, formatInteger, formatMoney, formatOneDecimal, formatPercent } from './dashboard-format';
import { DashboardHelpKey } from './dashboard-help-copy';

export interface KpiFootnote {
  label: string;
  value: string;
  detail?: string;
}

export interface KpiCardView {
  key: 'margin' | 'orders' | 'avgTicket' | 'customers' | 'ordersPerCustomer' | 'skusPerOrder';
  title: string;
  /** `null` quando o indicador é autoexplicativo e dispensa o ⓘ. */
  helpKey: DashboardHelpKey | null;
  /** `null` para o cartão de pedidos, que abre o modal por pessoa em vez da série temporal. */
  metric: SeriesMetric | null;
  valueText: string;
  secondaryText: string | null;
  deltas: (DeltaView | null)[];
  sparkline: (number | null)[] | null;
  footnote?: KpiFootnote | null;
}

function deltasFor(comparison: Comparison, period: DashboardPeriod, kind: 'pct' | 'pp'): (DeltaView | null)[] {
  const label = previousLabel(period);
  return [
    label ? buildDelta(comparison.previous, label, { kind, period }) : null,
    buildDelta(comparison.lastYear, lastYearLabel(comparison.lastYear), { kind, period }),
  ];
}

/** Sparkline de margem % por mês (única série disponível no `overview` além do faturamento). */
export function marginSparkline(monthly: MonthlyRevenuePoint[]): number[] | null {
  const values = monthly.flatMap((m) => (m.marginPct === null ? [] : [m.marginPct]));
  return values.length >= 2 ? values : null;
}

function bonusFootnote(kpis: OverviewKpis): KpiFootnote | null {
  const bonuses = kpis.supplierBonuses ?? 0;
  if (bonuses > 0 && kpis.grossMarginWithBonusesPct != null) {
    return {
      label: 'Com bonificações',
      value: formatPercent(kpis.grossMarginWithBonusesPct),
      detail: `+${formatCompactMoney(bonuses)}`,
    };
  }
  return { label: 'Com bonificações', value: '—', detail: 'sem entradas no período' };
}

export function buildKpiCards(kpis: OverviewKpis, period: DashboardPeriod, monthly: MonthlyRevenuePoint[]): KpiCardView[] {
  return [
    {
      key: 'margin',
      title: 'Margem bruta',
      helpKey: 'marginKpi',
      metric: 'grossMargin',
      valueText: formatMoney(kpis.grossMargin.value),
      secondaryText: formatPercent(kpis.grossMarginPct.value),
      deltas: deltasFor(kpis.grossMarginPct, period, 'pp'),
      sparkline: marginSparkline(monthly),
      footnote: bonusFootnote(kpis),
    },
    {
      key: 'avgTicket',
      title: 'Ticket médio',
      helpKey: null,
      metric: 'avgTicket',
      valueText: formatMoney(kpis.avgTicket.value),
      secondaryText: null,
      deltas: deltasFor(kpis.avgTicket, period, 'pct'),
      sparkline: null,
    },
    {
      key: 'customers',
      title: 'Clientes',
      helpKey: null,
      metric: 'customers',
      valueText: formatInteger(kpis.customers.value),
      secondaryText: null,
      deltas: deltasFor(kpis.customers, period, 'pct'),
      sparkline: null,
    },
    {
      key: 'orders',
      title: 'Pedidos',
      helpKey: null,
      metric: null,
      valueText: formatInteger(kpis.orders.value),
      secondaryText: null,
      deltas: deltasFor(kpis.orders, period, 'pct'),
      sparkline: null,
    },
    {
      key: 'ordersPerCustomer',
      title: 'Pedidos por cliente',
      helpKey: 'ordersPerCustomer',
      metric: 'ordersPerCustomer',
      valueText: formatOneDecimal(kpis.ordersPerCustomer.value),
      secondaryText: null,
      deltas: deltasFor(kpis.ordersPerCustomer, period, 'pct'),
      sparkline: null,
    },
    {
      key: 'skusPerOrder',
      title: 'Mix por pedido',
      helpKey: 'mix',
      metric: 'skusPerOrder',
      valueText: `${formatOneDecimal(kpis.skusPerOrder.value)} SKUs`,
      secondaryText: null,
      deltas: deltasFor(kpis.skusPerOrder, period, 'pct'),
      sparkline: null,
    },
  ];
}
