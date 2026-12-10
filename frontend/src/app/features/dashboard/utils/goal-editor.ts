/**
 * Regras locais do modal de meta (P-185, P-188): sugestões com ±1 p.p., leitura/formatação do campo de moeda
 * e feedback "por dia útil". Funções puras, sem I/O.
 */
import { GoalSuggestion, GoalSuggestionsData } from '../models/dashboard.models';
import {
  GOAL_REFERENCE_ROWS,
  GOAL_SUGGESTION_MAX_PCT,
  GOAL_SUGGESTION_STEP,
  GOAL_VALUE_MAX,
} from './dashboard-constants';
import { monthLabel, monthShort, weekdaysInMonth } from './dashboard-dates';
import { formatCompactMoney, formatPercent } from './dashboard-format';
import { formatDecimal } from './pt-br-number';

const CENTS = 100;
const ROUND_PRECISION_EPSILON = 1e-9;

/** Sugestão com percentual ajustável (LY_PLUS, AVG3_PLUS...) — a de valor fixo (ERP) tem `pct = null`. */
export function isAdjustableSuggestion(suggestion: GoalSuggestion): boolean {
  return suggestion.pct !== null;
}

/** Valor base (sem o acréscimo) recuperado de `value / (1 + pct)`. */
export function suggestionBase(suggestion: GoalSuggestion): number {
  return suggestion.pct === null ? suggestion.value : suggestion.value / (1 + suggestion.pct);
}

const roundCents = (value: number): number => Math.round((value + ROUND_PRECISION_EPSILON) * CENTS) / CENTS;

/** Aplica ±1 p.p. recalculando localmente o valor (o percentual fica em [0%, 100%]). */
export function adjustSuggestion(suggestion: GoalSuggestion, direction: 1 | -1): GoalSuggestion {
  if (suggestion.pct === null) return suggestion;
  const base = suggestionBase(suggestion);
  const nextPct = Math.min(
    GOAL_SUGGESTION_MAX_PCT,
    Math.max(0, Math.round((suggestion.pct + direction * GOAL_SUGGESTION_STEP) * CENTS) / CENTS),
  );
  return { ...suggestion, pct: nextPct, value: roundCents(base * (1 + nextPct)) };
}

/** Rótulo do chip com o percentual vigente: "Ano anterior +10%" -> "Ano anterior +11%". */
export function suggestionLabel(suggestion: GoalSuggestion): string {
  if (suggestion.pct === null) return suggestion.label;
  const pctText = `+${formatDecimal(suggestion.pct * CENTS, 0)}%`;
  return suggestion.label.replace(/[+-]\s?\d+([.,]\d+)?\s?%/, pctText);
}

/**
 * Interpreta o texto digitado ("4.080.000,00", "4080000", "R$ 4,08") como número em R$.
 * Retorna `null` para texto vazio ou inválido.
 */
export function parseCurrencyInput(text: string): number | null {
  const cleaned = text.replace(/[^\d,.-]/g, '').trim();
  if (!cleaned) return null;
  const hasComma = cleaned.includes(',');
  const normalized = hasComma ? cleaned.replaceAll('.', '').replace(',', '.') : cleaned.replace(/\.(?=\d{3}(\D|$))/g, '');
  const value = Number(normalized);
  return Number.isFinite(value) ? value : null;
}

/** Texto do campo de moeda: 4080000 -> "4.080.000,00". */
export function formatCurrencyInput(value: number | null): string {
  return value === null ? '' : formatDecimal(value, 2);
}

export function isValidGoalValue(value: number | null): value is number {
  return value !== null && value > 0 && value <= GOAL_VALUE_MAX;
}

export interface GoalFeedback {
  workdays: number;
  perWorkday: number;
  isEstimate: boolean;
  vsLastYearPct: number | null;
}

/** Meta por dia útil e variação vs mesmo mês do ano anterior (Design Plan §3.10). */
export function buildGoalFeedback(value: number, month: string, data: GoalSuggestionsData | null): GoalFeedback {
  const apiWorkdays = data?.workdays;
  const workdays = typeof apiWorkdays === 'number' && apiWorkdays > 0 ? apiWorkdays : weekdaysInMonth(month);
  const targetYear = Number(month.slice(0, 4));
  const lastYear = data?.history.sameMonthPreviousYears.find((h) => h.year === targetYear - 1) ?? null;
  const vsLastYearPct = lastYear && lastYear.revenue > 0 ? value / lastYear.revenue - 1 : null;
  return {
    workdays,
    perWorkday: workdays > 0 ? value / workdays : 0,
    isEstimate: !(typeof apiWorkdays === 'number' && apiWorkdays > 0),
    vsLastYearPct,
  };
}

export interface GoalReferenceRow {
  label: string;
  value: string;
  note: string | null;
}

/**
 * Até 5 referências (Design Plan §3.10): mesmo mês dos anos anteriores, meses recentes e a meta ERP,
 * que sempre entra quando existir (reserva o último lugar).
 */
export function buildReferenceRows(data: GoalSuggestionsData): GoalReferenceRow[] {
  const sameMonth = data.history.sameMonthPreviousYears.map((h): GoalReferenceRow => {
    const goalNote = h.goal === null ? null : `meta ${formatCompactMoney(h.goal)}${h.achievedPct === null ? '' : ` · ${formatPercent(h.achievedPct, 0)}`}`;
    return { label: `${monthShort(data.month)}/${h.year}`.replace(/^./, (c) => c.toUpperCase()), value: formatCompactMoney(h.revenue), note: goalNote };
  });
  const recent = data.history.previousMonths.map(
    (m): GoalReferenceRow => ({ label: monthLabel(m.month), value: formatCompactMoney(m.revenue), note: m.isPartial ? 'parcial' : null }),
  );
  const erp: GoalReferenceRow[] =
    data.erpSellersGoal === null ? [] : [{ label: 'Meta dos vendedores (ERP)', value: formatCompactMoney(data.erpSellersGoal), note: null }];
  return [...sameMonth, ...recent].slice(0, GOAL_REFERENCE_ROWS - erp.length).concat(erp);
}
