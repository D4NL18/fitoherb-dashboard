import { InfoHelpContent } from '../../../shared/components/info-help/info-help.component';

/**
 * Copy didática dos guias contextuais `<app-info-help>` do módulo de Canibalização e Equilíbrio de Preço.
 * Textos 100% puros (sem HTML) para renderização segura via interpolação Angular.
 */
export const CANNIBALIZATION_HELP_COPY = {
  totalVictims: {
    title: 'Produtos canibalizados',
    whatIs:
      'Quantidade de SKUs do catálogo que perderam faturamento no período atual com migração comprovada de clientes para outros produtos.',
    howToAnalyze:
      'Observe também o subtítulo com a contagem de pares que estão destruindo margem — eles merecem prioridade imediata de ajuste de preço.',
    insight:
      'Nem toda migração é ruim: quando o cliente migra para um produto com margem maior, o portfólio ganha. Foque nos pares que reduzem a margem total.',
  },
  lostRevenue: {
    title: 'Faturamento perdido (canibalização)',
    whatIs:
      'Soma do faturamento que deixou de ser vendido nos produtos vítimas e foi capturado por itens canibalizadores do próprio portfólio.',
    howToAnalyze:
      'Compare o faturamento perdido com o Impacto líquido de margem logo abaixo: valores negativos indicam que a migração está corroendo o lucro bruto.',
    insight:
      'Priorize os SKUs com maior perda em reais e impacto negativo de margem para equilibrar preços primeiro.',
  },
  avgDrop: {
    title: 'Queda média atribuída',
    whatIs:
      'Percentual médio de redução de faturamento dos produtos vítimas que pode ser atribuído à migração de clientes para canibalizadores.',
    howToAnalyze:
      'É calculado sobre o faturamento do período anterior de cada vítima, isolando a parcela capturada por outros produtos.',
    insight:
      'Quedas acima de 25% costumam indicar forte sobreposição de preço ou posicionamento entre dois produtos semelhantes.',
  },
  topCategory: {
    title: 'Principal categoria afetada',
    whatIs:
      'Categoria (Tipo) que concentra o maior volume financeiro de faturamento perdido por canibalização no período analisado.',
    howToAnalyze:
      'Veja quantos SKUs da categoria estão afetados e o total em reais migrado para decidir se o ajuste deve ser pontual ou em toda a linha.',
    insight:
      'Use o filtro de Categoria na tabela abaixo para revisar a escada de preços dessa família de produtos em conjunto.',
  },
  currentPrice: {
    title: 'Preço atual (e Margem %)',
    whatIs:
      'Preço de venda vigente do produto vítima no catálogo e sua margem bruta percentual atual sobre esse preço.',
    howToAnalyze:
      'Compare o preço e a margem da vítima com os do principal canibalizador no painel de equilíbrio para verificar se há distorção na tabela.',
    insight:
      'Produtos com margem saudável têm mais espaço para um pequeno ajuste de preço sem sacrificar rentabilidade.',
  },
  revenueComparison: {
    title: 'Faturamento Anterior → Atual',
    whatIs:
      'Comparação direta entre o faturamento líquido do produto na janela anterior e o faturamento na janela atual de mesmo tamanho.',
    howToAnalyze:
      'A seta mostra a queda bruta de faturamento; combine essa leitura com o % Redução (Canib.) para saber quanto dessa queda migrou para outro SKU.',
    insight:
      'Se a queda total for muito maior que a perda por canibalização, pode haver também queda de demanda geral ou ruptura de estoque.',
  },
  reductionPct: {
    title: '% Redução (Canibalização)',
    whatIs:
      'Percentual do faturamento anterior da vítima que foi perdido especificamente devido à migração de compradores para outros SKUs.',
    howToAnalyze:
      'Tags vermelhas sinalizam severidade crítica, âmbar indica atenção moderada e verde/neutro indica impacto controlado.',
    insight:
      'Ordene por esta coluna para encontrar produtos cuja base de clientes está sendo rapidamente absorvida por concorrentes internos.',
  },
  lostRevenueCol: {
    title: 'R$ Perdido',
    whatIs:
      'Valor em reais do faturamento perdido pelo produto vítima atribuído à migração de clientes para os canibalizadores no período.',
    howToAnalyze:
      'Use em conjunto com o % Redução: um SKU de alto giro com -15% pode representar mais dinheiro perdido que um item pequeno com -60%.',
    insight:
      'Ordenar por R$ Perdido ajuda a atacar primeiro onde o retorno financeiro do ajuste de preço é mais rápido.',
  },
  topCannibalizer: {
    title: 'Principal Canibalizador',
    whatIs:
      'Produto do portfólio que mais recebeu clientes que antes compravam o SKU vítima no período anterior.',
    howToAnalyze:
      'Observe a contagem de clientes migrados e o selo de mecanismo (ex.: destruindo margem, upgrade de margem ou sobreposição de preço).',
    insight:
      'Clique em "Equilibrar preço" para comparar preço, margem e ver a sugestão matemática de reposicionamento entre os dois SKUs.',
  },
  victimSummaryRevenue: {
    title: 'Faturamento da Vítima na Janela',
    whatIs:
      'Faturamento líquido do produto vítima no período anterior comparado ao período atual na janela selecionada (em dias).',
    howToAnalyze:
      'Indica o tamanho financeiro do produto afetado e a magnitude da retração no período.',
    insight:
      'Quanto maior a base anterior de faturamento, maior a urgência de corrigir o desequilíbrio de preços.',
  },
  victimSummaryLoss: {
    title: 'Perda por Canibalização',
    whatIs:
      'Parcela da queda de faturamento da vítima atribuída aos clientes que migraram para os produtos canibalizadores listados abaixo.',
    howToAnalyze:
      'Mostra o impacto em reais e o percentual correspondente sobre o faturamento do período anterior.',
    insight:
      'Se um único canibalizador concentra mais de 60% dessa perda, um ajuste cirúrgico no par costuma resolver o problema.',
  },
  victimSummaryMargin: {
    title: 'Margem Atual da Vítima',
    whatIs:
      'Percentual de margem bruta e ganho em reais por unidade vendida do produto vítima com base no preço e custo atuais.',
    howToAnalyze:
      'Compare com o piso de margem mínima (20%) e com a margem do canibalizador para decidir se vale defender a vítima ou incentivar a migração.',
    insight:
      'Nunca reduza o preço da vítima abaixo do piso mínimo de margem apenas para recuperar volume.',
  },
  migratedClients: {
    title: 'Clientes migrados',
    whatIs:
      'Quantidade agregada de clientes distintos que compravam o produto vítima no período anterior e passaram a comprar este canibalizador no período atual.',
    howToAnalyze:
      'Quanto maior o número de clientes migrados, mais consistente é a evidência de substituição real (e não apenas uma compra isolada).',
    insight:
      'Migrações concentradas em muitos clientes indicam que o mercado enxerga os dois SKUs como substitutos diretos.',
  },
  attributedImpact: {
    title: 'Impacto atribuído a este canibalizador',
    whatIs:
      'Valor em reais da perda da vítima atribuída a este canibalizador específico e sua fatia percentual dentro de toda a canibalização da vítima.',
    howToAnalyze:
      'Os canibalizadores são ordenados do maior para o menor impacto atribuído.',
    insight:
      'Atue primeiro no canibalizador #1 quando ele concentra a maior parte do faturamento migrado.',
  },
  victimPrice: {
    title: 'Preço da Vítima',
    whatIs:
      'Preço de venda atual do produto que perdeu vendas (vítima) na comparação direta com este canibalizador.',
    howToAnalyze:
      'Compare com o preço do Canibalizador logo abaixo para entender se o cliente migrou buscando um item mais barato ou um substituto mais caro.',
    insight:
      'Se a vítima está mais cara sem entregar benefício percebido superior, clientes migram para o canibalizador mais acessível.',
  },
  cannibalizerPrice: {
    title: 'Preço do Canibalizador',
    whatIs:
      'Preço de venda atual do produto que capturou os clientes vindos da vítima.',
    howToAnalyze:
      'Compare diretamente com o preço da Vítima para avaliar o distanciamento de posicionamento (escada de preços).',
    insight:
      'Quando o canibalizador tem margem menor e preço muito próximo, reajustar o canibalizador para cima costuma ser a saída mais lucrativa.',
  },
  priceGap: {
    title: 'Gap de preço',
    whatIs:
      'Diferença percentual de preço entre a Vítima e o Canibalizador no cenário atual.',
    howToAnalyze:
      'Valores negativos indicam que a vítima está mais barata que o canibalizador; valores positivos indicam que a vítima está mais cara.',
    insight:
      'Um gap muito estreito entre dois itens da mesma categoria aumenta a sobreposição; já um gap excessivo puxa clientes para o mais barato.',
    technicalNote: 'Gap de preço (%) = (Preço da Vítima − Preço do Canibalizador) ÷ Preço do Canibalizador × 100.',
  },
  victimMargin: {
    title: 'Margem da Vítima',
    whatIs:
      'Margem bruta percentual atual obtida em cada venda do produto vítima.',
    howToAnalyze:
      'Compare com a margem do Canibalizador para saber se a migração está melhorando ou piorando a rentabilidade da empresa.',
    insight:
      'Se a vítima tem margem muito maior que o canibalizador, perder vendas dela reduz o lucro bruto total mesmo mantendo o faturamento.',
  },
  cannibalizerMargin: {
    title: 'Margem do Canibalizador',
    whatIs:
      'Margem bruta percentual atual do produto que absorveu os clientes da vítima.',
    howToAnalyze:
      'Se for superior à margem da vítima, a migração gera upgrade de margem; se for inferior, há destruição de margem.',
    insight:
      'Canibalizadores com margem superior podem ser mantidos ou promovidos sem prejuízo estratégico ao portfólio.',
  },
  marginDiff: {
    title: 'Diferença de margem (p.p.)',
    whatIs:
      'Diferença direta em pontos percentuais (p.p.) entre a margem do Canibalizador e a margem da Vítima.',
    howToAnalyze:
      'Valor positivo (+ p.p.) significa que o canibalizador entrega mais margem que a vítima; valor negativo (− p.p.) significa perda de margem na troca.',
    insight:
      'Use este número como critério de decisão: priorize correções onde a diferença é negativa (destruição de margem).',
    technicalNote: 'Diferença (p.p.) = Margem do Canibalizador (%) − Margem da Vítima (%).',
  },
  projectedGap: {
    title: 'Gap de preço projetado',
    whatIs:
      'Distância percentual de preço estimada entre Vítima e Canibalizador após aplicar os preços sugeridos de equilíbrio.',
    howToAnalyze:
      'Compare com o Gap de preço atual para visualizar quanto o reposicionamento afasta ou aproxima os dois produtos.',
    insight:
      'O gap projetado busca restaurar uma escada de preços saudável sem violar o piso mínimo de margem.',
  },
  suggestedCannibalPrice: {
    title: 'Preço sugerido (canibalizador)',
    whatIs:
      'Novo preço recomendado para o produto canibalizador a fim de reduzir a migração indesejada ou recuperar margem.',
    howToAnalyze:
      'O percentual entre parênteses mostra o reajuste necessário em relação ao preço atual do canibalizador.',
    insight:
      'Antes de aplicar, valide na aba Elasticidade qual o impacto estimado desse reajuste no volume e na cobertura de estoque.',
  },
  suggestedVictimPrice: {
    title: 'Preço sugerido (vítima)',
    whatIs:
      'Novo preço recomendado para o produto vítima recuperar competitividade interna sem comprometer a margem mínima.',
    howToAnalyze:
      'Verifique o percentual de variação entre parênteses e confirme se o valor sugerido permanece acima do piso de margem mínima (20%).',
    insight:
      'Reduções na vítima só são recomendadas quando há folga de margem e elástico retorno esperado de volume.',
  },
  marginFloor: {
    title: 'Piso de margem mínima (20%)',
    whatIs:
      'Menor preço de venda permitido para o produto vítima mantendo pelo menos 20% de margem bruta sobre o preço.',
    howToAnalyze:
      'Atua como trava de segurança: nenhuma recomendação de preço do sistema sugere vender abaixo desse limite.',
    insight:
      'Se o preço sugerido encostar no piso, prefira ajustar o preço do canibalizador em vez de baixar ainda mais a vítima.',
    technicalNote: 'Piso (20%) = Custo unitário ÷ (1 − 0,20).',
  },
} satisfies Record<string, InfoHelpContent>;
