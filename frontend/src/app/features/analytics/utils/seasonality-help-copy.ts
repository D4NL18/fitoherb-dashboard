import { InfoHelpContent } from '../../../shared/components/info-help/info-help.component';

/**
 * Copy didática dos guias contextuais `<app-info-help>` do módulo de Sazonalidade por Produto.
 * Textos 100% puros (sem HTML) para renderização segura via interpolação Angular.
 */
export const SEASONALITY_HELP_COPY = {
  peak: {
    title: 'Pico sazonal',
    whatIs:
      'Mês do ano em que o produto atinge seu maior índice relativo de vendas em comparação ao ritmo médio da empresa.',
    howToAnalyze:
      'Um índice de 1,40× significa que, naquele mês, o produto vende 40% acima do seu patamar relativo normal. Confira também o selo de confiança (anos observados).',
    insight:
      'Antecipe compras e garanta cobertura de estoque 30 a 45 dias antes do mês de pico para não perder vendas por ruptura.',
  },
  valley: {
    title: 'Vale sazonal',
    whatIs:
      'Mês do ano em que o produto registra seu menor índice relativo de vendas frente ao calendário geral da empresa.',
    howToAnalyze:
      'Um índice de 0,70× indica demanda 30% abaixo do ritmo médio do produto descontando oscilações gerais da empresa.',
    insight:
      'Reduza lotes de reposição antes do vale para evitar capital parado e excesso de estoque nos meses mais fracos.',
  },
  relativeAmplitude: {
    title: 'Amplitude relativa',
    whatIs:
      'Diferença entre o índice relativo do mês mais forte (pico) e o do mês mais fraco (vale), descontando o calendário geral da empresa.',
    howToAnalyze:
      'Quanto maior a amplitude (ex.: ≥ 0,50×), mais forte é a sazonalidade própria do produto; valores próximos de 0,00× indicam demanda estável o ano inteiro.',
    insight:
      'Produtos de alta amplitude exigem planejamento dinâmico de compras; produtos de baixa amplitude podem operar com reposição constante.',
    technicalNote: 'Amplitude relativa = Índice relativo do pico − Índice relativo do vale.',
  },
  yoyConsistency: {
    title: 'Consistência multi-ano (YoY)',
    whatIs:
      'Correlação da curva sazonal relativa do produto entre os diferentes anos observados no histórico (Year-over-Year).',
    howToAnalyze:
      'Percentuais altos (ex.: acima de 60%) mostram que os picos e vales se repetem nos mesmos meses ano após ano; valores baixos indicam picos isolados ou irregulares.',
    insight:
      'Alta consistência dá segurança para programar compras sazonais com antecedência; baixa consistência pede validação de promoções ou rupturas pontuais.',
  },
  catalogPercentile: {
    title: 'Percentil no catálogo elegível',
    whatIs:
      'Posição relativa da sazonalidade deste SKU em comparação com todos os demais produtos elegíveis do catálogo.',
    howToAnalyze:
      'P85 significa que este item é mais sazonal que 85% dos produtos analisados no catálogo.',
    insight:
      'Ajuda a priorizar atenção: itens no topo do ranking (P80+) são os que mais sofrem com compras feitas no tempo errado.',
  },
  companyCorrelation: {
    title: 'Correlação com a empresa (r)',
    whatIs:
      'Mede o quanto a curva de vendas bruta deste produto acompanha o calendário geral de vendas da empresa ao longo dos 12 meses.',
    howToAnalyze:
      'r próximo de +1,00 indica que o produto sobe e cai junto com a empresa; r próximo de 0 indica comportamento independente; r negativo indica movimento contracíclico.',
    insight:
      'Produtos contracíclicos ou independentes ajudam a estabilizar o faturamento da empresa nos meses de baixa geral.',
  },
  peerGroup: {
    title: 'Grupo de comparação',
    whatIs:
      'Conjunto de SKUs pares (mesma categoria ou segmento) usado como referência de amplitude mediana para contextualizar este produto.',
    howToAnalyze:
      'Compare a Amplitude relativa do produto com a amplitude mediana dos seus pares para saber se o padrão é da categoria inteira ou específico deste SKU.',
    insight:
      'Se apenas este SKU oscila muito mais que seus pares, investigue eventos próprios como rupturas ou campanhas de fornecedor.',
  },
  relativeIndex: {
    title: 'Índice relativo (mês)',
    whatIs:
      'Desempenho sazonal do produto neste mês após descontar o efeito do calendário geral da empresa (1,00× = média do ano).',
    howToAnalyze:
      'Acima de 1,00× mostra que o produto performa melhor que a média da empresa neste mês; abaixo de 1,00× mostra desempenho mais fraco.',
    insight:
      'Isola a sazonalidade verdadeira do produto sem confundir com meses naturalmente fortes ou fracos para toda a loja.',
  },
  rawProductIndex: {
    title: 'Índice bruto do produto',
    whatIs:
      'Índice sazonal direto das vendas do produto neste mês (antes de descontar a curva geral da empresa).',
    howToAnalyze:
      'Mostra o volume real relativo do produto frente à sua própria média anual, incluindo o movimento geral da empresa.',
    insight:
      'Útil para estimar demanda física bruta do mês, enquanto o Índice relativo mostra se o produto está ganhando ou perdendo espaço naquele mês.',
  },
  companyCurve: {
    title: 'Curva da empresa',
    whatIs:
      'Índice sazonal médio de todas as vendas da empresa neste mês (1,00× = média mensal geral da empresa).',
    howToAnalyze:
      'Mostra se o mês é historicamente aquecido (> 1,00×) ou mais calmo (< 1,00×) para o negócio como um todo.',
    insight:
      'Compare com o Bruto do produto para entender se o pico do SKU vem de demanda específica ou apenas do aquecimento geral da empresa.',
  },
  netVolume: {
    title: 'Volume líquido histórico',
    whatIs:
      'Total de unidades vendidas do produto neste mês somando os ciclos observados, já com devoluções abatidas.',
    howToAnalyze:
      'Indica a relevância física de estoque movimentada neste mês ao longo do histórico.',
    insight:
      'Combine o índice relativo com o volume líquido para dimensionar quantas unidades extras comprar para o pico.',
  },
  netRevenue: {
    title: 'Faturamento líquido histórico',
    whatIs:
      'Receita líquida acumulada deste produto neste mês ao longo do histórico considerado, com devoluções abatidas.',
    howToAnalyze:
      'Mostra o peso financeiro do mês para o produto.',
    insight:
      'Foque primeiro nos picos de produtos que unem alta amplitude sazonal com alto faturamento líquido.',
  },
  catalogStrength: {
    title: 'Força sazonal',
    whatIs:
      'Classificação resumida da intensidade sazonal do produto (Forte, Moderada, Fraca ou Insuficiente) com base na amplitude relativa e elegibilidade histórica.',
    howToAnalyze:
      'Itens com força Forte ou Moderada têm padrão sazonal relevante e liberam a investigação qualitativa por IA.',
    insight:
      'Filtre por Forte ou Moderada para concentrar o planejamento de compras antecipadas onde há maior impacto.',
  },
  catalogRevenue: {
    title: 'Faturamento histórico',
    whatIs:
      'Faturamento líquido acumulado do produto no período analisado para o cálculo de sazonalidade.',
    howToAnalyze:
      'Permite ordenar a tabela pelos itens financeiramente mais relevantes da curva ABC.',
    insight:
      'Cruze Faturamento alto com Força Forte/Moderada para encontrar os produtos prioritários do calendário de compras.',
  },
} satisfies Record<string, InfoHelpContent>;
