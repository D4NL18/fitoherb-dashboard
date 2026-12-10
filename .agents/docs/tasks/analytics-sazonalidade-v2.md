# Entidade / Feature: Analytics Comercial — F1 Sazonalidade v2 (Relativa à Empresa, Estabilidade UI e Investigação por IA)

| Campo | Valor |
| :--- | :--- |
| **Feature** | Evolução F1 — Sazonalidade Relativa, Fix UI Gráfico e IA Sob Demanda |
| **Regras de Negócio** | `.agents/docs/business_rules/analytics-sazonalidade.md` (`P-166` a `P-173`, estendendo `P-106` a `P-117`) |
| **Prefixo de Erros** | `SEA-001` a `SEA-005` |
| **Status** | Etapa 1 concluída — Etapa 2 em andamento (Arquiteto, AI Specialist, Designer) |

## 1. Dúvidas e Decisões (Especificação)
- **Dúvida 1 (Bug de UI):** Por que o gráfico trava/pisca no hover?
  - **Diagnóstico confirmado:** `.month-inspector` sem `min-height` fixo provoca layout shift >100px a cada entrada/saída do cursor; somado ao `(mouseleave)` individual por barra e `gap` de 8px entre botões, gera loop contínuo de hover/scroll.
- **Dúvida 2 (Sazonalidade real vs calendário da empresa):** Como evitar classificar como `FORTE` um produto que apenas segue meses fortes/fracos da empresa?
  - **Decisão:** Adotar Índice Sazonal Relativo à Empresa (`P-166`, `P-167`), exigindo repetição consistente entre anos (`P-168`) e exibindo benchmark com outros produtos (`P-169`).
- **Dúvida 3 (Investigação por IA):** Quando e o que a IA deve analisar?
  - **Decisão:** Acionamento 100% manual por botão (`P-170`), cobrindo pesquisa sobre o produto + cruzamento com a curva mensal + fatores climáticos, eventos e político-econômicos (`P-171`), com cache, rate limit e zero PII (`P-172`).

---

## 2. Tarefas e Critérios de Aceite (Escopo Funcional)

### Tarefa 1: Correção de Estabilidade Visual no Gráfico Mensal (`P-173`)
**Descritivo:** Eliminar completamente flicker, travamento e layout shift ao passar o mouse ou navegar por teclado nas 12 barras da *"Curva de Sazonalidade Mensal"*, além de corrigir os textos de elegibilidade (18 meses / 50%) na tela.
**Critérios de Aceite:**
- [ ] Passar o cursor rapidamente entre as 12 barras não altera a altura do `.chart-card` nem do `.month-inspector` (zero layout shift).
- [ ] O estado de hover só é limpo ao sair da área contínua do gráfico (`.bars-row`), sem piscar nos intervalos entre barras.
- [ ] `.bar-fill` e rótulos internos possuem `pointer-events: none`.
- [ ] Textos de `HISTORICO_CURTO` e `VENDA_ESPORADICA` refletem `18 meses` e `50%` conforme `P-107`.

### Tarefa 2: Motor de Sazonalidade Relativa à Empresa, Multi-Ano e Benchmark (`P-166` a `P-169`)
**Descritivo:** Evoluir `seasonality.py`, `sales_repository.py` (incluir `Tipo` no catálogo se necessário), `analytics_service.py` e `schemas.py` para computar o baseline geral da empresa, índice relativo ano a ano para N anos dinâmicos, classificação revisada de força com repetição multi-ano e benchmark frente ao catálogo/pares.
**Critérios de Aceite:**
- [ ] Produto que acompanha exatamente a curva mensal da empresa recebe índice relativo ~1.00 e força `FRACA`.
- [ ] Produto com pico em maio e vale em novembro consistentes em 2+ anos contra a curva da empresa recebe força `FORTE`.
- [ ] Produto com pico em apenas 1 ano ou inversão de sinal entre anos não recebe força `FORTE`.
- [ ] Algoritmo funciona dinamicamente para 2, 3 ou mais anos sem hardcode de 2025/2026.
- [ ] Resposta expõe índice relativo, índice bruto do produto, índice da empresa, razões por ano, `correlacaoComEmpresa`, `percentilSazonalidade` e `benchmarkPares`.
- [ ] Compatibilidade preservada para consumidores internos de `get_seasonality_index` (F6 e F2).

### Tarefa 3: Investigação de Sazonalidade por IA (LLM) Sob Demanda (`P-170` a `P-172`, `SEA-004`/`SEA-005`)
**Descritivo:** Criar serviço e endpoint `POST /api/v1/analytics/seasonality/{sku}/ai-insights` acionado apenas por clique manual em botão na tela, retornando diagnóstico estruturado sobre o produto, curva mensal e fatores externos (clima, eventos, política/economia, mercado), com cache 24h, cooldown 60s, sanitização anti-injection e zero PII.
**Critérios de Aceite:**
- [ ] Abrir a página ou selecionar um produto **nunca** dispara chamada ao endpoint de IA.
- [ ] Clicar no botão de IA exibe estado de carregamento claro e renderiza relatório estruturado (perfil do produto, leitura sazonal, fatores por categoria, recomendações e fontes/aviso metodológico).
- [ ] Nenhum dado de cliente, custo, margem ou faturamento absoluto da empresa é enviado no prompt.
- [ ] 2ª chamada no mesmo dia retorna resposta em cache; `forceRefresh=true` antes de 60s retorna `429 SEA-005`.
- [ ] Ausência de API key ou erro/timeout do provedor retorna `503 SEA-004` com banner amigável e botão de tentar novamente, sem afetar o restante da tela.

### Tarefa 4: Evolução Visual da Tela de Sazonalidade (Comparação + Painel IA)
**Descritivo:** Atualizar o gráfico e o painel do produto para exibir comparação **Produto vs Empresa**, comparativo ano a ano no inspetor/gráfico, indicador de benchmark no catálogo e o botão + painel dedicado da Investigação por IA.
**Critérios de Aceite:**
- [ ] Usuário visualiza claramente o índice relativo à empresa e a curva de referência da empresa.
- [ ] Inspetor exibe os valores de todos os anos disponíveis dinamicamente.
- [ ] Botão *"Investigar motivos com IA"* visível e acessível, respeitando os 8 estados interativos do Design System.


---

## 3. Checklist Técnico Atômico (Etapa 2 — Arquiteto)

> **Contrato de API:** `.agents/docs/api_contracts/analytics-sazonalidade.md` (v2.0.0)  
> **ADR:** `.agents/docs/adr/ADR-010-sazonalidade-relativa-e-ia-sob-demanda.md`  
> **Design Plan:** `.agents/docs/design/plans/analytics-sazonalidade.md` (v2)

### 3.1 Testes Automatizados TDD First (`tests/analytics/`)
- [ ] **T-01:** `test_seasonality_domain.py` — Baseline da empresa (`P-166`): agrega `net_revenue`, aplica detrending linear e normaliza média = `1.00`; base vazia lança `SeasonalityInsufficientBaseError` (`SEA-003`).
- [ ] **T-02:** `test_seasonality_domain.py` — Sazonalidade relativa (`P-167`, `C-11`, `C-12`): produto que acompanha a curva da empresa resulta em índice relativo ~`1.00`, força `FRACA` e alta `correlacao_com_empresa`; produto divergente em 2+ anos resulta em `FORTE`.
- [ ] **T-03:** `test_seasonality_domain.py` — Repetição direcional multi-ano (`P-168`, `C-13`): pico em apenas 1 ano NÃO classifica como `FORTE`.
- [ ] **T-04:** `test_seasonality_domain.py` — Multi-ano dinâmico (`P-167`, `C-14`): série de 3 anos (2025, 2026, 2027) agrega os 3 anos dinamicamente em `razoes_por_ano`.
- [ ] **T-05:** `test_seasonality_domain.py` — Benchmark de pares e percentil (`P-169`): `percentil_sazonalidade` em `[0, 100]` e fallback `CATEGORIA (>=5)` → `FORNECEDOR (>=5)` → `EMPRESA`.
- [ ] **T-06:** `test_seasonality_domain.py` — Retrocompatibilidade `get_seasonality_index` (ADR-010 DA-03) para F6/F2.
- [ ] **T-07:** `test_seasonality_ai.py` — Governança e sanitização (`P-171`, `P-172`): allowlist zero PII/financeiro absoluto e sanitização anti-injection.
- [ ] **T-08:** `test_seasonality_ai.py` — Cache 24h, cooldown 60s e erros (`P-172`, `C-16`–`C-18`): `cached=False` → `cached=True`, `forceRefresh=True` antes de 60s → `429 SEA-005`, sem chave/timeout/JSON inválido → `503 SEA-004`.
- [ ] **T-09:** `test_seasonality_api.py` — Contratos HTTP v2: `GET /seasonality/{sku}` (v2 retrocompatível, sem acionar IA) e `POST /seasonality/{sku}/ai-insights` (`200`, `400`, `404`, `429`, `503`).

### 3.2 Backend — Catálogo, Domínio Relativo e API v2 (`src/modules/analytics/`) `[PARALLEL-A]`
- [ ] **B-01:** `repository/sales_repository.py` e `domain/cross_sell.py` — Incluir `p.[Tipo]` em `_CATALOG_SQL` e `category: str = ""` em `CatalogEntry`.
- [ ] **B-02:** `domain/exceptions.py` e `api/error_handlers.py` — Adicionar `SeasonalityAiUnavailableError` (`SEA-004`, 503) e `SeasonalityAiRateLimitError` (`SEA-005`, 429).
- [ ] **B-03:** `domain/seasonality.py` — Implementar `compute_company_baseline`, cálculo relativo multi-ano dinâmico, força com repetição direcional, `correlacao_com_empresa`, `percentil_sazonalidade` e `benchmark_pares`, preservando `get_seasonality_index`.
- [ ] **B-04:** `api/schemas.py` — Evoluir schemas v2 (`tipo`, `indice_bruto_produto`, `indice_empresa`, `razoes_por_ano`, `correlacao_com_empresa`, `percentil_sazonalidade`, `anos_observados`, `benchmark_pares`) e adicionar `SeasonalityAiInsightsRequest/Data/Response`.
- [ ] **B-05:** `service/analytics_service.py` — Propagar `"Tipo"`, baseline da empresa, contexto de pares e novos campos v2 em `get_product_seasonality`, `get_seasonality_ranking` e `list_catalog_products`.

### 3.3 Backend — Investigação por IA Sob Demanda (`src/modules/analytics/`) `[PARALLEL-B]`
- [ ] **AI-01:** `service/seasonality_ai_client.py` — Adapter assíncrono via `httpx.AsyncClient` para Gemini 2.5 Flash (+ Google Search Grounding) e OpenAI opcional, `temperature=0.1`, timeout `30s`, validação Pydantic e mapeamento `SEA-004`.
- [ ] **AI-02:** `service/seasonality_ai_service.py` — Prompt builder seguro (system/user + anti-injection + allowlist zero PII), cache LRU 24h por `(sku, data_referencia)`, lock single-flight e cooldown 60s (`SEA-005`).
- [ ] **AI-03:** `service/analytics_service.py`, `api/router.py` e `.env.example` — Rota `async def post_seasonality_ai_insights` + documentação das variáveis de ambiente.

### 3.4 Frontend Angular — Fix UI, Comparação Relativa e Painel IA (`frontend/src/app/features/analytics/`) `[PARALLEL-C]`
- [ ] **F-01:** `models/seasonality.model.ts` — Interfaces TypeScript v2 + `SeasonalityAiInsightsRequest/Response`.
- [ ] **F-02:** `services/seasonality.service.ts` — Método `getAiInsights(sku, forceRefresh)` acionado apenas por clique manual.
- [ ] **F-03:** `pages/seasonality-page/` — Fix anti-flicker / zero CLS (`P-173`): `min-height` estável no `.month-inspector`, `(mouseleave)` somente em `.bars-row`, `gap: 0` nas 12 colunas, `pointer-events: none` nos internos e correção de copy `18 meses` / `50%`.
- [ ] **F-04:** `pages/seasonality-page/` — Alternador *Relativo à Empresa* | *Produto vs Empresa*, faixa de benchmark (`percentilSazonalidade`, `correlacaoComEmpresa`, `benchmarkPares`) e ciclos anuais dinâmicos no inspetor.
- [ ] **F-05:** `pages/seasonality-page/` — Botão manual *"Investigar motivos com IA"* + ficha editorial estruturada Papel & Tinta com os 8 estados (Skeleton Shimmer, tags sólidas de categoria, recomendações, fontes, aviso metodológico, cache/cooldown e erros `SEA-004`/`SEA-005` isolados).
- [ ] **F-06:** `pages/seasonality-page/*.spec.ts` — Specs Jasmine cobrindo `C-15`, botão manual IA, estados de erro/cache, hover estável e multi-ano.

### 3.5 Quality Gate 360
- [ ] **Q-01:** `pytest` 100% verde (novos testes + regressão v1).
- [ ] **Q-02:** `ng test` + `ng build` 100% verde.
- [ ] **Q-03:** `reviewer`, `ux_reviewer` e `security` aprovados.
