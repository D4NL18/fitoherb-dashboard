/** Contratos TypeScript do módulo Financeiro Gerencial (P-150..P-165; ADR-009). */

export type FinanceTab = 'cash-flow' | 'dre' | 'balance-sheet';
export type ProjectionScenario = 'nominal' | 'conservador';
export type TaxRegime = 'presumido' | 'real' | 'simples';

export interface FinanceMeta {
  version: string;
  gerencial: boolean;
  aviso: string;
  generatedAt: string;
  company: number;
}

export interface FinanceEnvelope<T> {
  data: T;
  meta: FinanceMeta;
}

export interface BankAccountItem {
  id: number;
  descricao: string;
  saldo: number;
  ultimaMovimentacao: string | null;
}

export interface CashFlowLineItem {
  grupo: string;
  linha: string;
  valor: number;
  origem: string;
}

export interface MonthlyCashFlowItem {
  mes: string;
  saldoInicial: number;
  fco: number;
  fci: number;
  fcf: number;
  naoClassificado: number;
  variacaoLiquida: number;
  saldoFinal: number;
  percentualNaoClassificado: number;
  alertaNaoClassificado: boolean;
  linhas: CashFlowLineItem[];
}

export interface BalanceControl {
  saldoCalculado: number;
  saldoBancario: number;
  diferenca: number;
  tolerancia: number;
  fechou: boolean;
}

export interface DirectCashFlowData {
  periodo: { from: string; to: string };
  saldoAtualContas: number;
  contas: BankAccountItem[];
  meses: MonthlyCashFlowItem[];
  controleReconciliacao: BalanceControl;
}

export interface ProjectionLineItem {
  tipo: 'ENTRADA' | 'SAIDA';
  categoria: string;
  qtdTitulos: number;
  valor: number;
}

export interface DailyProjectionItem {
  data: string;
  entradas: number;
  saidas: number;
  saldoDia: number;
}

export interface WeekTitleDetailItem {
  vencimento: string;
  documento: string;
  contraparte: string;
  categoria: string;
  complemento: string;
  valor: number;
}

export interface WeekTitlesData {
  inicio: string;
  fim: string;
  entradas: WeekTitleDetailItem[];
  saidas: WeekTitleDetailItem[];
}

export interface AccountMovementItem {
  data: string;
  contaId: number;
  conta: string;
  historicoId: number;
  historico: string;
  ccusto: string;
  documento: string;
  complemento: string;
  grupoDfc: string;
  valor: number;
}

export interface AccountMovementsData {
  mes: string;
  totalRegistros: number;
  movimentacoes: AccountMovementItem[];
}

export interface WeeklyProjectionItem {
  semana: string;
  inicio: string;
  fim: string;
  entradasPrevistas: number;
  saidasPrevistas: number;
  saldoLiquidoSemana: number;
  saldoAcumulado: number;
  alertaNegativo: boolean;
  linhas?: ProjectionLineItem[];
  dias?: DailyProjectionItem[];
}

export interface CashFlowProjectionData {
  cenario: ProjectionScenario;
  saldoInicial: number;
  saldoMinimoProjetado: number;
  semanaSaldoMinimo: string;
  semanasNegativas: string[];
  parametrosConservador: { atrasoMedioDias: number; haircutInadimplenciaPct: number };
  semanas: WeeklyProjectionItem[];
}

export interface MonthlyDreItem {
  mes: string;
  receitaBruta: number;
  devolucoes: number;
  impostosSobreVendas: number;
  receitaLiquida: number;
  cmv: number;
  lucroBruto: number;
  margemBrutaPct: number;
  margemComercialPct?: number;
  despesasOperacionais: {
    comerciais: number;
    logisticas: number;
    administrativas: number;
    pessoal: number;
    naoClassificadas: number;
    total: number;
  };
  ebitda: number;
  margemEbitdaPct: number;
  depreciacaoAmortizacao: number;
  ebit: number;
  resultadoFinanceiro: number;
  lair: number;
  irpjCsllEstimado: number;
  lucroLiquido: number;
  margemLiquidaPct: number;
  variacaoMomReceitaPct: number | null;
  variacaoYoyReceitaPct: number | null;
  percentualNaoClassificado: number;
  alertaNaoClassificado: boolean;
}

export interface IncomeStatementData {
  regimeTributario: TaxRegime;
  metodoCmv: string;
  premissas: string[];
  meses: MonthlyDreItem[];
}

export interface AgingBucketItem {
  codigo: string;
  faixa: string;
  valorBruto: number;
  percentualPdd: number;
  valorPdd: number;
}

export interface BalanceSheetData {
  dataReferencia: string;
  origemHistorico: string;
  ativo: {
    circulante: {
      caixaEBancos: number;
      contasAReceberBruto: number;
      pddEstimada: number;
      contasAReceberLiquido: number;
      estoques: number;
      tributosARecuperar: number;
      total: number;
    };
    naoCirculante: { imobilizado: number | null; nota: string };
    totalAtivo: number;
  };
  passivo: {
    circulante: { fornecedores: number; obrigacoesFiscais: number; total: number };
    naoCirculante: { emprestimosFinanciamentos: number | null; nota: string };
    totalPassivo: number;
  };
  patrimonioLiquidoGerencial: { valorResiduo: number; rotulo: string; capitalSocial: number | null };
  equacaoFechada: boolean;
  agingRecebiveis: AgingBucketItem[];
}

export interface WorkingCapitalData {
  dataReferencia: string;
  janelaDias: number;
  pmrDias: number;
  pmpDias: number;
  pmeDias: number;
  cicloOperacionalDias: number;
  cicloFinanceiroDias: number;
  ativoCirculanteOperacional: number;
  passivoCirculanteOperacional: number;
  ncg: number;
}

export interface PendingClassificationKey {
  chave: string;
  fonte: 'HISTORICO' | 'CCUSTO';
  codigo: number;
  descricaoSanitizada: string;
  tipoMovimento: string;
  ocorrencias: number;
  valorTotalAbsoluto: number;
}

export interface ReconciliationData {
  controleSaldoBancario: BalanceControl;
  reconciliacaoDfcDre: Array<{
    mes: string;
    fcoDireto: number;
    ebitda: number;
    deltaNcg: number;
    fcoIndiretoEstimado: number;
    diferencaReconciliacao: number;
  }>;
  percentualNaoClassificado: number;
  alertaNaoClassificado: boolean;
  chavesPendentes: PendingClassificationKey[];
}

export interface AiSuggestionItem {
  chave: string;
  fonte: 'HISTORICO' | 'CCUSTO';
  codigo: number;
  descricaoSanitizada: string;
  demonstracao: string;
  grupoDfc: string;
  linhaDre: string;
  grupoBalanco: string;
  confianca: 'ALTA' | 'MEDIA' | 'BAIXA';
  justificativa: string;
  status: string;
}

export interface AiSuggestResponseData {
  modelo: string;
  sugestoes: AiSuggestionItem[];
}
