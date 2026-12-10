/**
 * Textos dos tooltips ⓘ do Dashboard de Vendas, em linguagem simples. Só existem para o que não é óbvio.
 * A rastreabilidade com as regras de negócio (P-174..P-193) fica em `business_rules/dashboard-vendas.md`, não na tela.
 */
import { InfoHelpContent } from '../../../shared/components/info-help/info-help.component';

export const DASHBOARD_HELP = {
  forecast: {
    title: 'Previsão do dia',
    whatIs: 'Soma do que já foi faturado hoje com os pedidos de hoje que ainda aguardam faturamento.',
    howToAnalyze: 'Compare a previsão com a meta do dia: a barra cheia mostra o faturado, a hachurada o que ainda vai virar nota.',
    insight: 'Se a previsão está abaixo da meta no meio da tarde, ainda há tempo de priorizar a separação e o faturamento dos pedidos em aberto.',
    technicalNote: 'Meta do dia = (meta do mês − faturado até ontem) ÷ dias úteis restantes, incluindo hoje.',
  },
  openOrders: {
    title: 'Pedidos em aberto',
    whatIs: 'Pedidos de hoje que ainda não viraram nota, com o valor total a faturar e a etapa em que estão.',
    howToAnalyze: 'Os selos mostram onde o pedido está parado: análise, separação etc.',
    insight: 'Etapas com muitos pedidos indicam gargalo; clique no cartão para ver a lista por etapa.',
  },
  discounts: {
    title: 'Descontos',
    whatIs: 'Venda bruta menos venda líquida. O percentual é sobre a venda bruta.',
    howToAnalyze: 'O desconto é derivado do preço praticado contra o preço de tabela.',
    insight: 'Descontos concentrados em poucos vendedores aparecem na tabela logo abaixo.',
  },
  cmv: {
    title: 'CMV (custo da mercadoria vendida)',
    whatIs: 'Soma de quantidade × custo registrado na movimentação de saída. O percentual é sobre a venda líquida.',
    howToAnalyze: 'Para pedidos ainda não faturados, o custo é estimado pelo custo médio do produto.',
    insight: 'CMV subindo sem queda de preço indica mix de itens de custo mais alto.',
  },
  grossMargin: {
    title: 'Margem bruta',
    whatIs: 'Venda líquida menos CMV. O percentual é sobre a venda líquida.',
    howToAnalyze: 'Fica verde quando está igual ou acima da margem média do mês.',
    insight: 'O custo de ICM é exibido só como informação e não é subtraído da margem.',
  },
  promo: {
    title: 'Venda em promoção',
    whatIs: 'Soma das vendas de itens com promoção ativa; o percentual é sobre a venda líquida.',
    howToAnalyze: 'Acompanhe quanto do faturamento do dia depende de preço promocional.',
    insight: 'Percentual alto de promoção costuma pressionar a margem.',
  },
  icmsSt: {
    title: 'ICMS-ST',
    whatIs: 'Imposto de substituição tributária destacado nas notas do dia.',
    howToAnalyze: 'Informativo; não entra no cálculo da margem exibida.',
    insight: 'Variações grandes costumam refletir o mix de produtos sujeitos à substituição tributária.',
  },
  icmsCost: {
    title: 'Custo ICM',
    whatIs: 'Custo de ICM registrado nas movimentações de venda do dia.',
    howToAnalyze: 'Exibido apenas como informação: a margem exibida é venda líquida menos CMV.',
    insight: 'Use só como referência de custo tributário; a margem exibida não desconta este valor.',
  },
  discountBySeller: {
    title: 'Desconto por vendedor',
    whatIs: 'Para cada vendedor, quanto foi cedido sobre o preço de tabela hoje e quanto da receita foi em promoção.',
    howToAnalyze: 'A barra mostra o percentual sobre a tabela; o traço marca o limite de alerta que você definiu.',
    insight: 'Vendedor acima do limite aparece em vermelho; abra a venda para entender se foi promoção ou negociação.',
  },
  revenue: {
    title: 'Faturamento',
    whatIs: 'Faturamento líquido do período, com devoluções abatidas.',
    howToAnalyze: 'O período vai do início (dia, segunda-feira, dia 1 ou 1º de janeiro) até a data de referência.',
    insight: 'As comparações cortam o período anterior e o ano anterior exatamente no mesmo ponto.',
  },
  goal: {
    title: 'Meta de faturamento',
    whatIs: 'Meta mensal da empresa, cadastrada aqui. Sem meta cadastrada, usamos a soma das metas dos vendedores no ERP como referência.',
    howToAnalyze: 'O marcador mostra quanto já deveria ter sido atingido considerando os dias úteis decorridos.',
    insight: 'A meta diária é recalculada com o que falta e os dias úteis restantes.',
  },
  marginKpi: {
    title: 'Margem bruta do período',
    whatIs: 'Venda líquida menos CMV, em R$ e em % da venda líquida.',
    howToAnalyze: 'Os comparativos da porcentagem são em pontos percentuais (p.p.).',
    insight: 'Margem em queda com faturamento em alta sugere desconto ou mix menos rentável.',
  },
  ordersPerCustomer: {
    title: 'Pedidos por cliente',
    whatIs: 'Notas de venda divididas pelo número de clientes; cada pedido corresponde a uma nota.',
    howToAnalyze: 'Mostra a frequência de compra no período.',
    insight: 'Frequência maior com ticket menor é típica de reposição pulverizada.',
  },
  mix: {
    title: 'Mix médio por pedido',
    whatIs: 'Média, por nota de venda, de produtos distintos (SKUs) vendidos.',
    howToAnalyze: 'Quanto maior, mais variado é o pedido.',
    insight: 'Mix crescente indica boa venda cruzada.',
  },
  evolution: {
    title: 'Evolução no período',
    whatIs: 'Faturamento acumulado do período, comparado à meta acumulada e ao período anterior no mesmo eixo.',
    howToAnalyze: 'Em Dia, vira barras por hora; em Ano, pontos por mês.',
    insight: 'Linha acima da meta tracejada indica que o período está adiantado.',
  },
  cities: {
    title: 'Distribuição geográfica',
    whatIs: 'Faturamento por cidade e UF no período. O raio da bolha é proporcional à raiz quadrada do faturamento.',
    howToAnalyze: 'A lista ao lado é a versão completa do mapa; passe o mouse ou foque numa linha para destacar a bolha.',
    insight: 'Cidades sem coordenada entram na lista, mas não aparecem no mapa.',
  },
  abc: {
    title: 'Curva ABC',
    whatIs: 'Itens ordenados por faturamento líquido: A até 80% do total acumulado, B até 95% e C o restante.',
    howToAnalyze: 'Use os selos para filtrar por classe e a busca para encontrar um item.',
    insight: 'Poucos itens A concentram a maior parte do faturamento; proteja o estoque e o relacionamento deles.',
    technicalNote: 'No ABC de clientes o código exibido é um pseudônimo, não o código do ERP.',
  },
} satisfies Record<string, InfoHelpContent>;

export type DashboardHelpKey = keyof typeof DASHBOARD_HELP;
