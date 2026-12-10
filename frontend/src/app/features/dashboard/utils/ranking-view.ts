/**
 * Visão dos rankings (P-184): barra proporcional ao líder, participação e variação anual por linha.
 */
import { RankingItem } from '../models/dashboard.models';
import { normalizeText } from './text-search';

const FULL = 100;

export interface RankingRowView {
  item: RankingItem;
  barPct: number;
}

/** Barra proporcional ao líder (primeiro faturamento positivo). */
export function buildRankingRows(items: RankingItem[]): RankingRowView[] {
  const leader = items.reduce((acc, i) => Math.max(acc, i.revenue), 0);
  return items.map((item) => ({ item, barPct: leader > 0 ? (item.revenue / leader) * FULL : 0 }));
}

/** Filtro por nome sem acento/caixa (busca do modal "Ver todos"). */
export function filterRanking(rows: RankingRowView[], query: string): RankingRowView[] {
  const needle = normalizeText(query.trim());
  return needle ? rows.filter((r) => normalizeText(r.item.name).includes(needle)) : rows;
}
