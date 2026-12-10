import { InfoHelpContent } from '../../../shared/components/info-help/info-help.component';

/**
 * Copy didática dos guias contextuais `<app-info-help>` do módulo de Churn de Clientes.
 * Textos 100% puros (sem HTML) para renderização segura via interpolação Angular.
 */
export const CHURN_HELP_COPY = {
  kpiAtRisk: {
    title: 'Clientes Em Risco',
    whatIs:
      'Total de clientes ativos cujo tempo sem comprar já ultrapassou com folga a cadência típica de recompra, colocando o faturamento mensal em risco real de perda.',
    howToAnalyze:
      'Acompanhe também a Receita mensal em risco logo abaixo para dimensionar o impacto financeiro total dessa carteira.',
    insight:
      'Comece a semana pelos clientes Em Risco ordenados pelo maior Score de prioridade — onde cada contato protege mais receita.',
  },
  kpiAlert: {
    title: 'Clientes Em Alerta',
    whatIs:
      'Clientes que passaram da sua cadência típica (acima de 1,0× do intervalo habitual), mas ainda estão em uma janela inicial de atraso.',
    howToAnalyze:
      'Funciona como radar preventivo: o cliente ainda não esfriou, mas já está atrasado em relação ao próprio ritmo histórico.',
    insight:
      'Um contato leve de acompanhamento ou oferta de reposição nesta fase evita que o cliente evolua para Em Risco.',
  },
  kpiHealthy: {
    title: 'Clientes Saudáveis',
    whatIs:
      'Clientes comprando dentro do intervalo esperado conforme sua cadência individual ou régua padrão.',
    howToAnalyze:
      'Quanto maior a proporção de clientes saudáveis na carteira, maior a previsibilidade de receita recorrente.',
    insight:
      'Clientes saudáveis são o melhor público para ações de cross-sell e introdução de lançamentos.',
  },
  kpiInactive: {
    title: 'Inativos antigos (> 180d)',
    whatIs:
      'Clientes sem pedidos há mais de 180 dias, segregados em uma fila própria para não poluir a priorização diária de retenção ativa.',
    howToAnalyze:
      'Como o vínculo comercial já foi interrompido há mais de 6 meses, exigem campanhas dedicadas de reativação.',
    insight:
      'Trabalhe esta fila em ações pontuais de reconquista sem tirar o foco dos clientes Em Risco recuperáveis no curto prazo.',
  },
  daysWithoutPurchase: {
    title: 'Dias sem comprar',
    whatIs:
      'Quantidade de dias corridos desde a data do último pedido válido registrado para o cliente até a data de referência da base.',
    howToAnalyze:
      'Deve ser sempre comparado à Cadência típica do próprio cliente: 45 dias pode ser crítico para quem compra a cada 15 dias, mas normal para quem compra a cada 60 dias.',
    insight:
      'Nunca julgue urgência apenas pelos dias parados; combine com a cadência típica e o faturamento médio mensal.',
  },
  typicalCadence: {
    title: 'Cadência típica (e Régua)',
    whatIs:
      'Intervalo mediano habitual em dias entre pedidos consecutivos deste cliente (gap típico) e a régua de referência usada para classificar atraso.',
    howToAnalyze:
      'Para clientes com histórico curto, aplica-se a régua padrão de referência. Essa proteção evita falsos alarmes em clientes bimestrais ou trimestrais.',
    insight:
      'Ajuda o vendedor a entender o ciclo real de consumo do cliente antes de ligar para cobrar um novo pedido.',
  },
  avgMonthlyRevenue: {
    title: 'Faturamento médio mensal',
    whatIs:
      'Receita líquida média que este cliente gera por mês no histórico recente considerado pelo modelo.',
    howToAnalyze:
      'Representa o peso financeiro da conta dentro da carteira do vendedor.',
    insight:
      'Combinado com o atraso relativo, determina quanto dinheiro está em jogo se a conta for perdida.',
  },
  priorityScore: {
    title: 'Score de prioridade',
    whatIs:
      'Receita em risco ponderada pela urgência do atraso, usada para ordenar quem deve ser contatado primeiro.',
    howToAnalyze:
      'Quanto maior o valor em reais do Score, maior o impacto esperado de recuperar o cliente hoje. Um cliente de R$ 50 mil atrasado há 70 dias tem prioridade maior que um de R$ 2 mil há 120 dias.',
    insight:
      'Siga a lista do maior para o menor Score para maximizar a receita preservada por hora de trabalho comercial.',
    technicalNote: 'Score = Faturamento médio mensal × Fator de urgência (dias sem comprar ÷ régua, limitado a 2,0×).',
  },
  lastOrder: {
    title: 'Último pedido',
    whatIs: 'Data em que foi faturado o pedido mais recente registrado para este cliente.',
    howToAnalyze: 'Permite localizar rapidamente há quanto tempo o relacionamento comercial esfriou.',
    insight: 'Combine com os produtos que o cliente deixou de comprar para montar uma abordagem contextualizada.',
  },
  quarterlyTrend: {
    title: 'Tendência trimestral',
    whatIs:
      'Variação percentual do faturamento do cliente nos últimos 3 meses em comparação aos 3 meses imediatamente anteriores.',
    howToAnalyze:
      'Quedas expressivas sinalizam redução gradual de share de carteira mesmo antes de o cliente parar de comprar completamente.',
    insight:
      'Clientes com tendência trimestral negativa merecem investigação sobre preço, mix ou atendimento antes do churn total.',
  },
  monthlyHistory: {
    title: 'Faturamento mensal recente',
    whatIs:
      'Evolução mês a mês do faturamento líquido e da quantidade de pedidos do cliente nos meses recentes.',
    howToAnalyze:
      'Observe se houve queda abrupta (ruptura ou perda pontual) ou declínio progressivo ao longo dos meses.',
    insight:
      'Ajuda a diferenciar um atraso eventual de uma perda estrutural de volume na conta.',
  },
  lostProducts: {
    title: 'Produtos que deixou de comprar (> 60 dias)',
    whatIs:
      'SKUs relevantes no histórico deste cliente que não aparecem em nenhum pedido há mais de 60 dias.',
    howToAnalyze:
      'Ordenados pelo faturamento histórico que representavam, com a data da última compra de cada item.',
    insight:
      'Leve exatamente esta lista para a ligação com o cliente — é o roteiro mais objetivo para reabrir o pedido.',
  },
} satisfies Record<string, InfoHelpContent>;
