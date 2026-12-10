/**
 * Construção dos comparativos (▲/▼/▬) exibidos nos cards: rótulo curto, texto, tom e rótulo acessível.
 * Segue P-175/P-176: comparação "mesmo dia" com o período anterior e com o ano anterior.
 */
import { ComparisonDelta, DashboardPeriod } from '../models/dashboard.models';
import { DELTA_FLAT_PCT, DELTA_FLAT_PP } from './dashboard-constants';
import { isWeekend } from './dashboard-dates';
import { formatPercent, formatPercentPoints } from './dashboard-format';

export type DeltaTone = 'positive' | 'negative' | 'neutral';
export type DeltaArrow = '▲' | '▼' | '▬';
export type DeltaKind = 'pct' | 'pp';

export interface DeltaView {
  arrow: DeltaArrow;
  tone: DeltaTone;
  /** Texto principal: "12,2%" ou "0,8 p.p.". */
  text: string;
  /** Rótulo curto de comparação: "vs mês ant.". */
  label: string;
  /** Valor absoluto entre parênteses (ex.: "+R$ 134,6 mil"), quando aplicável. */
  absText: string | null;
  /** Nota para datas sem expediente (P-176). */
  note: string | null;
  ariaLabel: string;
}

export interface BuildDeltaOptions {
  kind?: DeltaKind;
  period?: DashboardPeriod;
  absFormatter?: ((value: number) => string) | null;
}

const NON_WORKING_NOTE = 'dia sem expediente';

/** Rótulo de comparação com o período anterior, por período (Design Plan §7). */
export function previousLabel(period: DashboardPeriod): string | null {
  switch (period) {
    case 'DIA':
    case 'MES':
      return 'vs mês ant.';
    case 'SEMANA':
      return 'vs sem. ant.';
    default:
      return null;
  }
}

/** Rótulo de comparação anual: "vs 2025" (ano da data comparada). */
export function lastYearLabel(delta: ComparisonDelta | null): string {
  return delta ? `vs ${delta.end.slice(0, 4)}` : 'vs ano ant.';
}

/** Converte um `ComparisonDelta` em visão de UI; `null` quando não há comparação (ex.: ANO sem MoM). */
export function buildDelta(
  delta: ComparisonDelta | null,
  label: string,
  options: BuildDeltaOptions = {},
): DeltaView | null {
  if (!delta) return null;
  const kind = options.kind ?? 'pct';
  const magnitude = kind === 'pp' ? delta.deltaAbs : delta.deltaPct;
  const isNonWorking = options.period === 'DIA' && isWeekend(delta.start);
  const absText = options.absFormatter ? options.absFormatter(delta.deltaAbs) : null;
  return buildDeltaFromMagnitude(magnitude, label, { kind, absText, note: isNonWorking ? NON_WORKING_NOTE : null });
}

export interface MagnitudeOptions {
  kind: DeltaKind;
  absText?: string | null;
  note?: string | null;
}

/** Visão de UI a partir de uma variação já calculada (fração ou diferença de frações, conforme `kind`). */
export function buildDeltaFromMagnitude(magnitude: number | null | undefined, label: string, options: MagnitudeOptions): DeltaView {
  const note = options.note ?? null;
  if (magnitude === null || magnitude === undefined) {
    return { arrow: '▬', tone: 'neutral', text: 'sem base', label, absText: null, note, ariaLabel: `Sem base de comparação ${label}` };
  }
  const flatThreshold = options.kind === 'pp' ? DELTA_FLAT_PP : DELTA_FLAT_PCT;
  const isFlat = Math.abs(magnitude) < flatThreshold;
  const arrow: DeltaArrow = isFlat ? '▬' : magnitude > 0 ? '▲' : '▼';
  const tone: DeltaTone = isFlat || note !== null ? 'neutral' : magnitude > 0 ? 'positive' : 'negative';
  const abs = Math.abs(magnitude);
  const text = options.kind === 'pp' ? formatPercentPoints(abs) : formatPercent(abs);
  const spoken = isFlat ? 'estável' : `${magnitude > 0 ? 'alta de' : 'queda de'} ${text}`;
  return {
    arrow,
    tone,
    text,
    label,
    absText: isFlat ? null : (options.absText ?? null),
    note,
    ariaLabel: `${spoken} ${label}${note ? `, ${note}` : ''}`,
  };
}
