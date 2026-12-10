/**
 * Utilitários puros de datas ISO (YYYY-MM-DD) e rótulos pt-BR do Dashboard de Vendas.
 * Trabalha em UTC para evitar deslocamentos de fuso; "hoje" respeita America/Bahia (P-174).
 */
import { DASHBOARD_MIN_DATE, DASHBOARD_TIME_ZONE, MONTHS_IN_YEAR } from './dashboard-constants';

export const MONTH_SHORT = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'] as const;
export const MONTH_LONG = [
  'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
  'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro',
] as const;

const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/;
const ISO_MONTH_RE = /^(\d{4})-(\d{2})$/;
const SATURDAY = 6;
const SUNDAY = 0;
const HOUR_GREETING_NIGHT = 18;
const HOUR_GREETING_AFTERNOON = 12;

export interface IsoParts {
  year: number;
  month: number;
  day: number;
}

export function parseIsoDate(iso: string | null | undefined): IsoParts | null {
  const match = typeof iso === 'string' ? ISO_DATE_RE.exec(iso) : null;
  if (!match) return null;
  const parts = { year: Number(match[1]), month: Number(match[2]), day: Number(match[3]) };
  const probe = new Date(Date.UTC(parts.year, parts.month - 1, parts.day));
  const isReal =
    probe.getUTCFullYear() === parts.year && probe.getUTCMonth() === parts.month - 1 && probe.getUTCDate() === parts.day;
  return isReal ? parts : null;
}

export function parseIsoMonth(iso: string | null | undefined): { year: number; month: number } | null {
  const match = typeof iso === 'string' ? ISO_MONTH_RE.exec(iso) : null;
  if (!match) return null;
  const month = Number(match[2]);
  return month >= 1 && month <= MONTHS_IN_YEAR ? { year: Number(match[1]), month } : null;
}

const pad2 = (n: number): string => String(n).padStart(2, '0');

export function toIsoDate(year: number, month: number, day: number): string {
  return `${year}-${pad2(month)}-${pad2(day)}`;
}

export function toIsoMonth(year: number, month: number): string {
  return `${year}-${pad2(month)}`;
}

/** "Hoje" no fuso de negócio (America/Bahia). */
export function todayIso(now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: DASHBOARD_TIME_ZONE,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(now);
  return parts;
}

export function hourInBusinessZone(now: Date = new Date()): number {
  const hour = new Intl.DateTimeFormat('en-GB', { timeZone: DASHBOARD_TIME_ZONE, hour: '2-digit', hourCycle: 'h23' }).format(now);
  return Number(hour);
}

export function isValidDashboardDate(iso: string, today: string): boolean {
  return parseIsoDate(iso) !== null && iso >= DASHBOARD_MIN_DATE && iso <= today;
}

/** Soma `days` dias corridos a uma data ISO (aritmética em UTC). */
export function addDays(iso: string, days: number): string {
  const parts = parseIsoDate(iso);
  if (!parts) return iso;
  const shifted = new Date(Date.UTC(parts.year, parts.month - 1, parts.day + days));
  return toIsoDate(shifted.getUTCFullYear(), shifted.getUTCMonth() + 1, shifted.getUTCDate());
}

export function lastDayOfMonth(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

export function isWeekend(iso: string): boolean {
  const parts = parseIsoDate(iso);
  if (!parts) return false;
  const weekday = new Date(Date.UTC(parts.year, parts.month - 1, parts.day)).getUTCDay();
  return weekday === SATURDAY || weekday === SUNDAY;
}

/** Soma `delta` meses a "YYYY-MM". */
export function shiftMonth(isoMonth: string, delta: number): string {
  const parts = parseIsoMonth(isoMonth);
  if (!parts) return isoMonth;
  const zeroBased = parts.year * MONTHS_IN_YEAR + (parts.month - 1) + delta;
  return toIsoMonth(Math.floor(zeroBased / MONTHS_IN_YEAR), (zeroBased % MONTHS_IN_YEAR) + 1);
}

/** Quantidade de dias de segunda a sexta do mês (estimativa sem feriados). */
export function weekdaysInMonth(isoMonth: string): number {
  const parts = parseIsoMonth(isoMonth);
  if (!parts) return 0;
  let count = 0;
  for (let day = 1; day <= lastDayOfMonth(parts.year, parts.month); day++) {
    if (!isWeekend(toIsoDate(parts.year, parts.month, day))) count++;
  }
  return count;
}

/** "2026-12" -> "Dez/2026". */
export function monthLabel(isoMonth: string): string {
  const parts = parseIsoMonth(isoMonth);
  if (!parts) return isoMonth;
  const name = MONTH_SHORT[parts.month - 1];
  return `${name.charAt(0).toUpperCase()}${name.slice(1)}/${parts.year}`;
}

/** "2026-12" -> "dezembro". */
export function monthName(isoMonth: string): string {
  const parts = parseIsoMonth(isoMonth);
  return parts ? MONTH_LONG[parts.month - 1] : isoMonth;
}

/** "2026-12" -> "dez". */
export function monthShort(isoMonth: string): string {
  const parts = parseIsoMonth(isoMonth);
  return parts ? MONTH_SHORT[parts.month - 1] : isoMonth;
}

/** "2026-12-09" -> "terça, 9 de dezembro". */
export function formatLongDate(iso: string): string {
  const parts = parseIsoDate(iso);
  if (!parts) return iso;
  const weekday = new Intl.DateTimeFormat('pt-BR', { weekday: 'long', timeZone: 'UTC' })
    .format(new Date(Date.UTC(parts.year, parts.month - 1, parts.day)))
    .replace('-feira', '');
  return `${weekday}, ${parts.day} de ${MONTH_LONG[parts.month - 1]}`;
}

/** "2026-12-09" -> "09/12". */
export function formatDayMonth(iso: string): string {
  const parts = parseIsoDate(iso);
  return parts ? `${pad2(parts.day)}/${pad2(parts.month)}` : iso;
}

/**
 * Intervalo curto: "01–09 nov", "28 nov–03 dez", "09 nov"; com `withYear`, acrescenta o ano ao final.
 */
export function formatRangeShort(startIso: string, endIso: string, withYear: boolean): string {
  const start = parseIsoDate(startIso);
  const end = parseIsoDate(endIso);
  if (!start || !end) return `${startIso}–${endIso}`;
  const yearSuffix = withYear ? ` ${end.year}` : '';
  const startMonth = MONTH_SHORT[start.month - 1];
  const endMonth = MONTH_SHORT[end.month - 1];
  if (startIso === endIso) return `${pad2(end.day)} ${endMonth}${yearSuffix}`;
  if (start.month === end.month && start.year === end.year) {
    return `${pad2(start.day)}–${pad2(end.day)} ${endMonth}${yearSuffix}`;
  }
  return `${pad2(start.day)} ${startMonth}–${pad2(end.day)} ${endMonth}${yearSuffix}`;
}

export function greetingForHour(hour: number): string {
  if (hour < HOUR_GREETING_AFTERNOON) return 'Bom dia';
  return hour < HOUR_GREETING_NIGHT ? 'Boa tarde' : 'Boa noite';
}

/** "HH:MM" no fuso de negócio. */
export function formatClock(date: Date | null): string {
  if (!date) return '—';
  return new Intl.DateTimeFormat('pt-BR', {
    timeZone: DASHBOARD_TIME_ZONE,
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23',
  }).format(date);
}
