import { InfoHelpContent } from '../../../shared/components/info-help/info-help.component';

/**
 * Copy didática dos guias contextuais `<app-info-help>` do módulo de Viabilidade de Produto Novo.
 * Textos 100% puros (sem HTML) para renderização segura via interpolação Angular.
 */
export const NEW_PRODUCT_HELP_COPY = {
  viabilityVerdict: {
    title: 'Veredito de Viabilidade',
    whatIs:
      'Classificação executiva que combina a demanda conservadora prevista, a margem bruta informada e o risco de canibalização para orientar a decisão de lançamento.',
    howToAnalyze:
      'Observe o selo (Viável, Atenção ou Inviável) junto ao parecer resumido para entender qual critério impulsionou ou limitou o lançamento.',
    insight:
      'Um produto com boa demanda mas margem abaixo da meta pode se tornar viável renegociando o custo de compra ou ajustando o preço previsto.',
  },
  conservativeDemand: {
    title: 'Demanda Conservadora (M1–MN)',
    whatIs:
      'Volume total de unidades estimado para os primeiros meses de lançamento, calibrado de forma conservadora para evitar excesso de estoque.',
    howToAnalyze:
      'Veja o total acumulado no horizonte selecionado e a média mensal (un/mês) para dimensionar o pedido inicial de compra.',
    insight:
      'Use este número — e não a mediana P50 ou o teto P75 — como base segura para a primeira compra de lançamento.',
    technicalNote: 'Calibrada abaixo do 1º quartil histórico (P25 × 0,70) dos lançamentos similares, com devoluções abatidas.',
  },
  conservativeRevenue: {
    title: 'Receita Bruta Conservadora',
    whatIs:
      'Faturamento bruto esperado no horizonte de lançamento multiplicando a Demanda Conservadora pelo preço de venda previsto.',
    howToAnalyze:
      'Compare a média mensal de receita com o esforço comercial e de capital de giro necessários para introduzir o item.',
    insight:
      'Se a receita conservadora já paga o investimento inicial com folga, o lançamento tem baixo risco financeiro.',
  },
  expectedMargin: {
    title: 'Margem Bruta Prevista',
    whatIs:
      'Percentual de margem bruta projetado a partir do preço de venda previsto e do custo unitário informado na simulação.',
    howToAnalyze:
      'Compare com a meta de margem mínima desejada (quando informada) ou com o ganho unitário em reais (R$/un).',
    insight:
      'Lançamentos com margem apertada exigem giro alto e baixo risco de canibalização para valerem a pena.',
    technicalNote: 'Margem (%) = (Preço previsto − Custo unitário) ÷ Preço previsto × 100.',
  },
  similarsBase: {
    title: 'Base de Similares',
    whatIs:
      'Quantidade de lançamentos reais do catálogo usados como referência histórica para construir a curva de demanda do produto simulado.',
    howToAnalyze:
      'Quanto mais similares com alta afinidade compõem a base, mais confiável é a faixa de projeção.',
    insight:
      'Clique em "Ver detalhes dos similares" para auditar quais produtos reais serviram de espelho para o cálculo.',
  },
  seasonalityFactor: {
    title: 'Fator de Sazonalidade',
    whatIs:
      'Multiplicador mensal derivado do padrão sazonal da categoria, amortecido para refletir meses historicamente mais fortes ou mais fracos.',
    howToAnalyze:
      'Acima de 1,00× indica mês favorável à categoria; abaixo de 1,00× indica mês mais fraco; 1,00× indica fator neutro.',
    insight:
      'Antecipe ou adie o mês de lançamento para aproveitar janelas com fator acima de 1,00×.',
    technicalNote: 'Fatores sazonais amortecidos entre 0,90× e 1,10×; quando o histórico é insuficiente, aplica-se 1,00×.',
  },
  p10Floor: {
    title: 'Piso P10 (▽)',
    whatIs:
      'Cenário pessimista (percentil 10) observado entre os lançamentos similares — apenas 10% dos similares venderam abaixo desse patamar.',
    howToAnalyze:
      'Funciona como teste de estresse: mostra quanto o produto venderia em uma estreia muito abaixo da média.',
    insight:
      'Verifique se o estoque do pedido inicial gira em prazo aceitável mesmo no cenário P10.',
  },
  conservativeOfficial: {
    title: 'Conservador (● Oficial)',
    whatIs:
      'Previsão oficial recomendada pelo modelo para planejamento de compra inicial, posicionada abaixo da mediana para proteger o caixa e o estoque.',
    howToAnalyze:
      'Compare mês a mês com o Piso P10 e a Mediana P50 para entender a amplitude de incerteza do lançamento.',
    insight:
      'Dimensione o primeiro lote de compra usando esta coluna e faça reposição rápida se a venda real acompanhar a Mediana P50.',
  },
  p50Median: {
    title: 'Mediana P50 (□)',
    whatIs:
      'Desempenho mediano (percentil 50) dos lançamentos similares: metade vendeu acima e metade vendeu abaixo desse volume.',
    howToAnalyze:
      'Representa o cenário típico caso o produto performe exatamente na média dos lançamentos semelhantes.',
    insight:
      'Use como referência de potencial de reposição caso as primeiras semanas de venda superem a previsão conservadora.',
  },
  monthlyRevenue: {
    title: 'Receita Conservadora Mensal',
    whatIs:
      'Faturamento estimado em cada mês multiplicando o volume Conservador (Oficial) pelo preço de venda previsto.',
    howToAnalyze:
      'Acompanhe a evolução de M1 até o fim do horizonte para projetar o fluxo de caixa do lançamento.',
    insight:
      'Meses com receita crescente refletem maturação comercial ou sazonalidade favorável.',
  },
  matureCeilingP75: {
    title: 'Referência Histórica de Maturidade (P75)',
    whatIs:
      'Patamar de vendas mensais do quartil superior (percentil 75) de produtos já maduros na categoria — serve apenas como referência de teto futuro.',
    howToAnalyze:
      'Não deve ser usado como meta dos primeiros meses, pois pressupõe produto já consolidado na carteira de clientes.',
    insight:
      'Mostra o potencial máximo realista caso o novo item se torne um dos líderes da categoria após a fase de maturação.',
  },
  refPriceRange: {
    title: 'Faixa de Preço de Referência',
    whatIs:
      'Distribuição de preços (mínimo, média ponderada, mediana e máximo) dos produtos afins ativos no catálogo atual.',
    howToAnalyze:
      'Confira o selo de posicionamento para ver se o preço simulado está abaixo, dentro ou acima da faixa praticada em itens semelhantes.',
    insight:
      'Preços muito acima da média ponderada sem diferencial claro tendem a desacelerar o giro inicial; preços muito abaixo podem canibalizar itens existentes.',
  },
  refPriceMin: {
    title: 'Preço Mínimo de Referência',
    whatIs: 'Menor preço praticado hoje entre os produtos afins ativos no catálogo.',
    howToAnalyze: 'Define o piso competitivo interno da categoria.',
    insight: 'Posicionar abaixo do mínimo pode disparar migração de clientes de produtos mais rentáveis.',
  },
  refPriceWeightedAvg: {
    title: 'Média Ponderada de Preço',
    whatIs: 'Preço médio dos produtos afins dando maior peso àqueles com maior afinidade semântica com o produto simulado.',
    howToAnalyze: 'É a referência mais fiel do preço esperado pelo cliente para esta especificação.',
    insight: 'Use como âncora principal para calibrar o preço de lançamento.',
  },
  refPriceMedian: {
    title: 'Mediana de Preço',
    whatIs: 'Valor central de preço dos produtos afins, menos sensível a itens extremos muito caros ou muito baratos.',
    howToAnalyze: 'Compare com a Média Ponderada: grande diferença entre ambas indica presença de outliers na categoria.',
    insight: 'Quando há grande dispersão na categoria, a mediana ajuda a enxergar onde está o centro do mercado.',
  },
  refPriceMax: {
    title: 'Preço Máximo de Referência',
    whatIs: 'Maior preço praticado hoje entre os produtos afins ativos no catálogo.',
    howToAnalyze: 'Define o teto atual de preço da categoria para itens com atributos semelhantes.',
    insight: 'Lançar acima do máximo exige posicionamento premium claramente percebido pelo comprador.',
  },
  cannibalizationRisk: {
    title: 'Risco de Canibalização no Portfólio',
    whatIs:
      'Avalia quantos produtos já ativos no catálogo têm alta afinidade semântica (≥ 50%) com o produto simulado e podem perder vendas para ele.',
    howToAnalyze:
      'Verifique quantos itens expostos são do mesmo fornecedor versus outros fornecedores, e consulte a lista dos mais próximos.',
    insight:
      'Risco alto não impede o lançamento se o novo item trouxer margem superior ou substituir um fornecedor com problemas de abastecimento.',
  },
  similarNetHistory: {
    title: 'Líquido M1 / M2 / M3',
    whatIs:
      'Quantidades líquidas vendidas (já descontadas devoluções) nos 3 primeiros meses de vida comercial de cada produto similar.',
    howToAnalyze:
      'Permite visualizar rapidamente a curva real de ramp-up (arranque) de cada lançamento usado como espelho.',
    insight:
      'Compare se os similares arrancam forte já no M1 ou ganham tração gradualmente até o M3.',
  },
  similarAffinity: {
    title: 'Afinidade Semântica (peso 50%)',
    whatIs:
      'Índice de 0% a 100% que mede o quanto a descrição, atributos e categoria do produto similar combinam com o produto simulado.',
    howToAnalyze:
      'Tem o maior peso (50%) na seleção de referências. Quanto mais próximo de 100%, mais parecido é o perfil do produto.',
    insight:
      'Similares com afinidade acima de 60% costumam oferecer projeções bem aderentes ao comportamento real do lançamento.',
  },
  similarLogPrice: {
    title: 'Proximidade Log-Preço (peso 40%)',
    whatIs:
      'Mede quão próximo o preço histórico do produto similar está do preço de venda previsto para o produto simulado, em escala logarítmica.',
    howToAnalyze:
      'Responde por 40% do score final. Escala logarítmica garante que diferenças proporcionais (ex.: R$ 20 vs R$ 40 e R$ 100 vs R$ 200) sejam tratadas de forma justa.',
    insight:
      'Garante que a projeção não misture itens de ticket popular com itens de ticket premium.',
  },
  similarSupplier: {
    title: 'Mesmo Fornecedor (peso 10%)',
    whatIs:
      'Indica se o produto similar pertence ao mesmo fornecedor informado na simulação (100% se igual, 0% se diferente).',
    howToAnalyze:
      'Tem peso menor (10%) de propósito, permitindo aprender também com lançamentos de fornecedores concorrentes de mesma especificação.',
    insight:
      'Fornecedores com forte força de marca costumam ter ramp-up mais rápido; use o detalhe para ponderar essa vantagem.',
  },
  similarFinalScore: {
    title: 'Score Composto Final',
    whatIs:
      'Nota ponderada que combina Afinidade Semântica (50%), Proximidade Log-Preço (40%) e Mesmo Fornecedor (10%) para ranquear os Top-10 similares.',
    howToAnalyze:
      'Define quais produtos entram na base de cálculo e quanto peso eles representam na validação do lançamento.',
    insight:
      'Scores finais elevados em toda a lista aumentam a segurança estatística da previsão de demanda.',
    technicalNote: 'Score Final = 0,50 × Afinidade + 0,40 × Proximidade Log-Preço + 0,10 × Fornecedor.',
  },
} satisfies Record<string, InfoHelpContent>;
