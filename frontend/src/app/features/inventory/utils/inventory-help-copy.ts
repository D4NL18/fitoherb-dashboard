import { InfoHelpContent } from '../../../shared/components/info-help/info-help.component';

/**
 * Copy didática dos guias contextuais `<app-info-help>` do módulo de Estoque e Compras.
 * Textos 100% puros (sem HTML) para renderização segura via interpolação Angular.
 */
export const INVENTORY_HELP_COPY = {
  criticalStockout: {
    title: 'Ruptura Iminente',
    whatIs:
      'Quantidade de SKUs cuja autonomia atual em dias é menor que o lead time de entrega do fornecedor — ou seja, o estoque acaba antes de um novo pedido chegar.',
    howToAnalyze:
      'Estes itens têm prioridade máxima no pedido de compra, especialmente os da Curva A.',
    insight:
      'Filtre por Ruptura Iminente + Curva A para disparar compras emergenciais ainda hoje e evitar perda de vendas.',
  },
  belowMin: {
    title: 'Abaixo do Mínimo',
    whatIs:
      'SKUs cujo estoque atual atingiu ou ficou abaixo do ponto mínimo da política (dias mínimos de cobertura), acionando sugestão de reposição até o estoque máximo.',
    howToAnalyze:
      'Ainda há cobertura superior ao lead time, mas o pedido precisa entrar na programação normal de compras.',
    insight:
      'Agrupe estes itens por Laboratório/Fornecedor para fechar pedido mínimo e otimizar frete.',
  },
  healthyStock: {
    title: 'Estoque Saudável',
    whatIs:
      'SKUs operando dentro da faixa ideal de cobertura definida na política (entre os dias mínimo e máximo).',
    howToAnalyze:
      'Não exigem compra imediata e nem apresentam excesso relevante de capital parado.',
    insight:
      'Mantenha o monitoramento rotineiro sem antecipar compras desnecessárias.',
  },
  overstock: {
    title: 'Acima do Máximo (Overstock)',
    whatIs:
      'SKUs com autonomia superior ao teto máximo de dias da política, indicando excesso de estoque e capital imobilizado.',
    howToAnalyze:
      'Observe o valor de Capital Imobilizado no subtítulo do cartão para dimensionar quanto caixa está preso acima da meta.',
    insight:
      'Bloqueie novas compras desses itens e avalie descontos controlados na aba Elasticidade para acelerar o giro.',
  },
  suggestedInvestment: {
    title: 'Investimento Sugerido',
    whatIs:
      'Soma do custo de reposição de todos os SKUs acionados para elevar o estoque até a cobertura máxima configurada na política.',
    howToAnalyze:
      'Resulta da multiplicação da quantidade sugerida de compra pelo custo unitário de cada produto.',
    insight:
      'Use para planejar o orçamento de compras da semana e priorize Curva A se precisar escalonar desembolsos.',
  },
  abcCurve: {
    title: 'Curva ABC',
    whatIs:
      'Classificação dos produtos por participação na receita acumulada: Curva A (top 80% da receita), Curva B (próximos 15%) e Curva C (últimos 5%).',
    howToAnalyze:
      'Ruptura em um item Curva A impacta muito mais o faturamento do que em um item Curva C.',
    insight:
      'Garanta estoque sem falhas na Curva A e seja mais seletivo com excesso de estoque na Curva C.',
  },
  currentStock: {
    title: 'Estoque Atual',
    whatIs:
      'Saldo físico disponível em unidades registrado para o SKU na última sincronização com o ERP.',
    howToAnalyze:
      'É o ponto de partida para calcular a autonomia em dias e a necessidade líquida de reposição.',
    insight:
      'Confronte com o Estoque Mínimo para visualizar rapidamente o déficit ou folga em unidades.',
  },
  vmd: {
    title: 'Giro/Dia (VMD)',
    whatIs:
      'Venda Média Diária (VMD) em unidades calculada sobre a janela histórica de vendas configurada nos parâmetros.',
    howToAnalyze:
      'Mede a velocidade real de saída do produto por dia corrido.',
    insight:
      'Quanto maior o Giro/Dia, mais rápido o estoque se esgota e maior a sensibilidade a atrasos do fornecedor.',
    technicalNote: 'Giro/Dia = Total de unidades vendidas na janela histórica ÷ Dias da janela.',
  },
  coverageDays: {
    title: 'Autonomia (Dias de Cobertura)',
    whatIs:
      'Estimativa de quantos dias o estoque atual dura mantendo o ritmo de Giro/Dia recente.',
    howToAnalyze:
      'Compare com o lead time (risco de ruptura) e com a faixa Mín–Máx da política. O símbolo ∞ indica produto sem giro no período.',
    insight:
      'Autonomia menor que o lead time exige compra imediata; autonomia muito acima do máximo pede pausa nas compras.',
    technicalNote: 'Autonomia (dias) = Estoque Atual ÷ Giro/Dia.',
  },
  minStock: {
    title: 'Estoque Mínimo (unidades)',
    whatIs:
      'Gatilho em unidades equivalente aos dias mínimos de cobertura da política multiplicados pelo Giro/Dia.',
    howToAnalyze:
      'Quando o Estoque Atual fica igual ou abaixo deste número, o sistema aciona automaticamente a sugestão de compra.',
    insight:
      'Ajuste os dias mínimos em Parâmetros se o fornecedor tiver maior variabilidade de entrega.',
  },
  maxStock: {
    title: 'Estoque Máximo (unidades)',
    whatIs:
      'Teto alvo em unidades equivalente aos dias máximos de cobertura da política multiplicados pelo Giro/Dia.',
    howToAnalyze:
      'Define até onde a reposição deve preencher o estoque quando uma compra é acionada.',
    insight:
      'Evita compras exageradas que prendem capital de giro e aumentam risco de vencimento.',
  },
  suggestedQty: {
    title: 'Sugestão de Compra (unidades)',
    whatIs:
      'Quantidade recomendada de unidades para comprar agora, calculada para repor o estoque até o Estoque Máximo (considerando o giro durante o lead time).',
    howToAnalyze:
      'Aparece zerada quando o produto está com estoque saudável ou acima do máximo.',
    insight:
      'Exporte o Pedido CSV já filtrado por fornecedor para enviar cotações rapidamente.',
  },
  unitCost: {
    title: 'Custo Unitário',
    whatIs:
      'Último custo de compra unitário registrado no cadastro do ERP para este produto.',
    howToAnalyze:
      'Multiplicado pela Sugestão de Compra, determina o valor de Investimento necessário para o item.',
    insight:
      'Permite conferir rapidamente a coerência do custo antes de aprovar o pedido.',
  },
  itemInvestment: {
    title: 'Investimento do Item',
    whatIs:
      'Valor financeiro estimado (R$) necessário para comprar a quantidade sugerida deste produto.',
    howToAnalyze:
      'Ordene por Investimento para enxergar quais poucos itens concentram a maior parte do orçamento do pedido.',
    insight:
      'Facilita revisar os itens de maior desembolso antes de fechar a ordem de compra.',
    technicalNote: 'Investimento = Sugestão de Compra (un.) × Custo Unitário.',
  },
  status: {
    title: 'Status Operacional',
    whatIs:
      'Classificação automática do risco de estoque comparando a Autonomia do produto com o lead time e a política Mín–Máx.',
    howToAnalyze:
      'Ruptura Iminente (crítico), Abaixo do Mínimo (atenção), Estoque Saudável (ok) ou Acima do Máximo (excesso).',
    insight:
      'Use os botões de status no topo para fatiar o plano de ação do dia por prioridade.',
  },
} satisfies Record<string, InfoHelpContent>;
