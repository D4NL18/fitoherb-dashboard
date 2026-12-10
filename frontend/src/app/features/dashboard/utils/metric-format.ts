/**
 * Rótulos e formatação por métrica de série (P-193): título do modal de detalhe, valores e linhas da tabela equivalente.
 */
import { DashboardPeriod, DashboardReference, SeriesData, SeriesGranularity, SeriesMetric, SeriesPoint } from '../models/dashboard.models';
import { MONTH_SHORT, formatDayMonth, parseIsoDate } from './dashboard-dates';
import { formatCompactMoney, formatInteger, formatMoney, formatOneDecimal, formatPercent } from './dashboard-format';

export const METRIC_LABEL: Record<SeriesMetric, string> = {
  revenue: 'Faturamento',
  grossMargin: 'Margem bruta',
  avgTicket: 'Ticket médio',
  customers: 'Clientes',
  ordersPerCustomer: 'Pedidos por cliente',
  skusPerOrder: 'Mix por pedido',
};

const MONEY_METRICS: readonly SeriesMetric[] = ['revenue', 'grossMargin', 'avgTicket'];

export function isMoneyMetric(metric: SeriesMetric): boolean {
  return MONEY_METRICS.includes(metric);
}

/** Valor completo (tabela, resumo). */
export function formatMetricValue(metric: SeriesMetric, value: number | null | undefined): string {
  if (isMoneyMetric(metric)) return formatMoney(value);
  return metric === 'customers' ? formatInteger(value) : formatOneDecimal(value);
}

/** Valor curto para eixos do gráfico (sem o prefixo "R$ " nos valores monetários). */
export function formatMetricTick(metric: SeriesMetric, value: number): string {
  if (isMoneyMetric(metric)) return formatCompactMoney(value).replace('R$ ', '');
  return metric === 'customers' ? formatInteger(value) : formatOneDecimal(value);
}

const pad2 = (n: number): string => String(n).padStart(2, '0');

/** Rótulo de linha: "2026-12-05" -> "05/12"; "2026-03" -> "mar/2026"; "9" -> "09h". */
export function formatSeriesRowLabel(label: string, granularity: SeriesGranularity): string {
  if (granularity === 'DAY') return /^\d{4}-\d{2}-\d{2}$/.test(label) ? formatDayMonth(label) : label;
  if (granularity === 'MONTH') {
    const match = /^(\d{4})-(\d{2})$/.exec(label);
    return match ? `${MONTH_SHORT[Number(match[2]) - 1]}/${match[1]}` : label;
  }
  return /^\d{1,2}/.test(label) ? `${pad2(Number(label.slice(0, 2)))}h` : label;
}

/** Título do modal: "Faturamento · Semana 08–09/12". */
export function buildDetailTitle(metric: SeriesMetric, period: DashboardPeriod, reference: DashboardReference | null): string {
  const label = METRIC_LABEL[metric];
  if (!reference) return label;
  const start = parseIsoDate(reference.start);
  const end = parseIsoDate(reference.end);
  if (!start || !end) return label;
  const endText = formatDayMonth(reference.end);
  switch (period) {
    case 'DIA':
      return `${label} · Dia ${endText}`;
    case 'SEMANA':
      return `${label} · Semana ${pad2(start.day)}–${endText}`;
    case 'MES':
      return `${label} · ${MONTH_SHORT[end.month - 1]}/${end.year}`;
    default:
      return `${label} · Ano ${end.year}`;
  }
}

export interface DetailRow {
  label: string;
  value: string;
  previous: string;
  deltaText: string;
  tone: 'positive' | 'negative' | 'neutral';
}

/** Tabela equivalente do gráfico: Rótulo · Valor · Anterior · Δ%. */
export function buildDetailRows(data: SeriesData): DetailRow[] {
  return data.points.map((p: SeriesPoint) => {
    const hasBase = p.value !== null && p.previous !== null && p.previous !== 0;
    const ratio = hasBase ? (p.value as number) / (p.previous as number) - 1 : null;
    return {
      label: formatSeriesRowLabel(p.label, data.granularity),
      value: formatMetricValue(data.metric, p.value),
      previous: formatMetricValue(data.metric, p.previous),
      deltaText: ratio === null ? '—' : `${ratio > 0 ? '▲' : ratio < 0 ? '▼' : '▬'} ${formatPercent(Math.abs(ratio))}`,
      tone: ratio === null || ratio === 0 ? 'neutral' : ratio > 0 ? 'positive' : 'negative',
    };
  });
}
