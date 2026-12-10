/**
 * Normalização de texto para buscas locais e regra de busca da Curva ABC (`q` com 2–60 caracteres, contrato §2.6).
 */
import { SEARCH_MAX_LENGTH, SEARCH_MIN_LENGTH } from './dashboard-constants';

/** Minúsculas e sem acentos, para comparar nomes. */
export function normalizeText(text: string): string {
  return text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
}

/** Termo enviado à API: vazio quando tem menos de 2 caracteres; truncado em 60. */
export function normalizeSearchTerm(text: string): string {
  const trimmed = text.trim();
  return trimmed.length >= SEARCH_MIN_LENGTH ? trimmed.slice(0, SEARCH_MAX_LENGTH) : '';
}
