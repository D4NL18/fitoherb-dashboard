# Design Plan — Analytics Comercial · F1 Detecção de Sazonalidade por Produto (v2)

<!-- Hallmark · pre-emit critique: P5 H5 E5 S5 R5 V5 · macrostructure: workbench de produto comparativo + ficha editorial de investigação sob demanda -->

| Campo | Valor |
| :--- | :--- |
| **Feature** | US-F1 (v2) — Detecção de Sazonalidade por Produto, Comparação Empresa/Multi-Ano e Investigação por IA Sob Demanda (`/analytics/sazonalidade`) |
| **Regras** | `.agents/docs/business_rules/analytics-sazonalidade.md` (P-106 a P-117 e Evolução v2: P-166 a P-173; `SEA-001` a `SEA-005`) |
| **Contrato** | `.agents/docs/api_contracts/analytics-sazonalidade.md` (2.0.0) |
| **Design System** | Padrão Editorial Utilitário **Papel & Tinta** (`frontend/src/styles.scss` e `frontend/src/app/features/analytics/styles/_analytics-ui.scss`) |
| **Autor / Etapa** | Designer (`uiux-expert`) — Etapa 2 (v2) · 2026-12-08 |

---

## 1. Objetivos de UX (v2)
1. **Zero Flicker e Zero Layout Shift (`P-173`):** Eliminar completamente o travamento e piscamento no hover da *"Curva de Sazonalidade Mensal"*.
2. **Sazonalidade Relativa e Comparativa (`P-166`–`P-169`):** Permitir alternar entre *Relativo à Empresa* (padrão) e *Produto vs Empresa*, exibir faixa de benchmark (percentil no catálogo, correlação com a empresa, pares de referência) e ciclos dinâmicos para todos os anos disponíveis.
3. **Investigação por IA Sob Demanda (`P-170`–`P-172`):** Botão manual *"Investigar motivos com IA"* em estética Papel & Tinta (zero roxo neon, zero sparkles), expandindo uma ficha técnica editorial com Perfil do Produto, Leitura Sazonal, Fatores Explicativos (`Clima`, `Eventos`, `Política & Economia`, `Mercado`), Recomendações, Fontes e Aviso Metodológico.

---

## 2. Checklist Anti-IA (Filtro Anti-Slop)
- [x] **Sem "AI Purple" / Sem Gradientes / Zero Sparkles:** Estética sólida Papel & Tinta (`--brand-primary` `#1D4528`, `--bg-canvas`, `--bg-surface`, `--bg-subtle`); ícone SVG técnico minimalista (lupa/ficha).
- [x] **Tipografia Editorial:** `Signika` (títulos romanos), `Source Sans 3` (corpo), `Overpass Mono` com `tabular-nums` (índices, percentis, anos).
- [x] **Zero Spinners Solitários:** Skeleton Shimmer sólido (`pulseSolid`) reproduzindo a geometria real da ficha de IA e do gráfico.
- [x] **Tokens Bloqueados e WCAG AA:** 100% tokens de `styles.scss` e `_analytics-ui.scss`, `:focus-visible` nítido e alvos táteis `>= 40px`.

---

## 3. Especificação do Fix Anti-Flicker / Zero CLS (`P-173`)
1. **`.bars-row`:** `grid-template-columns: repeat(12, minmax(0, 1fr))`, **`gap: 0`** (elimina zonas mortas entre colunas), `contain: layout style`, e **`(mouseleave)="onBarHover(null)"` exclusivamente no container `.bars-row`** (removido dos botões individuais `.chart-bar-btn`).
2. **Internos decorativos:** `.bar-value-label`, `.bar-fill` e `.bar-fill-company` recebem **`pointer-events: none`**.
3. **`.month-inspector`:** `min-height: 11.5rem` (desktop), `14rem` (tablet), `16.5rem` (mobile) com `contain: layout style` e `.inspector-header` com `min-height: 2.25rem`, eliminando 100% do salto vertical ao alternar entre placeholder e mês inspecionado.
4. **Copy de elegibilidade (`P-107`):** Corrigir referências legadas de *"12 meses"* / *"6 meses"* para *"18 meses"* e *"50%"*.

---

## 4. Componentes Novos na Tela (v2)
1. **Faixa de Benchmark (`.benchmark-strip`):** Entre `.metrics-grid` e `.chart-card`, em 3 colunas no desktop (`1.3fr 1fr 1fr`):
   - *Percentil no catálogo elegível* (`P84` + barra sólida `--brand-primary`).
   - *Correlação com a empresa* (`r` + badge sólido `.tag-info` *"Acompanha a empresa"* | `.tag-neutral` *"Mista"* | `.tag-positive` *"Comportamento próprio"*).
   - *Grupo de comparação* (`Categoria`, `Fornecedor` ou `Base geral da empresa` + contagem de SKUs).
2. **Alternador Segmentado no Gráfico (`.chart-mode-toggle`):** `Relativo à Empresa` (padrão) | `Produto vs Empresa` (par de barras lado a lado: produto à esquerda + empresa em `--feedback-info-bg` `#1B4B7A` à direita).
3. **Inspetor Multi-Ano Dinâmico (`.inspector-metrics` + `.inspector-years-strip`):** 5 métricas fixas (Relativo, Bruto Produto, Empresa, Volume, Faturamento) + chips dinâmicos para todos os anos em `razoesPorAno`.
4. **Ficha de Investigação por IA Sob Demanda (`.ai-investigation-section`):**
   - **Default (Fechado):** Barra convite `.ai-invite-bar` com botão sólido `--brand-primary` *"Investigar motivos com IA"*. Zero chamada automática.
   - **Loading:** Skeleton Shimmer editorial (`pulseSolid`) espelhando Perfil + Leitura + Grid 2x2 de fatores + Recomendações.
   - **Sucesso:** Moldura com `border-top: 3px solid var(--brand-primary)`, cabeçalho com selo *"Análise em cache"* (quando `cached=true`) e botão *"Atualizar análise"* (cooldown 60s), Perfil do Produto, Leitura Sazonal, Grid 2 colunas de Fatores com tags sólidas (`.tag-info` Clima, `.tag-warning` Eventos, `.tag-neutral` Política & Economia, `.tag-positive` Mercado), Recomendações Práticas, Fontes clicáveis e Aviso Metodológico.
   - **Empty (sem fatores fortes):** Caixa calma com borda tracejada explicando ausência de driver externo predominante.
   - **Error (`SEA-004` / `SEA-005`):** Isolado dentro de `.ai-investigation-section` sem afetar KPIs ou gráfico, com botão *"Tentar novamente"*.
