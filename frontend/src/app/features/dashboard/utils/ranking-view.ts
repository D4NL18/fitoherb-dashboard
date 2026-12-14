/**
 * Visão dos rankings (P-184): barra proporcional ao líder, participação e variação anual por linha.
 */
import { RankingItem } from '../models/dashboard.models';
import { normalizeText } from './text-search';

const FULL = 100;

export interface RankingRowView {
  item: RankingItem;
  /** Largura da barra (0–100). */
  barPct: number;
  /** Modo meta: fração da meta atingida (pode passar de 1); null = sem meta. Ausente no modo "proporcional ao líder". */
  goalPct?: number | null;
  /** Modo meta: meta batida (barra cheia, destaque). */
  reachedGoal?: boolean;
}

/**
 * Barra do ranking. Sem `byGoal` (fornecedores): proporcional ao líder (primeiro faturamento positivo).
 * Com `byGoal` (vendedores): 100% da barra = meta do vendedor no período; sem meta, a barra fica vazia.
 */
export function buildRankingRows(items: RankingItem[], byGoal = false): RankingRowView[] {
  if (byGoal) {
    return items.map((item) => {
      const goalPct = item.goalPct ?? null;
      return {
        item,
        goalPct,
        barPct: goalPct === null ? 0 : Math.min(goalPct * FULL, FULL),
        reachedGoal: goalPct !== null && goalPct >= 1,
      };
    });
  }
  const leader = items.reduce((acc, i) => Math.max(acc, i.revenue), 0);
  return items.map((item) => ({ item, barPct: leader > 0 ? (item.revenue / leader) * FULL : 0 }));
}

/** Filtro por nome sem acento/caixa (busca do modal "Ver todos"). */
export function filterRanking(rows: RankingRowView[], query: string): RankingRowView[] {
  const needle = normalizeText(query.trim());
  return needle ? rows.filter((r) => normalizeText(r.item.name).includes(needle)) : rows;
}
