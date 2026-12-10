/**
 * Frase de comparação do filtro de período (Design Plan §3.1): deixa explícita a regra "mesmo dia" (P-175/P-176).
 * Ex.: "comparando com 01–09 nov e 01–09 dez 2025".
 */
import { Comparison, DashboardPeriod } from '../models/dashboard.models';
import { formatRangeShort } from './dashboard-dates';

/** Gera a frase a partir do `Comparison` de faturamento; `null` quando ainda não há dados. */
export function buildComparisonPhrase(period: DashboardPeriod, comparison: Comparison | null | undefined): string | null {
  if (!comparison) return null;
  const { previous, lastYear } = comparison;
  const hasPrevious = period !== 'ANO' && previous !== null;
  if (!hasPrevious && !lastYear) return null;

  const referenceYear = (lastYear?.end ?? previous?.end ?? '').slice(0, 4);
  const parts: string[] = [];
  if (hasPrevious && previous) {
    const showsYear = previous.end.slice(0, 4) !== String(Number(referenceYear) + (lastYear ? 1 : 0));
    parts.push(formatRangeShort(previous.start, previous.end, lastYear ? showsYear : true));
  }
  if (lastYear) parts.push(formatRangeShort(lastYear.start, lastYear.end, true));
  return `comparando com ${parts.join(' e ')}`;
}
