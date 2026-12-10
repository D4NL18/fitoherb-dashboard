import { InfoHelpContent } from '../../../shared/components/info-help/info-help.component';

/**
 * Copy didática dos guias contextuais `<app-info-help>` do módulo de Cross-sell (O que oferecer junto).
 * Textos 100% puros (sem HTML) para renderização segura via interpolação Angular.
 */
export const CROSS_SELL_HELP_COPY = {
  lift: {
    title: 'Lift (vezes mais que o normal)',
    whatIs:
      'Mede quantas vezes mais provável é este produto sair no mesmo pedido do item consultado, em comparação com sua frequência habitual em pedidos comuns.',
    howToAnalyze:
      'Valores acima de 1,0× indicam associação positiva real; quanto maior o multiplicador (ex.: 3,0× ou mais), mais forte é a afinidade de compra conjunta.',
    insight:
      'Priorize itens com Lift alto e boa base de pedidos em comum para montar kits, combos ou abordagem ativa no televendas.',
    technicalNote: 'Lift(A→B) = Confiança(A→B) ÷ Suporte(B).',
  },
  commonOrders: {
    title: 'Pedidos em comum',
    whatIs:
      'Quantidade absoluta de pedidos históricos em que o produto consultado e esta sugestão foram comprados juntos pelo mesmo cliente.',
    howToAnalyze:
      'Avalia a solidez estatística da recomendação: um Lift alto com poucos pedidos pode ser coincidência, enquanto muitos pedidos confirmam um padrão recorrente.',
    insight:
      'Use o número de pedidos em comum junto ao Lift para separar oportunidades comprovadas de achados pontuais.',
  },
  customerDormant: {
    title: 'Produto dormente (Parou há N dias)',
    whatIs:
      'Produto que este cliente já costumava comprar no passado e tem alta afinidade com sua cesta atual, mas deixou de pedir recentemente.',
    howToAnalyze:
      'Quanto maior o número de dias desde a última compra em um item recorrente, maior a chance de o cliente ter migrado para um concorrente ou esquecido a reposição.',
    insight:
      'Itens dormentes têm altíssima taxa de conversão na abordagem comercial: o cliente já conhece e confia no produto.',
  },
  customerNeverBought: {
    title: 'Nunca comprou (Oportunidade inédita)',
    whatIs:
      'Produto que o cliente ainda não adquiriu, mas que é frequentemente comprado junto com os itens já presentes no histórico dele por clientes de perfil semelhante.',
    howToAnalyze:
      'Leia a explicação ao lado para saber qual produto da cesta atual puxa esta recomendação e com qual frequência ela ocorre.',
    insight:
      'Ideal para expandir o mix da conta e aumentar o ticket médio oferecendo complementos naturais ao que o cliente já compra.',
  },
} satisfies Record<string, InfoHelpContent>;
