/**
 * Constantes do Dashboard de Vendas (regras P-174..P-193): limites de data, intervalos de refresh e dimensões de listas.
 * Centraliza os números que, no código, seriam "mágicos".
 */

/** Primeira data com histórico no ERP (DSH-001: datas anteriores são rejeitadas pela API). */
export const DASHBOARD_MIN_DATE = '2025-01-07';

/** Fuso de referência do negócio (P-174). */
export const DASHBOARD_TIME_ZONE = 'America/Bahia';

/** Auto-refresh do Relatório do Dia: 5 minutos (P-192). */
export const TODAY_REFRESH_MS = 5 * 60 * 1000;

/** Debounce da busca da Curva ABC (Design Plan §3.13). */
export const SEARCH_DEBOUNCE_MS = 300;

/** Tamanho de página da Curva ABC (contrato: limit <= 200). */
export const ABC_PAGE_SIZE = 10;

/** Limite de itens pedidos ao ranking (vendedor/fornecedor: top 15 + demais, P-184). */
export const RANKING_REQUEST_LIMIT = 15;

/** Itens exibidos no card do ranking antes do "Ver todos". */
export const RANKING_VISIBLE_ITEMS = 10;

/** Linhas visíveis do Desconto por vendedor antes de expandir. */
export const DISCOUNT_VISIBLE_ROWS = 5;

/** Limite de alerta de desconto: padrão e faixa (P-191). */
export const DISCOUNT_LIMIT_DEFAULT_PCT = 30;
export const DISCOUNT_LIMIT_MIN_PCT = 0;
export const DISCOUNT_LIMIT_MAX_PCT = 100;

/** Única chave de localStorage do dashboard (dado não sensível, P-191). */
export const DISCOUNT_LIMIT_STORAGE_KEY = 'fitoherb_dashboard_discount_limit_v1';

/** Tamanho mínimo/máximo da busca textual aceita pela API (contrato `q`: 2–60). */
export const SEARCH_MIN_LENGTH = 2;
export const SEARCH_MAX_LENGTH = 60;

/** Quantidade de referências e passo dos chips de sugestão no modal de meta (Design Plan §3.10). */
export const GOAL_REFERENCE_ROWS = 5;
export const GOAL_SUGGESTION_STEP = 0.01;
export const GOAL_SUGGESTION_MAX_PCT = 1;
export const GOAL_VALUE_MAX = 100_000_000;
export const MONTHS_IN_YEAR = 12;
export const DAYS_PER_WEEK = 7;
export const WEEKDAYS_PER_WEEK = 5;

/** Escalas de moeda compacta. */
export const THOUSAND = 1_000;
export const MILLION = 1_000_000;

/** Limiar abaixo do qual um delta é considerado estável (0,05%). */
export const DELTA_FLAT_PCT = 0.0005;
/** Limiar de estabilidade para deltas em pontos percentuais (0,05 p.p., em fração). */
export const DELTA_FLAT_PP = 0.0005;

/** Cálculo do raio das bolhas do mapa (px). */
export const BUBBLE_MIN_RADIUS_PX = 5;
export const BUBBLE_MAX_RADIUS_PX = 34;

/** Horário padrão do expediente quando o backend não informa. */
export const DEFAULT_BUSINESS_HOURS = { start: '08:00', end: '18:00' } as const;

/** Idade máxima (ms) dos detalhes de pedidos em aberto antes de nova consulta no hover. */
export const ORDER_DETAILS_TTL_MS = 60_000;
