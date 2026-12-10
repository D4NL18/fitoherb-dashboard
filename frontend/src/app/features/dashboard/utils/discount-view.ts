/**
 * Visão derivada da tabela "Desconto por vendedor" (P-191): ordenação, escala das barras e destaque acima do limite.
 */
import { SellerDiscount } from '../models/dashboard.models';

const PERCENT = 100;
const SCALE_HEADROOM = 1.25;
const MIN_SCALE = 0.05;

export interface SellerDiscountRow extends SellerDiscount {
  position: number;
  barPct: number;
  isOverLimit: boolean;
}

export interface DiscountTableView {
  rows: SellerDiscountRow[];
  limitMarkerPct: number;
}

/** `limitPct` em pontos percentuais (30 = 30%). Ordena por desconto em R$ decrescente. */
export function buildDiscountTable(rows: SellerDiscount[], limitPct: number): DiscountTableView {
  const sorted = [...rows].sort((a, b) => b.discount - a.discount);
  const limitFraction = limitPct / PERCENT;
  const highest = sorted.reduce((acc, r) => Math.max(acc, r.discountPct ?? 0), 0);
  const scale = Math.max(limitFraction, highest, MIN_SCALE) * SCALE_HEADROOM;
  return {
    rows: sorted.map((r, i) => ({
      ...r,
      position: i + 1,
      barPct: Math.min(((r.discountPct ?? 0) / scale) * PERCENT, PERCENT),
      isOverLimit: (r.discountPct ?? 0) > limitFraction,
    })),
    limitMarkerPct: Math.min((limitFraction / scale) * PERCENT, PERCENT),
  };
}
