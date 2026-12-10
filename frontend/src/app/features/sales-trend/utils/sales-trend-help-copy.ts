import { InfoHelpContent } from '../../../shared/components/info-help/info-help.component';
import { TrendComparisonMode, TrendSortWindow } from '../models/sales-trend.model';

/**
 * Copy didática dos guias contextuais `<app-info-help>` do módulo de Tendência de Vendas.
 * Textos 100% puros (sem HTML) para renderização segura via interpolação Angular.
 */
export const SALES_TREND_HELP_COPY = {
  overview: {
    title: 'Tendência de Vendas',
    whatIs:
      'Mede a aceleração ou desaceleração das vendas de produtos e fornecedores ativos comparando o mês-base contra janelas de 1, 3, 6 e 12 meses.',
    howToAnalyze:
      'Use as 4 colunas de janela juntas: uma queda em 1 mês com alta em 6 e 12 meses pode ser apenas oscilação pontual, enquanto queda nas 4 colunas sinaliza perda estrutural.',
    insight:
      'Ordene por 3 meses para detectar mudanças consistentes de ritmo antes que virem perda de participação anual.',
  },
  metric: {
    title: 'Medir por (Faturamento vs. Quantidade)',
    whatIs:
      'Define se as variações percentuais serão calculadas sobre a receita líquida em reais (Faturamento) ou sobre o volume físico em unidades (Quantidade).',
    howToAnalyze:
      'Alterne entre as duas visões para separar efeito de preço de efeito de volume: faturamento estável com quantidade em queda indica que apenas o preço segurou a receita.',
    insight:
      'Acompanhe Quantidade para dimensionar reposição de estoque e Faturamento para priorizar impacto no caixa.',
  },
  comparisonMode: {
    title: 'Modo de tendência (Ponto vs. Média)',
    whatIs:
      'Escolhe como a referência anterior é construída: Ponto compara contra o mês/janela equivalente anterior; Média compara contra a média mensal do período anterior.',
    howToAnalyze:
      'O modo Média suaviza meses atípicos e promoções pontuais; o modo Ponto é mais sensível a mudanças recentes mês contra mês.',
    insight:
      'Se um item parecer em forte queda no modo Ponto, confira no modo Média para validar se não foi apenas um mês anterior fora da curva.',
  },
  minVolume: {
    title: 'Corte de volume mínimo',
    whatIs:
      'Filtra itens cujo movimento no período ficou abaixo do patamar informado, removendo produtos de giro muito baixo da tabela.',
    howToAnalyze:
      'Percentuais extremos (+400% ou -80%) costumam ocorrer em itens que vendiam 1 ou 2 unidades; o corte limpa esse ruído estatístico.',
    insight:
      'Aplique um corte mínimo ao ordenar por maiores altas ou quedas para focar nos itens que realmente movem o ponteiro.',
  },
  totalActive: {
    title: 'Todos os produtos ativos (Resumo Geral)',
    whatIs:
      'Linha consolidada que soma o desempenho de todos os produtos ativos com movimentação no período, servindo como régua de comparação da loja.',
    howToAnalyze:
      'Compare a variação de qualquer produto ou fornecedor com esta linha: cair -5% quando o total caiu -10% significa ganho relativo de participação.',
    insight:
      'Use o Total Geral como benchmark interno antes de classificar uma variação como boa ou ruim.',
  },
  supplierContribution: {
    title: 'Contribuição no fornecedor',
    whatIs:
      'Indica quanto cada produto filho pesou na variação total de vendas do seu fornecedor na janela ordenada.',
    howToAnalyze:
      'Ordenar por Contribuição mostra imediatamente quais poucos SKUs explicam a maior parte da alta ou queda do fornecedor.',
    insight:
      'Concentre negociações de verba, preço ou reposição nos 3 a 5 produtos de maior contribuição negativa do fornecedor.',
  },
} satisfies Record<string, InfoHelpContent>;

export function getTrendWindowHelp(
  meses: TrendSortWindow,
  mode: TrendComparisonMode,
): InfoHelpContent {
  const modeNote =
    mode === 'average' && meses > 1
      ? `No modo Média, compara o mês-base contra a média mensal dos ${meses} meses anteriores.`
      : `No modo Ponto, compara o período atual diretamente contra a janela equivalente de ${meses} ${meses === 1 ? 'mês' : 'meses'} atrás.`;

  switch (meses) {
    case 1:
      return {
        title: 'Janela de 1 Mês (Curto Prazo)',
        whatIs: 'Variação percentual das vendas do mês-base frente ao mês imediatamente anterior.',
        howToAnalyze: `${modeNote} É a coluna mais sensível a rupturas recentes, viradas de tabela ou campanhas pontuais.`,
        insight: 'Sinaliza mudanças imediatas de demanda, mas deve ser confirmada na coluna de 3 meses para evitar alarmes falsos.',
      };
    case 3:
      return {
        title: 'Janela de 3 Meses (Tendência Trimestral)',
        whatIs: 'Variação percentual do desempenho recente em horizonte trimestral (3 meses).',
        howToAnalyze: `${modeNote} Equilibra velocidade de detecção e estabilidade estatística.`,
        insight: 'É a principal referência operacional para ajustar ritmo de compras e identificar produtos ganhando ou perdendo tração.',
      };
    case 6:
      return {
        title: 'Janela de 6 Meses (Médio Prazo)',
        whatIs: 'Variação percentual do ritmo de vendas em horizonte semestral (6 meses).',
        howToAnalyze: `${modeNote} Ajuda a enxergar tendências consistentes que atravessam mais de um ciclo trimestral.`,
        insight: 'Quedas sustentadas em 6 meses costumam indicar mudança de hábito de compra, perda de competitividade ou canibalização.',
      };
    case 12:
      return {
        title: 'Janela de 12 Meses (Anual / Estrutural)',
        whatIs: 'Variação percentual comparando o período atual contra o ciclo de 12 meses atrás, neutralizando efeitos sazonais.',
        howToAnalyze: `${modeNote} Por comparar épocas equivalentes do calendário, elimina o viés de meses naturalmente fortes ou fracos.`,
        insight: 'Mostra o crescimento ou encolhimento estrutural real do produto ou fornecedor ano contra ano.',
      };
  }
}
