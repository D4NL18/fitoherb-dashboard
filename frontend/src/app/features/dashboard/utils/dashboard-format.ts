/**
 * Formatadores pt-BR do Dashboard de Vendas: moeda cheia e compacta, percentuais, pontos percentuais e inteiros.
 * Funções puras reaproveitando o arredondamento "meio para cima" já usado em Tendência de Vendas.
 */
import {
  MINUS_SIGN,
  formatCurrency,
  formatDecimal,
  roundHalfUp,
} from './pt-br-number';
import { MILLION, THOUSAND } from './dashboard-constants';

const EMPTY = '—';
const PERCENT_FACTOR = 100;
const COMPACT_MILLION_DECIMALS = 2;
const COMPACT_THOUSAND_DECIMALS = 1;

const isNumber = (v: number | null | undefined): v is number => typeof v === 'number' && Number.isFinite(v);

/** Remove zeros finais da parte decimal ("4,80" -> "4,8"; "237,0" -> "237"). */
function trimTrailingZeros(text: string): string {
  if (!text.includes(',')) return text;
  let end = text.length;
  while (end > 0 && text[end - 1] === '0') end -= 1;
  if (end > 0 && text[end - 1] === ',') end -= 1;
  return text.slice(0, end);
}

/** Moeda cheia: "R$ 1.455,96". */
export function formatMoney(value: number | null | undefined): string {
  return isNumber(value) ? formatCurrency(value) : EMPTY;
}

/** Moeda compacta: "R$ 125,7 mil", "R$ 4,08 mi", "R$ 950". */
export function formatCompactMoney(value: number | null | undefined): string {
  if (!isNumber(value)) return EMPTY;
  const abs = Math.abs(value);
  const sign = value < 0 ? MINUS_SIGN : '';
  const roundsToMillion = roundHalfUp(abs / THOUSAND, COMPACT_THOUSAND_DECIMALS) >= THOUSAND;
  if (abs >= MILLION || roundsToMillion) {
    return `${sign}R$ ${trimTrailingZeros(formatDecimal(abs / MILLION, COMPACT_MILLION_DECIMALS))} mi`;
  }
  if (abs >= THOUSAND) {
    return `${sign}R$ ${trimTrailingZeros(formatDecimal(abs / THOUSAND, COMPACT_THOUSAND_DECIMALS))} mil`;
  }
  return `${sign}R$ ${formatDecimal(abs, 0)}`;
}

/** Moeda compacta com sinal explícito: "+R$ 134,6 mil" / "−R$ 12 mil". */
export function formatSignedCompactMoney(value: number | null | undefined): string {
  if (!isNumber(value)) return EMPTY;
  const body = formatCompactMoney(Math.abs(value));
  if (value === 0) return body;
  return value > 0 ? `+${body}` : `${MINUS_SIGN}${body}`;
}

/** Fração -> percentual: 0.3787 -> "37,9%" (1 casa por padrão). */
export function formatPercent(fraction: number | null | undefined, decimals = 1): string {
  return isNumber(fraction) ? `${formatDecimal(fraction * PERCENT_FACTOR, decimals)}%` : EMPTY;
}

/** Diferença de frações em pontos percentuais: 0.008 -> "0,8 p.p.". */
export function formatPercentPoints(fractionDelta: number | null | undefined, decimals = 1): string {
  return isNumber(fractionDelta) ? `${formatDecimal(fractionDelta * PERCENT_FACTOR, decimals)} p.p.` : EMPTY;
}

export function formatInteger(value: number | null | undefined): string {
  return isNumber(value) ? formatDecimal(value, 0) : EMPTY;
}

export function formatOneDecimal(value: number | null | undefined): string {
  return isNumber(value) ? formatDecimal(value, 1) : EMPTY;
}

/** Horas decimais: 2 -> "2,0 h". */
export function formatHours(hours: number | null | undefined): string {
  return isNumber(hours) ? `${formatDecimal(hours, 1)} h` : EMPTY;
}

/** Moeda por hora: "R$ 32,8 mil/h". */
export function formatPerHour(value: number | null | undefined): string {
  return isNumber(value) ? `${formatCompactMoney(value)}/h` : EMPTY;
}

/** Texto por extenso de moeda para leitores de tela: "1.234.567,89 reais". */
export function spokenMoney(value: number | null | undefined): string {
  return isNumber(value) ? `${formatDecimal(value, 2)} reais` : 'sem valor';
}
