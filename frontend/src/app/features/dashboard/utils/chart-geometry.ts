/**
 * Geometria pura dos gráficos SVG próprios do dashboard (sem biblioteca de gráficos):
 * barras mensais, evolução acumulada/por hora e sparkline. Os componentes apenas desenham o resultado.
 */
import { ChartPoint, DashboardPeriod, MonthlyRevenuePoint, OverviewSeriesPoint } from '../models/dashboard.models';
import { monthShort } from './dashboard-dates';
import { formatCompactMoney, formatPercent } from './dashboard-format';

export interface ChartLayout {
  width: number;
  height: number;
  left: number;
  right: number;
  top: number;
  bottom: number;
}

export const CHART_LAYOUT: ChartLayout = { width: 600, height: 240, left: 52, right: 12, top: 16, bottom: 28 };

const AXIS_TICKS = 4;
const NICE_STEPS = [1, 2, 2.5, 5, 10];
const GHOST_WIDTH_RATIO = 0.74;
const BAR_WIDTH_RATIO = 0.46;
const MAX_X_LABELS = 8;
const SPARK_EMPTY = '';

export interface AxisTick {
  y: number;
  label: string;
}

export interface XLabel {
  x: number;
  label: string;
  /** Segunda linha opcional (dia da semana em séries diárias). */
  sub?: string;
}

const WEEKDAY_SHORT = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'];

/** Dia da semana abreviado de uma data ISO (yyyy-mm-dd), sem fuso; `undefined` para rótulos que não são datas. */
export function weekdayShort(label: string): string | undefined {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(label)) return undefined;
  const [y, m, d] = label.split('-').map(Number);
  return WEEKDAY_SHORT[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
}

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Arredonda `max` para cima até um valor "redondo" (1, 2, 2.5, 5 × 10^n) para eixos legíveis. */
export function niceCeil(max: number): number {
  if (!Number.isFinite(max) || max <= 0) return 1;
  const exponent = Math.floor(Math.log10(max));
  const base = 10 ** exponent;
  const step = NICE_STEPS.find((s) => s * base >= max) ?? NICE_STEPS[NICE_STEPS.length - 1];
  return step * base;
}

export const plotWidth = (l: ChartLayout = CHART_LAYOUT): number => l.width - l.left - l.right;
export const plotHeight = (l: ChartLayout = CHART_LAYOUT): number => l.height - l.top - l.bottom;

/** Converte um valor em coordenada Y do SVG (0 na base do eixo). */
export function yFor(value: number, max: number, l: ChartLayout = CHART_LAYOUT): number {
  const ratio = max > 0 ? Math.min(Math.max(value / max, 0), 1) : 0;
  return l.top + plotHeight(l) * (1 - ratio);
}

const compactTick = (value: number): string => formatCompactMoney(value).replace('R$ ', '');

export function buildAxisTicks(
  max: number,
  l: ChartLayout = CHART_LAYOUT,
  formatTick: (value: number) => string = compactTick,
): AxisTick[] {
  return Array.from({ length: AXIS_TICKS + 1 }, (_, i) => {
    const value = (max / AXIS_TICKS) * i;
    return { y: yFor(value, max, l), label: formatTick(value) };
  });
}

const maxOf = (values: (number | null | undefined)[]): number =>
  values.reduce<number>((acc, v) => (typeof v === 'number' && v > acc ? v : acc), 0);

// ------------------------------------------------------------------ barras mensais

export interface MonthlyBarView {
  month: string;
  label: string;
  isCurrent: boolean;
  isFuture: boolean;
  ghost: Rect | null;
  bar: Rect | null;
  goalTick: { x1: number; x2: number; y: number } | null;
  hit: Rect;
  revenue: number | null;
  lastYear: number | null;
  goal: number | null;
  marginPct: number | null;
}

export interface MonthlyChartView {
  bars: MonthlyBarView[];
  ticks: AxisTick[];
  max: number;
}

export function buildMonthlyChart(
  points: MonthlyRevenuePoint[],
  currentMonth: string,
  l: ChartLayout = CHART_LAYOUT,
): MonthlyChartView {
  const max = niceCeil(maxOf(points.flatMap((p) => [p.revenue, p.lastYear, p.goal])));
  const slot = plotWidth(l) / Math.max(points.length, 1);
  const baseline = l.top + plotHeight(l);
  const rectFor = (value: number, slotX: number, ratio: number): Rect => {
    const width = slot * ratio;
    const y = yFor(value, max, l);
    return { x: slotX + (slot - width) / 2, y, width, height: baseline - y };
  };

  const bars = points.map((p, i): MonthlyBarView => {
    const slotX = l.left + slot * i;
    const goalWidth = slot * GHOST_WIDTH_RATIO;
    return {
      month: p.month,
      label: monthShort(p.month),
      isCurrent: p.month === currentMonth,
      isFuture: p.revenue === null,
      ghost: p.lastYear !== null && p.lastYear > 0 ? rectFor(p.lastYear, slotX, GHOST_WIDTH_RATIO) : null,
      bar: p.revenue !== null && p.revenue > 0 ? rectFor(p.revenue, slotX, BAR_WIDTH_RATIO) : null,
      goalTick:
        p.goal !== null && p.goal > 0
          ? { x1: slotX + (slot - goalWidth) / 2, x2: slotX + (slot + goalWidth) / 2, y: yFor(p.goal, max, l) }
          : null,
      hit: { x: slotX, y: l.top, width: slot, height: plotHeight(l) },
      revenue: p.revenue,
      lastYear: p.lastYear,
      goal: p.goal,
      marginPct: p.marginPct,
    };
  });
  return { bars, ticks: buildAxisTicks(max, l), max };
}

/** Texto acessível/tooltip de um mês: faturamento, ano anterior, meta e margem. */
export function describeMonthlyBar(bar: MonthlyBarView): string {
  const parts = [
    bar.revenue === null ? 'sem faturamento ainda' : `faturamento ${formatCompactMoney(bar.revenue)}`,
    `ano anterior ${formatCompactMoney(bar.lastYear)}`,
    bar.goal === null ? 'sem meta' : `meta ${formatCompactMoney(bar.goal)}`,
  ];
  if (bar.marginPct !== null) parts.push(`margem ${formatPercent(bar.marginPct)}`);
  return `${bar.label}: ${parts.join(', ')}`;
}

// ------------------------------------------------------------------ evolução no período

export type EvolutionMode = 'bars' | 'lines';

export interface EvolutionView {
  mode: EvolutionMode;
  ticks: AxisTick[];
  xLabels: XLabel[];
  current: string;
  previous: string;
  goal: string;
  bars: Rect[];
  previousBars: Rect[];
  max: number;
  isEmpty: boolean;
}

/** Rótulo curto de um ponto da série: "2026-12-05" -> "05", "2026-03" -> "mar", "09" -> "09h". */
export function seriesLabel(label: string): string {
  if (/^\d{4}-\d{2}-\d{2}$/.test(label)) return label.slice(8, 10);
  if (/^\d{4}-\d{2}$/.test(label)) return monthShort(label);
  if (/^\d{1,2}(:\d{2})?$/.test(label)) return `${label.slice(0, 2).padStart(2, '0')}h`;
  return label;
}

/** Acumula os valores; pontos sem dado (futuros) ficam `null` para a linha parar onde os dados terminam. */
function cumulative(values: (number | null)[]): (number | null)[] {
  let total = 0;
  return values.map((v) => {
    if (v === null) return null;
    total += v;
    return total;
  });
}

function pathFrom(points: { x: number; y: number }[]): string {
  return points.map((p, i) => `${i === 0 ? 'M' : 'L'}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(' ');
}

function lineFor(values: (number | null)[], xs: number[], max: number, l: ChartLayout): string {
  const points = values.flatMap((v, i) => (v === null ? [] : [{ x: xs[i], y: yFor(v, max, l) }]));
  return pathFrom(points);
}

/**
 * Em `DIA` vira barras por hora; nos demais períodos, linhas acumuladas (valor, meta e período anterior)
 * sobre o mesmo eixo X. `revenue`/`previous` da API são por ponto e acumulados aqui; `goalCumulative` já vem acumulado.
 */
export function buildEvolutionChart(
  series: OverviewSeriesPoint[],
  period: DashboardPeriod,
  l: ChartLayout = CHART_LAYOUT,
): EvolutionView {
  const count = series.length;
  const slot = plotWidth(l) / Math.max(count, 1);
  const xs = series.map((_, i) => (period === 'DIA' ? l.left + slot * (i + 0.5) : l.left + (count > 1 ? (plotWidth(l) * i) / (count - 1) : plotWidth(l) / 2)));
  const step = Math.max(1, Math.ceil(count / MAX_X_LABELS));
  const xLabels = series.flatMap((p, i) => (i % step === 0 ? [{ x: xs[i], label: seriesLabel(p.label) }] : []));
  const baseline = l.top + plotHeight(l);
  const isEmpty = series.every((p) => !p.revenue);

  if (period === 'DIA') {
    const max = niceCeil(maxOf(series.flatMap((p) => [p.revenue, p.previous])));
    const toRect = (value: number | null, i: number, ratio: number): Rect[] => {
      if (!value || value <= 0) return [];
      const width = slot * ratio;
      const y = yFor(value, max, l);
      return [{ x: xs[i] - width / 2, y, width, height: baseline - y }];
    };
    return {
      mode: 'bars',
      ticks: buildAxisTicks(max, l),
      xLabels,
      current: '',
      previous: '',
      goal: '',
      bars: series.flatMap((p, i) => toRect(p.revenue, i, BAR_WIDTH_RATIO)),
      previousBars: series.flatMap((p, i) => toRect(p.previous, i, GHOST_WIDTH_RATIO)),
      max,
      isEmpty,
    };
  }

  const current = cumulative(series.map((p) => p.revenue));
  const previous = cumulative(series.map((p) => p.previous));
  const goal = series.map((p) => p.goalCumulative);
  const max = niceCeil(maxOf([...current, ...previous, ...goal]));
  return {
    mode: 'lines',
    ticks: buildAxisTicks(max, l),
    xLabels,
    current: lineFor(current, xs, max, l),
    previous: lineFor(previous, xs, max, l),
    goal: lineFor(goal, xs, max, l),
    bars: [],
    previousBars: [],
    max,
    isEmpty,
  };
}

// ------------------------------------------------------------------ sparkline

/** Pontos `x,y` (para `<polyline>`) normalizados entre mínimo e máximo; vazio se há menos de 2 pontos. */
export function sparklinePoints(values: (number | null)[], width: number, height: number, padding: number): string {
  const numeric = values.filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  if (numeric.length < 2) return SPARK_EMPTY;
  const min = Math.min(...numeric);
  const range = Math.max(...numeric) - min || 1;
  const stepX = (width - padding * 2) / (numeric.length - 1);
  return numeric
    .map((v, i) => `${(padding + stepX * i).toFixed(1)},${(padding + (height - padding * 2) * (1 - (v - min) / range)).toFixed(1)}`)
    .join(' ');
}

// ------------------------------------------------------------------ série do modal de detalhe

export interface SeriesChartGroup {
  label: string;
  /** Barra do período atual (null quando o valor é 0 ou ausente). */
  current: Rect | null;
  /** Barra do período anterior, mais clara, ao lado da atual (null quando não há comparação). */
  previous: Rect | null;
  /** Faixa clicável/hover que cobre o ponto inteiro (dica com os valores). */
  hit: Rect;
  value: number | null;
  previousValue: number | null;
  /** Nem o período atual nem o anterior tiveram valor no ponto (ex.: fim de semana, feriado, dia sem nota). */
  isEmpty: boolean;
  /** Centro X do ponto, para o marcador de "sem movimento". */
  centerX: number;
}

export interface SeriesChartView {
  groups: SeriesChartGroup[];
  ticks: AxisTick[];
  xLabels: XLabel[];
  max: number;
}

/** Até este número de pontos, todos os rótulos do eixo X aparecem (ex.: dias de um mês parcial). */
const SERIES_ALL_LABELS_UP_TO = 16;

/** Barras agrupadas por ponto: atual (escura) ao lado do período anterior (clara) no mesmo eixo (modal, P-193). */
export function buildSeriesChart(
  points: { label: string; value: number | null; previous: number | null; sub?: string }[],
  formatTick: (value: number) => string,
  l: ChartLayout = CHART_LAYOUT,
): SeriesChartView {
  const max = niceCeil(maxOf(points.flatMap((p) => [p.value, p.previous])));
  const slot = plotWidth(l) / Math.max(points.length, 1);
  const baseline = l.top + plotHeight(l);
  const step = points.length <= SERIES_ALL_LABELS_UP_TO ? 1 : Math.max(1, Math.ceil(points.length / MAX_X_LABELS));
  const hasPrevious = points.some((p) => p.previous !== null);
  const groupWidth = slot * (hasPrevious ? 0.72 : BAR_WIDTH_RATIO);
  const barWidth = hasPrevious ? groupWidth / 2 - 1 : groupWidth;
  const bar = (value: number | null, x: number): Rect | null => {
    if (!value || value <= 0) return null;
    const y = yFor(value, max, l);
    return { x, y, width: barWidth, height: baseline - y };
  };
  return {
    groups: points.map((p, i) => {
      const start = l.left + slot * i + (slot - groupWidth) / 2;
      return {
        label: p.label,
        previous: hasPrevious ? bar(p.previous, start) : null,
        current: bar(p.value, hasPrevious ? start + groupWidth / 2 + 1 : start),
        hit: { x: l.left + slot * i, y: l.top, width: slot, height: plotHeight(l) },
        value: p.value,
        previousValue: p.previous,
        isEmpty: !(p.value && p.value > 0) && !(p.previous && p.previous > 0),
        centerX: l.left + slot * (i + 0.5),
      };
    }),
    ticks: buildAxisTicks(max, l, formatTick),
    xLabels: points.flatMap((p, i) =>
      i % step === 0 ? [{ x: l.left + slot * (i + 0.5), label: seriesLabel(p.label), sub: p.sub ?? (step === 1 ? weekdayShort(p.label) : undefined) }] : [],
    ),
    max,
  };
}

/** Pontos semanais do gráfico do `MES`: rótulo "01–06/12" e sub-rótulo "semana 1". */
export function weekChartPoints(points: ChartPoint[]): { label: string; value: number | null; previous: number | null; sub: string }[] {
  return points.map((p, i) => {
    const start = p.label.slice(8, 10);
    const end = (p.end ?? p.label).slice(8, 10);
    const month = (p.end ?? p.label).slice(5, 7);
    return {
      label: start === end ? `${start}/${month}` : `${start}–${end}/${month}`,
      value: p.value,
      previous: p.previous,
      sub: `semana ${i + 1}`,
    };
  });
}
