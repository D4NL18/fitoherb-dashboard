/**
 * Visão do card Faturamento + Meta (P-185): rótulo por período, barra de progresso, marcador "esperado até hoje",
 * quanto falta e meta diária. Lógica pura para manter o card visual "burro".
 */
import { DashboardPeriod, GoalSource, MonthlyRevenuePoint, OverviewGoal } from '../models/dashboard.models';
import { monthName } from './dashboard-dates';

const FULL = 100;

export interface GoalView {
  hasGoal: boolean;
  label: string;
  /** Texto de origem: "meta ERP" quando vem das metas dos vendedores. */
  sourceLabel: string | null;
  isErp: boolean;
  barPct: number;
  expectedPct: number | null;
  remaining: number;
  workdaysLeft: number;
  dailyGoal: number | null;
  missingMonths: number;
  ctaLabel: string;
}

const PERIOD_GOAL_LABEL: Record<Exclude<DashboardPeriod, 'MES'>, string> = {
  DIA: 'Meta do dia',
  SEMANA: 'Meta da semana',
  ANO: 'Meta do ano',
};

const SOURCE_LABEL: Record<GoalSource, string | null> = {
  DASHBOARD: null,
  ERP_SELLERS: 'meta ERP',
  NONE: null,
};

/** Quantos meses (do ano de referência, já iniciados) não têm meta: aviso "N meses sem meta" no filtro Ano. */
export function countMonthsWithoutGoal(monthly: MonthlyRevenuePoint[]): number {
  return monthly.filter((m) => m.revenue !== null && m.goal === null).length;
}

export function buildGoalView(goal: OverviewGoal, period: DashboardPeriod, referenceDate: string, missingMonths: number): GoalView {
  const month = monthName(referenceDate.slice(0, 7));
  const hasGoal = goal.source !== 'NONE' && goal.value !== null;
  const value = goal.value ?? 0;
  return {
    hasGoal,
    label: period === 'MES' ? `Meta de ${month}` : PERIOD_GOAL_LABEL[period],
    sourceLabel: SOURCE_LABEL[goal.source],
    isErp: goal.source === 'ERP_SELLERS',
    barPct: Math.min(Math.max((goal.achievedPct ?? 0) * FULL, 0), FULL),
    expectedPct: goal.expectedPctToDate === null ? null : Math.min(Math.max(goal.expectedPctToDate * FULL, 0), FULL),
    remaining: Math.max(value - goal.achieved, 0),
    workdaysLeft: goal.workdaysLeft,
    dailyGoal: goal.dailyGoal,
    missingMonths: period === 'ANO' ? missingMonths : 0,
    ctaLabel: `Definir meta de ${month}`,
  };
}
