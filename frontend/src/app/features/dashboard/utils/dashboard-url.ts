/**
 * Sincronização do filtro global com a URL (`?p=MES&d=YYYY-MM-DD`, Design Plan §3.1).
 * Valores inválidos caem no padrão (MES / hoje) sem lançar erro.
 */
import { DASHBOARD_PERIODS, DEFAULT_DASHBOARD_PERIOD, DashboardPeriod } from '../models/dashboard.models';
import { isValidDashboardDate } from './dashboard-dates';

export interface DashboardFilterState {
  period: DashboardPeriod;
  date: string;
}

export interface RawFilterParams {
  p: string | null | undefined;
  d: string | null | undefined;
}

export function isDashboardPeriod(value: unknown): value is DashboardPeriod {
  return typeof value === 'string' && (DASHBOARD_PERIODS as readonly string[]).includes(value);
}

export function parseFilterParams(raw: RawFilterParams, today: string): DashboardFilterState {
  const period = isDashboardPeriod(raw.p) ? raw.p : DEFAULT_DASHBOARD_PERIOD;
  const date = typeof raw.d === 'string' && isValidDashboardDate(raw.d, today) ? raw.d : today;
  return { period, date };
}

export function toFilterQueryParams(state: DashboardFilterState): { p: DashboardPeriod; d: string } {
  return { p: state.period, d: state.date };
}
