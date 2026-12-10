/**
 * Normalização de erros HTTP do Dashboard (DSH-001..DSH-006) para mensagens amigáveis por bloco.
 * Aceita o corpo plano `{ error, code, fields }` do contrato e o envelope aninhado `{ error: { code, message } }`.
 */
import { DashboardError, DashboardErrorCode } from '../models/dashboard.models';

const KNOWN_CODES: readonly DashboardErrorCode[] = ['DSH-001', 'DSH-002', 'DSH-003', 'DSH-004', 'DSH-005', 'DSH-006'];

export const DASHBOARD_ERROR_MESSAGES: Record<DashboardErrorCode, string> = {
  'DSH-001': 'Período ou data inválidos. Escolha uma data entre 07/01/2025 e hoje.',
  'DSH-002': 'Meta fora dos limites permitidos. Informe um valor maior que zero e até R$ 100 milhões.',
  'DSH-003': 'A meta foi alterada por outra pessoa.',
  'DSH-004': 'O banco de dados do ERP está indisponível no momento.',
  'DSH-005': 'Não foi possível ler ou gravar as metas. Tente novamente.',
  'DSH-006': 'A consulta demorou mais que o esperado. Tente novamente ou escolha um período menor.',
};

export const GENERIC_DASHBOARD_ERROR = 'Não foi possível carregar este bloco. Tente novamente.';
export const OFFLINE_DASHBOARD_ERROR = 'Sem conexão com o servidor. Verifique a rede e tente novamente.';

export function isDashboardErrorCode(code: unknown): code is DashboardErrorCode {
  return typeof code === 'string' && (KNOWN_CODES as readonly string[]).includes(code);
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value !== null && typeof value === 'object' ? (value as Record<string, unknown>) : null;
}

function pickCode(body: Record<string, unknown> | null): DashboardErrorCode | null {
  if (!body) return null;
  const nested = asRecord(body['error']);
  const candidate = body['code'] ?? nested?.['code'];
  return isDashboardErrorCode(candidate) ? candidate : null;
}

function pickFields(body: Record<string, unknown> | null): string[] {
  const nested = asRecord(body?.['error']);
  const raw = body?.['fields'] ?? nested?.['fields'];
  return Array.isArray(raw) ? raw.filter((f): f is string => typeof f === 'string') : [];
}

/** Converte qualquer erro lançado pelo HttpClient em `DashboardError`. Nunca expõe `str(e)`/stacktrace. */
export function toDashboardError(err: unknown): DashboardError {
  const response = asRecord(err);
  const status = typeof response?.['status'] === 'number' ? (response['status'] as number) : 0;
  const body = asRecord(response?.['error']);
  const code = pickCode(body);
  if (code) {
    return { code, message: DASHBOARD_ERROR_MESSAGES[code], status, fields: pickFields(body) };
  }
  return { code: null, message: status === 0 ? OFFLINE_DASHBOARD_ERROR : GENERIC_DASHBOARD_ERROR, status, fields: [] };
}

export function isGoalConflict(error: DashboardError | null): boolean {
  return error?.code === 'DSH-003' || error?.status === 409;
}
