/**
 * Visão derivada do card "Previsão do dia" (P-187): geometria da barra empilhada, selo de status e estado do expediente.
 * Lógica pura para manter o componente visual "burro".
 */
import { ForecastStatus, TodayForecast } from '../models/dashboard.models';

export type StatusTone = 'positive' | 'warning' | 'critical' | 'neutral';

export interface StatusView {
  label: string;
  tone: StatusTone;
  /** Classe global de tag (styles.scss). */
  tagClass: string;
}

export const FORECAST_STATUS_VIEW: Record<ForecastStatus, StatusView> = {
  ON_TRACK: { label: 'No caminho da meta', tone: 'positive', tagClass: 'tag-positive' },
  ATTENTION: { label: 'Atenção', tone: 'warning', tagClass: 'tag-warning' },
  BELOW: { label: 'Abaixo da meta', tone: 'critical', tagClass: 'tag-critical' },
  NO_GOAL: { label: 'Sem meta', tone: 'neutral', tagClass: 'tag-neutral' },
};

export interface ForecastBarView {
  invoicedPct: number;
  toInvoicePct: number;
  /** Posição do marcador da meta (0–100); `null` sem meta. */
  goalMarkerPct: number | null;
}

const FULL_SCALE = 100;

/**
 * A barra escala até 100% da maior grandeza (previsão ou meta): se a previsão ultrapassa a meta,
 * o marcador se desloca proporcionalmente (Design Plan §3.2).
 */
export function buildForecastBar(forecast: TodayForecast): ForecastBarView {
  const goal = forecast.dayGoal ?? 0;
  const scaleMax = Math.max(forecast.total, forecast.invoiced + forecast.toInvoice, goal);
  if (scaleMax <= 0) return { invoicedPct: 0, toInvoicePct: 0, goalMarkerPct: null };
  return {
    invoicedPct: (forecast.invoiced / scaleMax) * FULL_SCALE,
    toInvoicePct: (forecast.toInvoice / scaleMax) * FULL_SCALE,
    goalMarkerPct: goal > 0 ? (goal / scaleMax) * FULL_SCALE : null,
  };
}

export type WorkdayState = 'RUNNING' | 'NOT_STARTED' | 'NO_WORKDAY';

/** Antes das 08:00 o ritmo é nulo e restam todas as horas; fim de semana/sem expediente vem com 0 h restantes. */
export function resolveWorkdayState(forecast: TodayForecast): WorkdayState {
  if (forecast.pacePerHour !== null) return 'RUNNING';
  return forecast.hoursLeft > 0 ? 'NOT_STARTED' : 'NO_WORKDAY';
}

export const WORKDAY_STATE_LABEL: Record<Exclude<WorkdayState, 'RUNNING'>, string> = {
  NOT_STARTED: 'Expediente não iniciado',
  NO_WORKDAY: 'Sem expediente',
};
