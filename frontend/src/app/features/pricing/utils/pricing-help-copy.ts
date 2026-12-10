import { InfoHelpContent } from '../../../shared/components/info-help/info-help.component';

/**
 * Copy didática dos guias contextuais `<app-info-help>` do módulo de Preços e Descontos (Pricing Predictor).
 * Textos 100% puros (sem HTML) para renderização segura via interpolação Angular.
 */
export const PRICING_HELP_COPY = {
  overview: {
    title: 'Precificação Compensatória em Cesta Fechada',
    whatIs:
      'Calcula novos preços sugeridos para o catálogo combinando descontos em produtos Âncora (atração) com ajustes sutis em produtos Compensadores (proteção de margem).',
    howToAnalyze:
      'Filtre por Papel Estratégico (Âncoras, Compensadores ou Neutros) ou por Marca para auditar os reajustes antes de exportar a tabela CSV.',
    insight:
      'Em vez de dar desconto linear em toda a loja, concentrar competitividade nos itens âncora e compensar na cesta protege o lucro bruto total.',
  },
  strategicRole: {
    title: 'Papel Estratégico (Âncora, Compensador, Neutro)',
    whatIs:
      'Classificação do papel comercial de cada SKU na estratégia de cesta fechada: Âncoras atraem pedidos, Compensadores preservam margem e Neutros mantêm preço estável.',
    howToAnalyze:
      'Âncoras recebem redução competitiva para puxar fluxo; Compensadores recebem reajustes controlados; Neutros não sofrem alteração agressiva.',
    insight:
      'Valide se os SKUs classificados como Âncora correspondem realmente aos itens de maior visibilidade de preço junto aos seus clientes.',
  },
  currentPrice: {
    title: 'Preço Vigente',
    whatIs:
      'Preço de venda atual cadastrado no ERP para cada produto ativo do catálogo antes da simulação prescritiva.',
    howToAnalyze:
      'Serve como base de comparação direta para avaliar o tamanho do ajuste proposto na coluna Novo Preço.',
    insight:
      'Confirme se itens críticos estão com a tabela atualizada no ERP antes de exportar o novo preço.',
  },
  newPrice: {
    title: 'Novo Preço Sugerido',
    whatIs:
      'Preço final recomendado pelo motor de otimização considerando o papel estratégico do SKU, a estratégia escolhida e as travas de segurança.',
    howToAnalyze:
      'Compare com o Preço Vigente e verifique a Regra Comercial aplicada ao lado para entender o motivo exato do valor sugerido.',
    insight:
      'Use o botão Parâmetros para alternar entre perfis Leve, Equilibrado e Agressivo caso deseje testar outro nível de intensidade.',
  },
  variationPct: {
    title: 'Variação (%)',
    whatIs:
      'Diferença percentual entre o Novo Preço sugerido e o Preço Vigente do produto.',
    howToAnalyze:
      'Valores negativos indicam desconto estratégico (típico de Âncoras); valores positivos indicam reajuste compensatório (típico de Compensadores); 0,0% indica manutenção.',
    insight:
      'Ordene por Variação para revisar rapidamente os maiores descontos e maiores acréscimos antes de aprovar a nova tabela.',
  },
  commercialRule: {
    title: 'Regra Comercial',
    whatIs:
      'Justificativa transparente da regra de precificação ou trava de segurança que determinou o Novo Preço deste SKU.',
    howToAnalyze:
      'Permite auditar por que um produto recebeu desconto, aumento compensatório ou foi mantido inalterado (ex.: trava de elasticidade ou piso de margem).',
    insight:
      'Garante governança comercial: nenhuma alteração de preço acontece como "caixa-preta".',
  },
} satisfies Record<string, InfoHelpContent>;
