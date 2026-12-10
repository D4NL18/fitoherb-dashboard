# STATE — Dashboard de Vendas · UX Review (Etapa 4 / Vibe Check)

**Data:** 2026-12-10 · **Branch:** `feature/dashboard-vendas` · **Auditor:** `ux_reviewer`
**Escopo:** `frontend/src/app/features/dashboard/` e item "Dashboard" da navbar.
**Fonte da verdade:** `design/plans/dashboard-vendas.md`, `DESIGN_SYSTEM.md`, `rules/frontend-*.md`, pedidos explícitos do usuário (minimalista, mapa = anexo 1, ABC = anexo 2, relatório do dia no topo).
**Método:** leitura estática de TS/SCSS e cálculo de larguras/contrastes a partir dos tokens. Não foi feita renderização em navegador (o dev só validou 1440 e 500 px).
**Aceito de partida:** tema "Papel & Tinta" (verde-erva) usando tokens semânticos em vez do teal literal do plano.

## Veredito: REPROVADO (1 bloqueante de responsividade, de correção pequena)

Fidelidade ao plano, aos anexos 1 e 2 e ao filtro Anti-IA é alta. Não há AI Purple, glass, emoji mágico, hero genérico, título em itálico nem buzzword. Há pareamento Signika + Source Sans, tokens quase 100% consumidos, skeleton por bloco, empty/error por bloco e modais com foco preso. Há **um bloqueante**: layout quebrado entre 1024 e 1279 px. Corrigido ele, o veredito passa a **APROVADO COM RESSALVAS**, sujeito aos itens "importante".

---

## BLOQUEANTE

### B1. Faixa 1024–1279 px: cartões operacionais espremidos em 4 colunas dentro de 5/12 da largura
- `styles/_dashboard-global.scss:57-59, 74-78` só troca o grid para 8 colunas e empilha os spans em `<= 1023.98px`. Entre 1024 e 1279 continua o grid de 12 colunas e `dsh-span-5` mantém 5/12 da largura.
- `today-ops-grid.component.scss:25-27` força 4 colunas em `768–1279`. Em 1100 px o grid de ops tem cerca de 429 px, ou seja ~95 px por cartão e ~55 px úteis depois do padding de 20 px. Valores como "R$ 1.455,96" (1,5 rem) quebram no meio por causa do `overflow-wrap: anywhere`, e o título com ícone + ⓘ vira 3 linhas.
- O plano (§5) manda, em 1024–1279: grid de 8 colunas, **Previsão do dia em linha inteira** e cartões operacionais **4×1**. O código só faz isso em `<=1023`.
- **Correção:** subir `$bp-small` (e o switch para 8 colunas e os spans empilhados) para `1279.98px`. Isso reproduz o plano e deixa o 4×1 de `today-ops-grid` válido. Alternativa mínima: limitar a regra de 4 colunas a `max-width: 1023.98px`. Nesse caso 2×2 em ~397 px ainda fica apertado, então a primeira opção é melhor.

---

## IMPORTANTE

### I1. Composição da venda: valores podem quebrar em 1024–~1180 px
- `today-composition-card.component.scss:3-7, 14`: 5 colunas com `padding: 0 16px` dão ~155–171 px úteis por passo em 1024 px. "R$ 294.501,23" em 1,5 rem Signika 700 mede ~165–175 px, então fica no limite e `.dsh-value` tem `overflow-wrap: anywhere`.
- **Correção:** estender o layout 3+2 (`:42-46`) até `<= 1279.98px`, junto com B1, ou reduzir `dsh-value--lg` para `1.25rem` nesse card em `<1280`.

### I2. Cartões operacionais em celular (320–414 px)
- `today-ops-grid.component.scss:28-30` mantém 2 colunas. Em 375 px sobram ~135 px úteis por cartão; "R$ 1.455,96" (1,5 rem ≈ 145 px) quebra no meio e "Pedidos em aberto" + ícone + ⓘ ocupa 3 linhas. Em 320 px piora.
- **Correção:** abaixo de 480 px usar 1 coluna, ou `font-size: 1.25rem` + `overflow-wrap: normal` nos valores desse grid. Idem `.dsh-value--lg` dos KPIs no mobile.

### I3. Curva ABC no celular: tabela com rolagem horizontal interna
- `abc-table.component.scss:25-28` só esconde a coluna `%` e limita o nome a 150 px. Somando #, nome (150), valor, acumulado (`min-width:100` + texto) e selo dá ~550 px para ~320 px úteis. O selo A/B/C (informação principal do anexo 2) fica fora da tela.
- O plano (§5) e o próprio STATE do dev dizem que ABC vira cartões/linha compacta no mobile.
- **Correção:** em `<768px` renderizar cada linha em 2 linhas: (1) `# nome` + selo; (2) `valor · % · mini-barra acumulada`. Ou esconder `Valor` e manter selo + acumulado. Nunca deixar o selo fora do viewport.

### I4. Chips de classe A/B/C sem nome acessível
- `abc-table.component.ts:42-45`: o selo com a letra está `aria-hidden="true"`, então o botão é lido só como "211, botão, não pressionado". Leitor de tela não distingue A, B e C.
- **Correção:** `<span class="dsh-sr-only">Classe {{ cls }}:</span>` antes da contagem, ou `[attr.aria-label]="'Classe ' + cls + ', ' + counts()[cls] + ' itens'"` no botão.

### I5. `aria-label` em `<p>` (não é lido de forma confiável) nos números principais
- `today-forecast-card.component.ts:39`, `revenue-goal-card.component.ts:33`, `kpi-card.component.ts:26`. `aria-label` em elemento sem papel (parágrafo) é ignorado por NVDA/JAWS em vários casos, então o "por extenso" do plano §6 não chega ao usuário.
- **Correção:** manter o número visível com `aria-hidden="true"` e adicionar `<span class="dsh-sr-only">Previsão do dia: …</span>` (padrão já usado em `delta.component.ts`), ou `role="text"`/`role="img"` no `<p>`.

### I6. Excesso de informação vs. pedido "minimalista, sem informação solta"
Contagem estática: ~21 cartões, ~27 ícones ⓘ, 2 deltas por KPI.
- **Ícones ⓘ:** mantêm-se onde o conceito não é óbvio (Previsão, CMV, Margem, ICMS-ST, Custo ICM, Meta, Curva ABC, Descontos). Remover de: NF-e, Ticket médio, Clientes atendidos, Venda bruta, Venda líquida (`today-ops-grid.component.ts:29,65,79`; `today-composition-card.component.ts:28,38`), e dos títulos de Ranking/Faturamento mensal. Isso tira ~10 pontos de ruído.
- **Linha secundária da Composição** (`today-composition-card.component.ts:56-69`): "Promoção · ICMS-ST · Custo ICM" com 3 ⓘ já é a parte mais "solta" do relatório. Agrupar sob um `<details>`/"Ver impostos e promoção" fechado por padrão, ou deixar só Promoção e levar ICMS-ST/Custo ICM para o modal.
- **Desconto por vendedor** tem 6 colunas (`seller-discount-table.component.ts:53-59`). Para o objetivo (achar quem passou do limite) bastam `#`, Vendedor, Desconto % com barra/limite e Receita. "Em promoção" pode ir para uma linha cinza abaixo do nome do vendedor.
- **Numerais circulados** nos títulos de seção (`dashboard-page.component.ts:70,110`; `sections.component.ts:20,50,75`) são decoração que o plano não pede e leitores de tela leem como "dígito um circulado". Remover os numerais.
- **Dica duplicada do mapa:** `sections.component.ts:50-53` ("183 praças com venda no período") repete o rodapé "168 cidades em 3 UFs" (`city-map.component.ts:138-146`) e usa vocabulário diferente (praças vs cidades). Remover o hint do cabeçalho e padronizar para "cidades".
- **Cartões clicáveis sem pista visual:** "Pedidos em aberto" e os 5 KPIs abrem modal, mas a única dica é o cursor (`dsh-card__hit`). Para "intuitivo", incluir um chevron ou "Ver detalhes" discreto no canto do card, visível também no foco.

### I7. Microcopy: códigos internos e jargão de projeto nos tooltips
- `utils/dashboard-help-copy.ts`: 28 ocorrências de "(P-187)", "(P-185)", "(P-190)" etc. aparecem para o usuário final; `:12` mostra a fórmula com "(P-185)".
- `:90` ("A origem exata deste valor na margem ainda está em validação com a controladoria") expõe pendência interna na tela.
- `:14-19` (`pace`) não é usado em nenhum componente; ou liga-se ao ritmo/projeção, ou apaga-se.
- **Correção:** remover todos os "(P-XXX)" do texto exibido (manter a rastreabilidade em comentário/`technicalNote` restrita) e reescrever `icmsCost.insight` sem a admissão de pendência.

### I8. Filtro sticky ocupa ~20% da tela no celular
- `period-filter.component.scss:1-10, 41-47`: no mobile o bloco sticky empilha segmented + data + frase de comparação (~130–140 px em 375×667).
- **Correção:** em `<768px` manter sticky só o segmented; data e frase ficam fora do sticky (ou frase em uma linha com `text-overflow: ellipsis`). A barra também aparece **acima** do título "② Período" que ela rotula, o que é estranho; resolver tirando o numeral e o título duplicado, ou movendo o título para antes do filtro.

### I9. Navbar com 6 itens pode transbordar entre 769 e ~1150 px
- `navbar.component.scss:62-77`: links `nowrap` com `padding: 8px 16px`, ícone + label; sem regra de colapso até 768 px. Com o "Dashboard" a soma estimada (links ~770 px + logo + pílula + gaps) fica acima de 1000–1100 px.
- Validar visualmente em 800, 900, 1024 e 1100 px. Se estourar, reduzir `padding` para `8px 12px` entre 769 e 1279 ou esconder o ícone nesse intervalo. Fora do escopo do dashboard, mas a regressão foi introduzida por esta feature.

### I10. Estado "Hoje sem vendas" ausente nos cartões do dia
- `dashboard-page.component.ts:74-88`: se `today.data` vem zerado (domingo, feriado, início do expediente) a tela mostra R$ 0,00 em 12 números, barra vazia e cascata de zeros. Só o card de desconto tem empty state (`seller-discount-table.component.ts:46`).
- **Correção:** quando `invoices.count === 0 && openOrders.count === 0`, trocar a Composição por um `app-dsh-empty-state` ("Nenhuma venda faturada hoje ainda") ou, no mínimo, atenuar a cascata. O plano (§4, Empty) pede esse tratamento.

### I11. Skeleton diferido não reproduz a geometria
- `dashboard-page.component.ts:169,175,181`: os 3 `@placeholder` são um único cartão de largura total, enquanto o conteúdo real são 2 cartões lado a lado (Quem vende, ABC) ou mapa + lista (Onde vende). Causa salto de layout (CLS) quando o `@defer` dispara e contradiz "skeleton com a geometria final".
- `section-skeleton.component.ts:13`: `aria-label` em `div` sem papel não é anunciado. Usar `role="status"` + `<span class="dsh-sr-only">`.
- **Correção:** os placeholders de ③ e ⑤ devem ser 2 `app-dsh-skeleton` em `dsh-span-6`; ④ deve ser 2/3 + 1/3. Hoje `abc-table.component.ts:44` mostra chips "A 0, B 0, C 0" durante o carregamento; exibir "—" enquanto `state().data` for nulo.

---

## MENOR

| # | Arquivo:linha | Achado | Sugestão |
| :-- | :-- | :-- | :-- |
| M1 | `_dashboard-global.scss:192-246, 98-106` | Estado `:active` (pressionado) inexistente em `.dsh-btn`, `.dsh-chip`, cartões clicáveis. O "Active" do plano (selecionado) existe via `aria-pressed`/`is-active`. | `&:active:not(:disabled){transform:none; background-color:var(--bg-muted)}` |
| M2 | `_dashboard-global.scss:248-258`; `goal-modal.component.scss:21` | `.dsh-input` não tem estado de erro: o modal de meta seta `aria-invalid`, mas sem borda/ícone/mensagem de erro. Também não há feedback para o limite de desconto fora de 0–100. | `.dsh-input[aria-invalid='true']{border-color:var(--color-danger); }` + texto de erro com ícone junto ao campo |
| M3 | `period-evolution-chart.component.scss:7,16` | Linha "período anterior" usa `--border-strong` (#9E9686) sobre branco: ~2,9:1, abaixo de 3:1 para gráfico (WCAG 1.4.11). | Usar `--text-muted` (#666F67, ~5,3:1) |
| M4 | `period-evolution-chart.component.ts:37-39` | Gráfico de evolução sem tooltip/hover e com `<desc>` genérico, sem valores. O plano pede equivalente acessível e legível. | Incluir no `desc` o acumulado final, a meta acumulada e o período anterior; opcionalmente linha vertical com valor no hover/foco |
| M5 | `today-forecast-card.component.scss:52` | `.minis__message` (`dsh-caption`, `--text-muted`) sobre `--bg-subtle` ≈ 4,2:1 (< 4,5:1). | Usar `--text-secondary` nesse bloco |
| M6 | `abc-table.component.ts:58, 67` | Região rolável com `tabindex="0"` sem `role="region"`; cabeçalho "Cl." é abreviação opaca. | `role="region"` + `aria-label` (já existe) e cabeçalho "Classe" visível ou sr-only |
| M7 | `abc-table.component.ts:56`; `city-map.component.ts:134` | Empty states de filtro sem CTA (plano: ícone + texto + CTA). | Botão "Limpar filtros" nos dois |
| M8 | `dashboard-page.component.ts:131-143`; `_dashboard-global.scss:79-82` | No celular os 5 KPIs ficam 2+2+1 (Mix sozinho com meia largura). | `grid-column: 1 / -1` para o último, ou 2 colunas só com os 4 primeiros |
| M9 | `city-map.component.ts:47` | `FALLBACK_COLOR = '#1D4528'` é hex inline (regra de tokens). | Ler `--color-primary` e, se vazio, `currentColor`/falha explícita; ou remover o fallback |
| M10 | Vários SCSS (`gap: 6px`, `margin-right: 5px/6px`, `height: 5px/14px`, `padding: 2px 8px`) | Valores fora do grid de 4/8 e sem token. Impacto visual baixo. | Mapear para `--space-1/2` ou criar `--space-1-5` (6px); alturas de barra em tokens `--bar-height-*` |
| M11 | `modal-shell.component.ts:69-73` | Foco inicial vai ao botão "Fechar" em todos os modais. No modal de meta o campo é o alvo natural. | `autofocus`/foco no primeiro campo editável quando existir |
| M12 | `modal-shell.component.ts:80-84` | `document:keydown.escape` fecha o modal mesmo quando o Esc deveria fechar só o popover do ⓘ aberto dentro dele. Verificar a ordem no `InfoHelpComponent`. | Se ocorrer, tratar `event.defaultPrevented` ou checar se há popover aberto |
| M13 | `dashboard-page.component.ts:120` | `is-refreshing` (opacidade 0,7) sem `aria-busy`. | `[attr.aria-busy]="store.overview().isLoading"` |
| M14 | `period-filter.component.scss:1-10` | Em viewport > 1440 o fundo/borda do sticky só cobre a largura de `.dsh-page` (max 1440). | Aplicar o fundo no wrapper full-width ou aceitar (cosmético) |
| M15 | `monthly-revenue-chart.component.ts:21`; `period-evolution-chart.component.ts:22` | Títulos de gráfico são rótulos ("Faturamento mensal 2026"), não insights. O plano aprovou esses títulos; sugestão para uma próxima iteração. | Subtítulo dinâmico: "Dez em 25,7% da meta" / "Acumulado 12% acima de novembro" |
| M16 | `seller-discount-table.component.scss:8` | Em 768–~900 px a tabela (`bar-col` ≥ 220 px) gera rolagem horizontal interna. | Reduzir `min-width` da coluna a 160 px em tablet |
| M17 | `navbar.component.html:41-46` | Link "Dashboard" sem `ariaCurrentWhenActive="page"`; consistente com os demais itens (padrão pré-existente). | Adicionar em todos os links numa tarefa separada |

---

## Conformidade por requisito

| Requisito | Situação |
| :-- | :-- |
| Relatório do dia no topo (previsão com barra faturado/a faturar/meta + selo, NF-e, pedidos em aberto com chips de etapa, ticket médio, clientes) | OK. Selo com texto + cor; marcador da meta; chips âmbar/slate; modal por etapa sem nomes. |
| Composição bruta → descontos → líquida → CMV → margem | OK, em cascata com setas; margem verde só quando ≥ média do mês, com texto "acima da média do mês". Spread omitido por decisão documentada. Ver I1 e I6. |
| Desconto por vendedor + limite de alerta | OK. Top 5 + "Ver todos", marcador do limite, `▲` + texto sr-only quando acima (não depende só de cor); cartões no mobile. Ver I6 (colunas). |
| Mapa igual ao anexo 1 | OK: mapa + lista, chips `Todas`/UF %, busca, linhas com posição/cidade/UF/R$/pedidos/barra, rodapé "N cidades em N UFs · maior praça". Mapa `aria-hidden`, controles do Leaflet com `tabindex=-1`, lista como alternativa, mapa oculto por padrão no compacto. Ver I6 (hint duplicado). |
| Curva ABC igual ao anexo 2 | OK no desktop: 2 cartões, busca, chips A/B/C com contagem (toggle), #, nome, valor, %, acumulado com mini-barra, selo; scroll interno com cabeçalho fixo e "Carregar mais". Falha no mobile (I3) e no nome acessível dos chips (I4). |
| 8 estados | default OK · hover OK (sombra + `translateY(-1px)`, tokens 140 ms) · focus-visible OK (regra global de `button/input` + anel no cartão via `:has`, `.col` do gráfico com anel próprio) · **active só como "selecionado" (M1)** · disabled OK · loading OK por bloco (I11) · error por bloco OK com código `DSH-00X`, "Tentar de novo" e "Exibindo dados de HH:MM" · success: toast/feedback de salvar meta tratado por fechamento + reload (sem selo explícito; aceitável). |
| Responsividade | **1280+ OK · 1024–1279 quebra (B1, I1) · 768–1023 OK (M16) · <768 com ressalvas (I2, I3, I8, M8)**. |
| WCAG AA | Contrastes dos tokens principais OK (texto verde/vermelho #185A2E/#8F1B1B sobre branco/creme, chips brancos sobre fundos escuros). Falhas pontuais: M3, M5. Foco preso, Esc e retorno de foco OK no `modal-shell`. Gráficos com `<title>`/`<desc>` OK (M4). Deltas com ícone + texto + cor OK. Pendências: I4, I5. |
| Anti-IA | Aprovado: sem roxo/gradiente de marca (a hachura `--pattern-to-invoice` é padrão de listras, aceito), sem glass/blur, sem emoji de magia, sem buzzword, sem 3 colunas com ícones, tipografia pareada, títulos romanos. Raio hierárquico (md/lg/xl). |
| Privacidade | Sem checkbox pré-marcado; limite de desconto em `localStorage` é preferência não sensível; ABC de clientes mostra pseudônimo (tooltip explica). OK. |
| Dashboard Designer | Blocos de gráfico: 2 gráficos + 1 mapa + 1 sparkline, dentro do limite de 6–8. Comparativos em todo KPI com ícone `▲▼▬`. Densidade total de cartões acima do ideal (I6). |

## Itens para o Desenvolvedor (ordem sugerida)
1. B1 + I1: mover o breakpoint do grid de 12→8 colunas para `1279.98px` e revalidar 1024, 1100, 1180 px.
2. I3 + I2: ABC e ops-grid no celular (320, 375, 414).
3. I4 + I5: nomes acessíveis (chips ABC, números principais).
4. I7 + I6: limpar microcopy (P-XXX) e remover ⓘ/numerais/hint redundantes.
5. I8, I10, I11 e menores M1–M5.

Reenviar ao `ux_reviewer` após B1 e I2–I5 com capturas em 1024, 1280, 768, 375 px.
