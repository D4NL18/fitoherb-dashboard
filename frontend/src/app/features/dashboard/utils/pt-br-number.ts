/**
 * Formatação numérica pt-BR própria do dashboard (milhar com ponto, decimal com vírgula, arredondamento meio para cima).
 * Mantida dentro da feature para que o dashboard não dependa de outra feature (Tendência de Vendas).
 */

/** Símbolo matemático de menos (U+2212). */
export const MINUS_SIGN = '\u2212';

const EMPTY = '—';
const CURRENCY_DECIMALS = 2;

/** Arredonda sobre a magnitude, com `.5` indo para cima (Half Up). */
export function roundHalfUp(value: number, decimals = 1): number {
  if (!Number.isFinite(value)) return 0;
  const factor = Math.pow(10, decimals);
  const sign = value < 0 ? -1 : 1;
  return (sign * Math.round(Math.abs(value) * factor * (1 + Number.EPSILON))) / factor;
}

/** Número com milhar '.' e decimal ',': 1234.5 -> "1.234,50" (com `decimals = 2`). */
export function formatDecimal(value: number | null | undefined, decimals = 0): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return EMPTY;
  const rounded = decimals > 0 ? roundHalfUp(value, decimals) : Math.round(value);
  const parts = Math.abs(rounded).toFixed(decimals).split('.');
  const intPart = Intl.NumberFormat('pt-BR', { useGrouping: true, maximumFractionDigits: 0 }).format(Number(parts[0]));
  const decPart = parts.length > 1 ? `,${parts[1]}` : '';
  return `${rounded < 0 ? MINUS_SIGN : ''}${intPart}${decPart}`;
}

/** Reais: "R$ 1.250,00" (negativo com U+2212 antes do R$). */
export function formatCurrency(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return EMPTY;
  const rounded = roundHalfUp(value, CURRENCY_DECIMALS);
  const body = formatDecimal(Math.abs(rounded), CURRENCY_DECIMALS);
  return rounded < 0 ? `${MINUS_SIGN}R$ ${body}` : `R$ ${body}`;
}
