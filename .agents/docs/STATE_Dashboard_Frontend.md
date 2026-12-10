# STATE — Dashboard de Vendas · Frente Frontend (Tarefas 4, 5 e 6)

**Data:** 2026-12-10 · **Branch:** `feature/dashboard-vendas` (sem commit; o orquestrador commita) · **Regras:** `P-174..P-193`

## Entregue (frontend/src/app/features/dashboard/)
- `models/`, `services/` (api, visibilidade da aba, limite de desconto em localStorage), `store/` (`dashboard.store`, `goal-editor.store`), `utils/` (formatação pt-BR, deltas, datas, frase de comparação, geometria SVG, goal/forecast/kpi/ranking/mapa), `pipes/`, `styles/_dashboard-global.scss`, `testing/dashboard-fixtures.ts`.
- 24 componentes standalone/OnPush (header, forecast, ops-grid, composição, desconto por vendedor, period-filter sticky, revenue-goal, kpi-card, sparkline, gráficos mensal/evolução, kpi-detail-modal, goal-modal, ranking-card, city-map (Leaflet lazy), abc-table, modal-shell, delta, block-error, empty-state, skeleton, sections ③④⑤).
- Rota lazy `/dashboard`; `''` e `'**'` -> `dashboard`; navbar "Dashboard" como 1º item. Tokens §8 em `src/styles.scss` (`:root`). `angular.json`: `allowedCommonJsDependencies: ["leaflet"]`.

## Resultados
- Karma completo: 415 specs, 409 OK, 6 FALHAS PRÉ-EXISTENTES fora do dashboard (5 em `ChurnPageComponent`, 1 em `NewProductPageComponent`; arquivos analytics alterados por outras frentes). Specs do dashboard: 95/95 OK.
- `ng build`: bundle inicial 578,25 -> 587,45 kB raw (+9,2 kB; transfer 134,32 -> 137,34 kB) — dentro da meta de +15 kB. O acréscimo vem do runtime do Angular (defer/signal queries) agrupado em módulo já inicial; o código do dashboard não entra no inicial. Chunks: `dashboard-page-component` 98,45 kB, `sections-component` 46,8 kB (inclui o CSS do Leaflet), `leaflet-src` 149,5 kB (só baixa quando o mapa é criado).
- Verificação visual: `ng serve` + mock local + Chrome headless (desktop 1440 e 500 px) — layout dos 5 blocos conforme o plano; tiles CARTO não carregaram no sandbox (sem rede), bolhas/lista OK.

## Divergências e decisões
1. **Tema:** o app real usa "Papel & Tinta" (verde-erva #1D4528, Signika), não o teal do DESIGN_SYSTEM.md. Usei apenas tokens semânticos (`--color-primary` etc.); "teal" do plano = `--color-primary` do app. Tokens §8 mapeados: `--color-success-text`/`--color-danger-text` -> feedback dark (contraste AA), `--abc-a/b/c` -> primary/warning/neutral, `--pattern-to-invoice` é hachura em repeating-linear-gradient de listras duras (único "gradiente", como padrão).
2. **Sparklines:** só o card de Margem tem sparkline (margem % mensal vinda de `overview.monthly`); o `overview` não traz série para ticket/clientes/pedidos/mix. Componente aceita a série quando existir.
3. **Meta/modal:** `GET /goals` deve trazer `meta.version` (usado como `expectedVersion`); em 409 o modal rebusca `GET /goals` para mostrar o valor atual. "Dias úteis" do mês-alvo: usa `suggestions.workdays` se vier (extensão opcional pedida ao backend); senão estima só segunda-sexta (sem feriados) e sinaliza "estimativa".
4. **Série `overview.series`:** assumido por ponto (não acumulado) para `revenue`/`previous`; o front acumula; `goalCumulative` já vem acumulado.
5. `gráfico mensal` usa `role="group"` (barras são botões focáveis) em vez de `role="img"`; `<title>/<desc>` mantidos. Desconto por vendedor vira cartões no mobile; ABC mobile mantém tabela compacta (oculta coluna %).
6. Delta em p.p. da margem assume `grossMarginPct.previous/lastYear.deltaAbs` em fração (0.008 = 0,8 p.p.).
7. Delta de DIA com data comparada em fim de semana: neutro + "dia sem expediente" (só sábado/domingo; feriados dependem do backend).
8. Filtro persiste via `router.navigate` com push (botão voltar funciona).

## Pendências
- Backend: confirmar `meta.version` em `GET /goals`, `workdays` em suggestions, semântica de `series` e de `grossMarginPct.deltaAbs`.
- Lighthouse (T7.2) e revisões `ux_reviewer`/`reviewer` não executados por esta frente.
- Os 6 specs quebrados de Churn/NewProduct pertencem a outras frentes.

## Rodada de correções (2026-12-10 · pareceres UX, Reviewer e Privacidade)
Escopo: `frontend/src/app/features/dashboard/` + `navbar.component.scss` (I9). Sem commit. Meta do usuário: tela minimalista, simples e intuitiva, sem informação solta.

### O que mudou por achado
- **B1** · `styles/_dashboard-global.scss`: a grade de 8 colunas e o empilhamento passam a valer até 1279 px (antes só 1023). Cartões largos (previsão, ops, composição, desconto, faturamento) ocupam a linha inteira; pares 6+6 ficam lado a lado até 1024 px; KPIs 4+4 com o último ocupando a linha (`dsh-span-last`, também no celular; M8). Ops em 4×1 só entre 1024 e 1279 (2×2 no resto).
- **I1** · composição em 3+2 passos até 1279 px.
- **I2** · ops e KPIs: valor `1.25rem` no celular e 1 coluna abaixo de 400 px (sem quebra no meio de "R$ 1.455,96").
- **I3** · Curva ABC no celular: cada item vira 2 linhas (nº · nome · selo / valor · barra e % acumulado), sem rolagem horizontal; selo sempre visível. Em 1024–1279 o `%` individual sai e o nome encurta, sem rolagem interna.
- **I4** · chips A/B/C com texto sr-only ("Classe A: 211 itens"); selo da linha com "Classe" sr-only.
- **I5** · números principais (previsão, faturamento, KPIs): número `aria-hidden` + `dsh-sr-only` (nada de `aria-label` em `<p>`).
- **I6** · ⓘ removido de NF-e, ticket, clientes, venda bruta/líquida, rankings, faturamento mensal e dos KPIs ticket/clientes (ficam Previsão, Pedidos em aberto, Descontos, CMV, Margem, Promoção, ICMS-ST, Custo ICM, Desconto por vendedor, Faturamento, Margem/Pedidos por cliente/Mix, Evolução, Mapa, Curva ABC). Promoção · ICMS-ST · Custo ICM recolhidos em "Ver promoção e impostos" (`<details>`). Desconto por vendedor com 4 colunas: Vendedor · Receita · Desconto (R$ + barra com %) · Em promoção (%). Numerais ①–⑤ e o hint "N praças" removidos; chevron nos cartões clicáveis (Pedidos em aberto e 5 KPIs), mais forte no hover e no foco.
- **I7** · `dashboard-help-copy.ts`: sem "(P-XXX)", sem a frase da controladoria; entradas sem uso removidas (`pace`, `invoices`, `avgTicket`, `customersServed`, `grossSales`, `netSales`, `ticketKpi`, `customersKpi`, `monthlyChart`, `rankingSeller`, `rankingSupplier`).
- **I8** · filtro: no celular só o segmented é sticky (data e frase rolam); título "Período" virou `h2` sr-only (o filtro faz o papel de título).
- **I9** · navbar (`navbar.component.scss`): a navegação precisava de ~1290 px. Agora: ≤1439 px links com padding 12; ≤1279 px some a pílula "Catálogo Ativo"; ≤1149 px menu hambúrguer (antes 768). Medido: sem transbordo em 800, 900, 1100, 1149, 1150, 1200, 1279, 1280 e 1360 px.
- **I10** · sem faturado nem a faturar: "Ainda sem vendas hoje" (com "Atualizar agora") no lugar da cascata de zeros.
- **I11** · placeholders dos `@defer` com a geometria final (título + 2 colunas; mapa 2/3 + 1/3); skeleton com `role="status"` + texto sr-only; chips ABC mostram "—" enquanto carregam.
- **M1** `:active` em botão, chip, cartão clicável e input · **M2** estado de erro do input (`aria-invalid`, borda, ícone e mensagem) no modal de meta e no limite de desconto (valida 0–100 e não grava o inválido) · **M3** linha "período anterior" com `--text-muted` · **M4** `<desc>` do gráfico de evolução com total, meta acumulada e período anterior · **M5** `minis__message` com `--text-secondary` e demais contrastes < 4,5:1 (hover da lista do mapa, `dsh-stale` no alerta) · **M6** `role="region"` e cabeçalho "Classe" · **M7** "Limpar filtros" nos vazios da ABC e da lista de cidades · **M8** último KPI em linha inteira · **M9** hex do mapa removido (`currentColor` como fallback do token) · **M10** parcial: `gap`/`margin`/alturas de barra via `--dsh-space-xs`, `--dsh-bar-*` · **M11** foco inicial do modal de meta no campo de valor · **M12** Esc fecha só o popover ⓘ quando há um aberto dentro do modal · **M13** `aria-busy` no refresh · **M16** coluna da barra de desconto com `min-width` 160.
- **R-3** · `GoalEditorStore.reset()` limpa `version` e `currentValue`. Acoplamento: criados `utils/pt-br-number.ts` e `services/viewport.service.ts` dentro do dashboard; nada mais importa de `features/sales-trend`.
- **CD-1 (contrato v1.2.0)** · `DashboardApiService.getAbc`: clientes com `q` vão por `POST /abc/customers/search` com corpo `{period, date, q, cls?, limit, offset}`; clientes sem `q` usam `GET /abc/customers` sem `q`; produtos seguem com `GET ?q=`.
- **OBS-1/OBS-2** · fixtures com `VENDEDOR 1..3` e valores redondos; `RankingItem.key` documentado como pseudônimo opaco usado só em `track`.
- **Bug achado no caminho** · `.dsh-sr-only` (absoluto) dentro das tabelas com rolagem inflava a altura do documento (~2.500 px em branco); `.dsh-table-wrap` ficou `position: relative`.

### Resultados
- Karma completo: 438 specs, 432 OK, 6 falhas pré-existentes (5 `ChurnPageComponent`, 1 `NewProductPageComponent`, não são do dashboard). Specs do dashboard: 118 (eram 95), todas OK; novo `components/review-fixes.spec.ts`.
- `ng build`: bundle inicial 587,57 kB raw (137,47 kB transferidos), ≤ 593 kB; permanece o aviso de orçamento de 512 kB do `angular.json` (já existia).
- Capturas (Chrome headless + mock local): `C:/Users/danie/AppData/Local/Temp/claude/s/255950436503/scratchpad/shots/dashboard-{375,768,1024,1280}.png`.

### Não corrigido
- **M14** (fundo do sticky só até 1440 px): cosmético, só em tela > 1440 px.
- **M15** (títulos de gráfico como insight): o plano aprovado manda rótulos; fica para outra iteração.
- **M17** (`ariaCurrentWhenActive` na navbar): padrão pré-existente em todos os links; tarefa separada.
- **R-1** (`pacePerHour` 0 vs `null`): decisão do arquiteto/contrato; os estados `NOT_STARTED`/`NO_WORKDAY` seguem inalcançáveis até lá.
- **Tiles do mapa**: o CARTO (`basemaps.cartocdn.com`) devolve a marca "API KEY REQUIRED" nos tiles. Trocar de provedor ou adotar chave é decisão de produto/devops; o mapa funciona (bolhas e lista), mas o fundo está inutilizado.
- Orçamento de bundle (512 kB) do `angular.json` estourado por outras frentes.
