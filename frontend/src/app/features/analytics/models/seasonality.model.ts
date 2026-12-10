/**
 * Tipos e interfaces TypeScript da API de Sazonalidade por Produto (contrato 2.0.0; P-106 a P-117, P-166 a P-173).
 * Sem uso de `any`.
 */
import { AnalyticsMeta, PagedMeta } from './analytics.model';

export type SeasonalityStrength = 'FORTE' | 'MODERADA' | 'FRACA' | 'INSUFICIENTE';
export type SeasonalityConfidence = 'ALTA' | 'MEDIA' | 'BAIXA';
export type SeasonalityOrder = 'most' | 'least';
export type SeasonalityReason = 'HISTORICO_CURTO' | 'VENDA_ESPORADICA' | null;
export type SeasonalityPeerBenchmarkScope = 'CATEGORIA' | 'FORNECEDOR' | 'EMPRESA';
export type SeasonalityAiFactorCategory =
  | 'CLIMA'
  | 'EVENTOS_CALENDARIO'
  | 'POLITICA_ECONOMIA'
  | 'MERCADO_PRODUTO';

export interface SeasonalityProduct {
  codigo: number;
  descricao: string;
  fornecedor: string;
  tipo?: string | null;
  estoque: number;
  precoVenda: number;
}

export interface SeasonalityPeakValley {
  mesInicio: number;
  mesFim: number;
  nomePeriodo: string;
  indice: number;
  confianca: SeasonalityConfidence;
}

export interface YearlySeasonalityRatio {
  razaoProduto: number;
  razaoEmpresa: number;
  razaoRelativa: number;
}

export interface SeasonalityPeerBenchmark {
  escopo: SeasonalityPeerBenchmarkScope;
  nomeGrupo: string;
  totalPares: number;
  amplitudeMediana: number;
  curvaMensal: number[];
}

export interface MonthlySeasonalityPoint {
  mes: number;
  nomeMes: string;
  indice: number;
  indiceBrutoProduto: number;
  indiceEmpresa: number;
  confianca: SeasonalityConfidence;
  observacoesDisponiveis: number;
  razao2025: number | null;
  razao2026: number | null;
  razoesPorAno: Record<string, YearlySeasonalityRatio>;
  volumeLiquidoHistorico: number;
  receitaLiquidaHistorica: number;
}

export interface SeasonalityData {
  produto: SeasonalityProduct;
  elegivel: boolean;
  forca: SeasonalityStrength;
  motivoInsuficiencia: SeasonalityReason;
  amplitude: number;
  correlacaoYoy: number | null;
  correlacaoComEmpresa: number | null;
  percentilSazonalidade: number | null;
  anosObservados: number[];
  benchmarkPares: SeasonalityPeerBenchmark | null;
  pico: SeasonalityPeakValley;
  vale: SeasonalityPeakValley;
  serieMensal: MonthlySeasonalityPoint[];
}

export interface SeasonalityResponse {
  data: SeasonalityData;
  meta: AnalyticsMeta;
}

export interface SeasonalityRankingItem {
  sku: number;
  descricao: string;
  fornecedor: string;
  forca: SeasonalityStrength;
  amplitude: number;
  mesPico: string;
  mesVale: string;
  faturamentoTotal: number;
  motivoInsuficiencia: SeasonalityReason;
}

export interface SeasonalityRankingResponse {
  data: SeasonalityRankingItem[];
  meta: PagedMeta;
}

export interface SeasonalityAiInsightsRequest {
  forceRefresh?: boolean;
}

export interface SeasonalityAiProductProfile {
  resumo: string;
  principioAtivoOuComposicao: string;
  finalidade: string;
  perfilConsumo: string;
}

export interface SeasonalityAiFactor {
  categoria: SeasonalityAiFactorCategory;
  titulo: string;
  descricao: string;
  mesesImpactados: number[];
  confiancaHipoteses: SeasonalityConfidence;
}

export interface SeasonalityAiSource {
  titulo: string;
  url: string;
}

export interface SeasonalityAiInsightsData {
  sku: number;
  perfilProduto: SeasonalityAiProductProfile;
  resumoSazonal: string;
  fatoresExplicativos: SeasonalityAiFactor[];
  recomendacoes: string[];
  fontes: SeasonalityAiSource[];
  avisoMetodologico: string;
  modelo: string;
  cached: boolean;
  geradoEm: string;
}

export interface SeasonalityAiInsightsResponse {
  data: SeasonalityAiInsightsData;
  meta: AnalyticsMeta;
}

/** Códigos de erro do contrato de sazonalidade (P-116, P-172) e infraestrutura do módulo Analytics. */
export const SEASONALITY_ERROR_CODES = [
  'SEA-001',
  'SEA-002',
  'SEA-003',
  'SEA-004',
  'SEA-005',
  'ANL-001',
  'ANL-002',
] as const;
export type SeasonalityErrorCode = (typeof SEASONALITY_ERROR_CODES)[number];

export interface SeasonalityApiError {
  code: SeasonalityErrorCode;
  message: string;
  fields: string[];
}
