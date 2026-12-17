# Design Plan — Dashboard de Vendas (tela inicial)

> **Localização:** `.agents/docs/design/plans/dashboard-vendas.md` · **Base:** `DESIGN_SYSTEM.md` (Soft SaaS Premium, Teal 600) · **Regras:** `P-174..P-193` · **Contrato:** `api_contracts/dashboard-vendas.md`
> **Referências visuais do usuário:** anexo 1 (mapa + ranking de cidades), anexo 2 (Curva ABC), anexos 3–5 (relatório do dia). O dashboard segue o mesmo vocabulário visual (cards brancos, raio 12, ícone em quadrado tonal 28 px, números grandes em Plus Jakarta 800, legenda cinza 12 px, ícone ⓘ com tooltip).

---

## 1. Princípios desta tela
1. **Uma pergunta por bloco.** De cima para baixo: *Como está hoje?* → *Como está o período?* → *Quem vende?* → *Onde vende?* → *O que e para quem vende (ABC)?*
2. **Número primeiro, detalhe sob demanda.** Cada card mostra 1 número, no máximo 2 comparativos e 1 linha de contexto. Tudo o mais vai para o modal (clique no card).
3. **Um único filtro global** (Dia · Semana · Mês · Ano) que vale para tudo abaixo do Relatório do Dia. O Relatório do Dia é sempre "hoje".
4. **Cor só com significado:** verde = acima, vermelho = abaixo, âmbar = atenção, teal = marca/ação. Nada de cor decorativa.
5. **Comparativos sempre no mesmo formato:** `▲ 12,3% vs mês ant.` / `▼ 4,1% vs 2025` — rótulo curto, ícone + cor + texto (não depende só da cor).

---

## 2. Estrutura da página (desktop ≥ 1280 px, grid de 12 colunas, gap 24)

> Valores nos wireframes são ilustrativos (alguns copiados dos anexos), não dados reais.

```
┌───────────────────────────────────────────────────────────────────────────────────────┐
│ NAVBAR:  [Dashboard] Precificação  Estoque  Analytics  Tendência  Financeiro           │
├───────────────────────────────────────────────────────────────────────────────────────┤
│ Hoje · terça, 9 de dezembro                       atualizado às 15:42  [↻ Atualizar]   │  ← cabeçalho
├───────────────────────────────────────────────────────────────────────────────────────┤
│ ① RELATÓRIO DO DIA                                                                     │
│ ┌──────────── Previsão do dia (col 1–7) ─────────────┐ ┌─ NF-e emitidas ┐┌ Ped. aberto ┐│
│ │ R$ 295.027,80   [No caminho da meta]               │ │ 129            ││ 53          ││
│ │ Meta do dia R$ 145.919,93 · faturado = 128,7%      │ │ Faturado R$…   ││ R$… a fat.  ││
│ │ ████████████████|▒▒▒▒▒▒▒▒▒▒░░░░░░░                 │ ├─ Ticket médio ─┤├ Clientes ───┤│
│ │ ■ Faturado R$187k   ▒ A faturar R$107k             │ │ R$ 1.455,96    ││ 115         ││
│ │ [Ritmo R$32,8k/h] [Proj. 18h R$360k 247%] [2h rest]│ │ por NF-e       ││ atendidos   ││
│ └────────────────────────────────────────────────────┘ └────────────────┘└─────────────┘│
│ ┌──────────── Composição da venda de hoje (col 1–12, 1 card) ─────────────────────────┐ │
│ │ Venda bruta  →  Descontos  →  Venda líquida  →  CMV        →  Margem bruta          │ │
│ │ R$ 308.893     −R$ 14.392     R$ 294.501        R$ 182.973     R$ 111.527            │ │
│ │ preço tabela   4,66%          após descontos    62,1%          37,87%                │ │
│ │ ───────────────────────────────────────────────────────────────────────────────────  │ │
│ │ Promoção R$ 142.754 (48,5%) · ICMS-ST R$ 58,50 · Custo ICM R$ 0,00 · Spread R$ 0,00  │ │
│ └─────────────────────────────────────────────────────────────────────────────────────┘ │
│ ┌──────────── Desconto por vendedor ─────────────────── Limite de alerta [30 %] ──────┐ │
│ │ top 5 linhas (vendedor · receita · desconto · barra % s/ tabela · em promoção)      │ │
│ │                                           [Ver todos os 14 vendedores ▾]            │ │
│ └─────────────────────────────────────────────────────────────────────────────────────┘ │
├───────────────────────────────────────────────────────────────────────────────────────┤
│ ② PERÍODO  (barra sticky ao rolar)                                                     │
│ [ Dia | Semana | Mês● | Ano ]   01–09 dez 2026  📅      comparando com 01–09 nov · 01–09 dez 2025 │
│ ┌──── Faturamento + Meta (col 1–8) ───────────────────┐ ┌── Margem bruta (col 9–12) ──┐│
│ │ R$ 1.234.567,89                     [✎ Meta]        │ │ R$ 456.789  · 37,0%          ││
│ │ ▲ 12,2% vs nov (R$ +134k)  ▲ 26,0% vs 2025 (+254k) │ │ ▲ 0,8 p.p. vs nov            ││
│ │ Meta dez R$ 4,8 mi ███████░░░░░░░░|  25,7%          │ │ ▼ 1,2 p.p. vs 2025           ││
│ │ esperado hoje 33,3% · faltam R$ 3,57 mi em 15 d.ú.  │ │ ~~~sparkline margem %~~~     ││
│ │ → meta diária R$ 237 mil                            │ │                              ││
│ └─────────────────────────────────────────────────────┘ └──────────────────────────────┘│
│ ┌ Ticket médio ┐ ┌ Clientes ────┐ ┌ Pedidos/cliente ┐ ┌ Mix por pedido ┐  (col 3 cada) │
│ │ R$ 1.402     │ │ 465          │ │ 1,9             │ │ 8,4 SKUs       │               │
│ │ ▲3% ▼1%      │ │ ▲5% ▲9%      │ │ ▬0% ▲2%         │ │ ▲4% ▲6%        │               │
│ └──────────────┘ └──────────────┘ └─────────────────┘ └────────────────┘               │
│ ┌──── Faturamento mensal 2026 (col 1–6) ──┐ ┌──── Evolução no período (col 7–12) ──────┐ │
│ │ barras jan..dez; barra fantasma 2025;   │ │ linha acumulada do período × meta        │ │
│ │ traço da meta; mês atual destacado      │ │ (tracejada) × período anterior (cinza)   │ │
│ └─────────────────────────────────────────┘ └──────────────────────────────────────────┘ │
├───────────────────────────────────────────────────────────────────────────────────────┤
│ ③ QUEM VENDE                                                                           │
│ ┌──── Ranking de vendedores (col 1–6) ────┐ ┌──── Ranking de fornecedores (col 7–12) ──┐ │
│ │ # Nome ───barra─── R$  share  ▲YoY      │ │ # Fornecedor ─barra─ R$  share  ▲YoY     │ │
│ │ top 10 · [Ver todos]                    │ │ top 10 · [Ver todos]                     │ │
│ └─────────────────────────────────────────┘ └──────────────────────────────────────────┘ │
├───────────────────────────────────────────────────────────────────────────────────────┤
│ ④ ONDE VENDE — Distribuição geográfica           183 praças com venda no período       │
│ ┌──── Mapa (col 1–8, h 440) ──────────────────┐ ┌── [Todas][BA 94%][SE 6%] ───────────┐ │
│ │ bolhas teal proporcionais (√faturamento)    │ │ 🔍 Buscar cidade…                    │ │
│ │ clique na bolha = destaca na lista          │ │ 1 SALVADOR BA  R$125,7 mil 104 ped.  │ │
│ │                                             │ │ ▬▬▬▬▬▬▬▬▬▬▬▬▬                        │ │
│ └─────────────────────────────────────────────┘ │ 168 cidades em 3 UFs · maior: SALVADOR│ │
│                                                  └──────────────────────────────────────┘ │
├───────────────────────────────────────────────────────────────────────────────────────┤
│ ⑤ CURVA ABC                                  A até 80% · B até 95% · C restante         │
│ ┌──── Produtos (col 1–6) ─────────────────┐ ┌──── Clientes (col 7–12) ─────────────────┐ │
│ │ 🔍 Buscar  [A 211][B 341][C 464]        │ │ 🔍 Buscar  [A 225][B 148][C 92]           │ │
│ │ # Produto  Valor  %  Acum.▬  [A]        │ │ # Cliente  Valor  %  Acum.▬  [A]          │ │
│ │ (scroll interno, h 420, carregar mais)  │ │                                           │ │
│ └─────────────────────────────────────────┘ └──────────────────────────────────────────┘ │
└───────────────────────────────────────────────────────────────────────────────────────┘
```

**Por que esta ordem:** o anexo 3 (previsão) é o que o gestor olha a cada hora → topo. Os anexos 4 e 5 repetem "Venda bruta"; foram **fundidos em um único card em cascata** (bruta → descontos → líquida → CMV → margem), com impostos/promoção numa linha secundária — mesma informação, metade dos cards. O desconto por vendedor fica logo abaixo, mostrando só 5 linhas para não empurrar o resto da página.

---

## 3. Componentes e comportamento

### 3.1 Cabeçalho e filtro global
- Cabeçalho: saudação + data por extenso, "atualizado às HH:MM" (cinza), botão `Atualizar` (outline). Auto-refresh 5 min (P-192) pausado com aba oculta.
- **Segmented control** `Dia | Semana | Mês | Ano` (padrão **Mês**) + chip de data (abre date picker; padrão hoje). Ao lado, em cinza 12 px, a frase de comparação gerada (ex.: "comparando com 01–09 nov e 01–09 dez 2025") — deixa explícita a regra "mesmo dia" (P-175/P-176).
- Estado do filtro refletido na URL (`/dashboard?p=MES&d=2026-12-09`) para compartilhar/voltar.
- Barra fica **sticky** (top 0, fundo `--color-neutral-50` com blur) ao rolar além do Relatório do Dia.

### 3.2 Card "Previsão do dia" (anexo 3, fiel)
- Barra empilhada: faturado (teal sólido) + a faturar (teal hachurado 45°) sobre trilho cinza; marcador vertical preto "Meta R$ 145,9 mil". Se ultrapassa a meta, a barra escala até 100% e o marcador se desloca proporcionalmente.
- Selo (`P-187`): `No caminho da meta` (verde) / `Atenção` (âmbar) / `Abaixo da meta` (vermelho) / `Sem meta` (cinza + link "Definir meta").
- 3 mini-cards: Ritmo atual (R$/h), Projeção às 18h (+ % da meta em verde/vermelho), Horas restantes. Antes das 08:00 e em fim de semana: "Expediente não iniciado"/"Sem expediente".

### 3.3 Cards operacionais 2×2 (NF-e, Pedidos em aberto, Ticket médio, Clientes atendidos)
- Ícone em quadrado tonal (teal, âmbar, azul-slate, verde) — **sem roxo** (filtro Anti-IA: o roxo do anexo vira `--color-neutral-700` tonal).
- Pedidos em aberto: chips por etapa (`4 aguard. análise` âmbar, `10 aguard. separação` slate). Clique → modal com a lista de etapas e valores (sem nomes de clientes).

### 3.4 Composição da venda de hoje (anexos 4 + 5 fundidos)
- 5 colunas separadas por seta fina (`→` em `--color-neutral-300`); cada coluna = rótulo 12 px + valor 24 px + contexto 12 px. Descontos em vermelho, margem em verde quando ≥ margem média do mês (senão neutra).
- Linha secundária (14 px, cinza): Promoção, ICMS-ST, Custo ICM, Spread — cada um com ⓘ explicando a fórmula (texto da regra P-190).

### 3.5 Desconto por vendedor (anexo 5, tabela)
- Colunas: `#`, Vendedor, Receita, Desconto (vermelho), barra "% sobre preço de tabela" com marcador do limite, % , Em promoção (R$ + % pequeno).
- Mostra 5 linhas; `Ver todos os N vendedores` expande inline (animação de altura 200 ms). Limite de alerta: input numérico 0–100 com sufixo `%` (persistido em `localStorage`, chave `fitoherb_dashboard_discount_limit_v1`).

### 3.6 Faturamento + Meta (card principal do período)
- Valor do período (40 px). Duas linhas de comparativo (MoM e YoY) com valor absoluto entre parênteses — exatamente o pedido "em % e número de faturamento".
- Barra de meta com marcador "esperado até hoje" (dias úteis decorridos / dias úteis do mês). Texto: "faltam R$ X em N dias úteis → meta diária R$ Y".
- Em `SEMANA`/`DIA` a meta mostrada é a meta da semana/dia derivada (P-185); em `ANO`, soma das metas mensais com aviso "3 meses sem meta" quando aplicável.
- Botão `✎ Meta` abre o **Modal de Meta** (3.10).

### 3.7 KPIs secundários (Margem, Ticket, Clientes, Pedidos/cliente, Mix)
- Card: título + ⓘ, valor, dois deltas (`vs mês ant.` / `vs 2025`) em uma linha, sparkline 32 px do período. Margem mostra R$ e % lado a lado e os deltas em **p.p.**.
- Hover: sombra nível 2 + cursor pointer; clique/Enter abre **Modal de Detalhe** (3.9).

### 3.8 Gráficos do período
- **Faturamento mensal (ano de referência):** 12 barras; barra fantasma do ano anterior atrás (neutral-200); traço horizontal curto = meta do mês; mês corrente em teal sólido, demais teal 60%. Tooltip: faturamento, ano anterior, meta, margem %. Clique numa barra → muda o filtro para `Mês` daquele mês.
- **Evolução no período:** linha acumulada (teal) × meta acumulada (tracejada âmbar) × período anterior (cinza) — no mesmo eixo de dias; em `DIA` vira barras por hora; em `ANO`, por mês.

### 3.9 Modal de Detalhe (P-193)
- Título "Faturamento · Semana 08–09/12" etc. Topo: valor + comparativos. Corpo: gráfico da série (barras por dia/hora/mês) com período anterior sobreposto + tabela compacta (Rótulo · Valor · Anterior · Δ%). Ex.: Faturamento da semana → cada dia seg→hoje; Margem do mês → margem % e R$ por dia; Margem do ano → por mês.
- `Esc` fecha, foco preso no modal, retorno do foco ao card de origem.

### 3.10 Modal de Meta (P-185, P-188) — simples
```
┌──── Meta de faturamento ───────────────── [◀ Dez 2026 ▶] ┐
│ Referências                                              │
│  Dez/2025 ............ R$ 3,71 mi  (meta R$ 3,33 mi · 111%)│
│  Nov/2026 ............ R$ 4,52 mi                        │
│  Out/2026 ............ R$ 4,90 mi                        │
│  Set/2026 ............ R$ 4,61 mi                        │
│  Meta dos vendedores (ERP) ... R$ 3,36 mi                │
│                                                          │
│ Sugestões (clique para usar)                             │
│  [Dez/25 + 10 % ±]  R$ 4,08 mi                           │
│  [Média 3 meses + 5 % ±]  R$ 4,96 mi                     │
│  [Meta ERP]  R$ 3,36 mi                                  │
│                                                          │
│ Meta de Dez/2026   R$ [ 4.080.000,00 ]                   │
│ = R$ 194 mil por dia útil (21 dias úteis)                │
│                               [Cancelar] [Salvar meta]   │
└──────────────────────────────────────────────────────────┘
```
- Só 5 linhas de referência e 3 sugestões. O chip `±` ajusta o percentual em 1 p.p. por clique (sem campo extra).
- Abaixo do input, feedback imediato: meta por dia útil e variação vs mesmo mês do ano anterior.
- Conflito `409 DSH-003`: banner âmbar "A meta foi alterada por outra pessoa (R$ X). Usar a nova ou sobrescrever?".

### 3.11 Rankings (vendedor, fornecedor)
- Linha: posição, nome, barra horizontal proporcional ao líder (teal), R$ compacto ("R$ 125,7 mil"), share %, delta YoY (▲/▼). Top 10; `Ver todos` abre modal com a lista completa e busca.

### 3.12 Distribuição geográfica (anexo 1, fiel; mapa Leaflet)
- Mapa com tiles claros (CARTO Positron) — combina com a paleta; bolhas teal 60% opacidade, raio ∝ √faturamento, borda teal 700. Sem controle "Satélite"/Street View (ruído). Controles: zoom +/−, tela cheia, "centralizar".
- Lista à direita: chips de UF com share (`Todas`, `BA 94%`…), busca, linhas com posição, cidade + UF (cinza), R$ e nº de pedidos, barra de share. Hover na linha ↔ destaca bolha (e vice-versa). Rodapé: "168 cidades em 3 UFs · maior praça: SALVADOR (16%)" + "N sem localização" se houver.

### 3.13 Curva ABC (anexo 2, fiel)
- Dois cards lado a lado (Produtos | Clientes). Busca + chips de classe com contagem (filtro toggle). Tabela: `#`, nome, valor, %, acumulado (mini-barra + %), selo A (teal) / B (âmbar) / C (slate). Scroll interno com cabeçalho fixo; "carregar mais" ao fim (paginação servidor).

---

## 4. Os 8 estados interativos
| Estado | Tratamento |
| :--- | :--- |
| Default | conforme seções acima |
| Hover | cards clicáveis: sombra nível 2 + `translateY(-1px)`; linhas de tabela: `--color-neutral-50` |
| Focus | anel `2px var(--color-primary)` offset 2; navegação por Tab em cards, chips, linhas e bolhas (lista) |
| Active | segmented control e chips com fundo `--color-primary-subtle` e borda teal |
| Disabled | "Salvar meta" desabilitado até valor válido; período `Dia` desabilita comparativo MoM do gráfico mensal |
| Loading | **skeleton** por bloco com a geometria final (nada de spinner isolado); topo e período carregam primeiro; ③④⑤ com `@defer (on viewport)` e skeleton próprio |
| Empty | Sem venda no período: ícone em caixa neutral-100, "Nenhuma venda entre 06 e 07/12", CTA "Ver semana anterior". Sem meta: CTA "Definir meta de dezembro" |
| Error | por bloco (um bloco com erro não derruba a página): banner vermelho suave dentro do card com `DSH-00X` e botão "Tentar de novo"; dados anteriores mantidos com aviso "dados de HH:MM" |

## 5. Responsividade
- **1024–1279:** grid 8 colunas; Previsão do dia ocupa linha inteira, cards operacionais 4×1; rankings e ABC empilhados.
- **768–1023:** composição em 2 linhas (3+2); mapa 100% largura com lista abaixo (altura 320).
- **< 768 (celular):** filtro vira segmented de largura total sticky; KPIs 2 por linha; composição vira lista vertical; desconto por vendedor e ABC viram cartões; mapa oculto por padrão com toggle "Ver mapa" (lista primeiro).

## 6. Acessibilidade (WCAG AA)
- Números com `aria-label` por extenso ("Faturamento: um milhão…, alta de 12,2% em relação a novembro"). Deltas com ícone + texto + cor.
- Gráficos SVG com `role="img"` + `<title>`/`<desc>` e tabela equivalente acessível no modal de detalhe.
- Mapa: a lista é a alternativa acessível (o mapa é `aria-hidden` para leitores de tela).
- Contraste: verde de texto `#047857` e vermelho `#B91C1C` sobre branco (os tokens 500 só para ícones/barras).

## 7. Microcopy (padrões)
- Moeda compacta em rankings/mapa ("R$ 125,7 mil", "R$ 4,08 mi"); valor cheio nos cards do dia (como no anexo).
- Rótulos de comparação: "vs mês ant." / "vs 2025" / "vs sem. ant.".
- Tooltips ⓘ escritos a partir das regras P-XXX (fórmula em uma frase).

## 8. Tokens novos (adicionar ao DESIGN_SYSTEM.md na implementação)
- `--color-success-text: #047857`, `--color-danger-text: #B91C1C`, `--abc-a: var(--color-primary)`, `--abc-b: #D97706`, `--abc-c: var(--color-neutral-500)`, padrão de hachura `--pattern-to-invoice`.


---

## 9. Responsividade Mobile-First (Auditoria e Especificação Vertical)

> `/* Hallmark · pre-emit critique: P5 H5 E5 S5 R5 V4 */`
> **Escopo:** Correção integral da experiência em celular vertical (`360px`, `375px`, `390px`, `414px`, `430px`) e tablet (`641px–1023px`), preservando intacto o layout desktop (`>= 1024px`). Todos os estilos consomem exclusivamente tokens de `frontend/src/styles.scss`.

### 9.1 Diagnóstico de Quebras Auditadas
1. **KPIs espremidos em 5 colunas no mobile:** Em `dashboard-page.component.scss`, `.dsh-grid > .dsh-kpi-row` (`0,2,0`) sobrescrevia as media queries `.dsh-kpi-row` (`0,1,0`), travando 5 cards lado a lado até em `360px`.
2. **Cards pequenos na mesma linha e espaço vazio:** Em `_dashboard-global.scss`, `.dsh-span-4` (Margem Bruta) ficava `span 1` em grid de 2 colunas entre `400px` e `767px` (metade da tela vazia à direita). Em `today-ops-grid.component.scss`, `.ops` mantinha 2 colunas até `400px`, espremendo valores monetários e chips em telas de `412–430px`.
3. **Overflow severo no Ranking:** `ranking-card.component.scss` não possuía nenhuma media query; colunas fixas + gaps somavam `428px` antes do nome, causando vazamento para fora do card em qualquer celular vertical.
4. **Vazamento de palavras e títulos:** Ausência de `min-width: 0` em `.platform-main` e `.dsh-grid > [class*='dsh-span-']`; ausência de `flex-wrap: wrap` em `.dsh-card__head`, `.dsh-card__title`, `.dsh-alert`, `.to-invoice`, `.goal__head`, `.legend` (mensal) e `.tools__chips`; `.dsh-value--xl` fixo em `2.5rem` (40px) quebrando números no meio.
5. **Tabelas ilegíveis ou truncadas:** Curva ABC escondia `.c-share` no mobile e truncava nomes em 1 linha (`nowrap`); modais de Pedidos em Aberto (`.orders-table`, 5 colunas `nowrap`), Todas as Cidades (`.all-table`, 6 colunas) e Detalhe de KPI (4 colunas) mantinham tabelas rígidas cortadas horizontalmente.
6. **Gráficos e controles de toque:** SVGs `600×240` sem scroll horizontal mínimo reduziam labels para ~`5.5px`; legenda do mapa (`.heat-legend`) sobrepunha controles Leaflet; botões do segmented control, hambúrguer e fechar modal ficavam abaixo de `44px`.

### 9.2 Matriz de Breakpoints e Estrutura de Grid

| Viewport | Faixa | `.dsh-grid` | `.dsh-kpi-row` | `.ops` (Relatório do dia) | Tabelas / Rankings | Padding página / card |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Celular vertical** | `<= 639.98px` | **1 coluna** (`minmax(0, 1fr)`) | **1 coluna** (`minmax(0, 1fr)`) | **1 coluna** (`minmax(0, 1fr)`) | **Card-list vertical empilhada** (com `data-label`) | Página `12px` · Card `12px–16px` |
| **Celular horizontal / Phablet** | `640px – 767.98px` | **1 coluna** (`minmax(0, 1fr)`) | **2 colunas** (`repeat(2, minmax(0, 1fr))`) | **2 colunas** (`repeat(2, minmax(0, 1fr))`) | **Card-list vertical empilhada** | Página `12px` · Card `16px` |
| **Tablet** | `768px – 1023.98px` | **8 colunas** (blocos 6+6 empilhados) | **2 colunas** | **2 colunas** | Tabela normal responsiva | Página `24px` · Card `20px` |
| **Desktop compacto** | `1024px – 1279.98px` | **8 colunas** | **3 colunas** | **4 colunas** | Tabela normal | Página `24px` · Card `20px` |
| **Desktop padrão** | `>= 1280px` | **12 colunas** | **5 colunas** | **2×2** (ao lado da Previsão) | Tabela normal | Página `24px` · Card `20px` |

### 9.3 Regras Estruturais Mobile-First
- **Zero Overflow Horizontal:** `html, body { overflow-x: clip; }`; `min-width: 0` obrigatório em `.platform-shell`, `.platform-main`, `.dsh-grid > [class*='dsh-span-']`, `.dsh-card`, `.dsh-card__head` e `.dsh-card__title`.
- **Tipografia Fluida:** `.dsh-value--xl` com `clamp(1.625rem, 4.5vw, 2.5rem)`; `.dsh-value--lg` em mobile com `clamp(1.25rem, 5vw, 1.5rem)`; `.split__value` em mobile com `clamp(1.375rem, 6.5vw, 1.75rem)` e `white-space: normal`.
- **Tabelas como Card-List Vertical (`<= 767.98px`):**
  - **Rankings:** cabeçalho de ordenação vira barra de chips tocáveis (`flex-wrap: wrap`, `min-height: 36px`); cada item exibe `#pos + Nome completo` + `Faturamento` no topo, barra 100% abaixo e linha de rodapé com metadados, `% da meta` (com prefixo `Meta:`) e delta YoY.
  - **Curva ABC:** nomes e fornecedores sem truncamento em 1 linha (`white-space: normal; overflow-wrap: break-word;`); participação `%` (`.c-share`) **sempre visível**; cada item vira card com rótulos `Valor`, `Participação` e `Acumulado` (barra + `%`).
  - **Modais (Pedidos em Aberto, Todas as Cidades, Detalhe KPI):** `thead` oculto visualmente (`sr-only`), cada `tr` vira card empilhado com `data-label` exibido via `::before`, eliminando scroll horizontal forçado.
- **Gráficos SVG e Mapa:** wrapper `.chart-scroll` (`overflow-x: auto; -webkit-overflow-scrolling: touch;`) com `min-width: 460px` no SVG e `.axis { font-size: 12.5px; }` em `<= 639.98px`. No mapa, `.heat-legend` passa a `position: static` abaixo do mapa em `<= 767.98px`.
- **Controles e Modais (Toque >= 44px):** `.mobile-menu-toggle`, `.segmented__item`, `.date__input`, `.modal__close` e botões primários com `min-height: 44px` no mobile; modais como bottom-sheet (`max-height: 92dvh`, suporte a `env(safe-area-inset-bottom)`).
