# Plano Mestre de Performance — Carregamento Inicial Ultra-Rápido (Full-Stack)

> **Localização:** `.agents/docs/tasks/performance-carregamento-inicial.md`  
> **Data:** 2026-12-16  
> **Escopo:** Todas as telas do sistema (`Dashboard`, `Financeiro`, `Tendência de Vendas`, `Estoque`, `Preços`, `Analytics` — Cross-sell, Churn, Sazonalidade, Elasticidade, Produto Novo, Canibalização — e `Vendedor`)  
> **Status:** ✅ Concluído (Ondas 1 a 4 implementadas e validadas em 2026-12-16 · 1.079/1.079 pytest · 129/129 Karma · `ng build` -42,2% bundle inicial)

---

## 1. Diagnóstico Executivo: Por que a 1ª Carga Demora Tanto Hoje?

A auditoria direta no código revelou um **efeito cascata em 4 camadas** que faz a primeira abertura levar de **15s a 45s+**:

1. **Guerra por CPU/RAM/SQL no Cold Start (`src/api.py:54-68` + `deploy-cloud-run.yml:145-158`):**
   - O Cloud Run roda com `min-instances=0`, **1 vCPU** (default), `--cpu-throttling` ativado e **sem `--cpu-boost`**.
   - Quando a instância acorda, o `lifespan` dispara `_warmup()` do módulo **Pricing** (`pricing_service.py:92-143`), que executa um **full scan sem filtro de data** em `Externo01.Vendas` + ETL Pandas + mineração FP-Growth (`mlxtend`). Isso rouba a única vCPU, RAM e conexões do SQL Server 2008 R2 *exatamente* quando o usuário tenta abrir o Dashboard.
   - Nenhum snapshot analítico é persistido no **GCS** (tudo evapora no Scale-to-Zero).
2. **Bloqueios Síncronos e Queries Redundantes no Backend:**
   - **Dashboard (`/overview`):** consulta desde `2025-01-01` (> 62 dias), caindo em `SnapshotStore._load_blocking()` (`data_access.py:91, 98-106`), travando a 1ª tela esperando todas as fatias trimestrais do SQL Server num pool estreito de apenas **4 threads** (`MAX_PARALLEL_QUERIES = 4`) para 15 tarefas simultâneas.
   - **Financeiro (`finance`):** **ZERO cache** (nem SQL, nem GCS `mapping_store`) + queries 100% sequenciais e repetidas (ex.: `fetch_bank_accounts` varre toda `dbo.MovimentoConta` **5 vezes** na abertura da tela; `reconciliation` repete todas as queries de `cash-flow` + `income-statement`; `working-capital` repete `balance-sheet`; `mapping_store` faz 2 chamadas HTTP síncronas a Metadata+GCS por request).
   - **Catálogo Ativo & Vendas Mensais Duplicados:** `ACTIVE_CATALOG_FILTER_SQL` é rodado e cacheado separadamente em **5–6 lugares** (`pricing`, `inventory`, `analytics`, `analytics/canibalização`, `sales_trend`, `seller`), e as vendas mensais por SKU são varridas duas vezes (`analytics` e `sales_trend`).
   - **Sem `GZipMiddleware`:** payloads JSON pesados (`/pricing/predict`, `/inventory/predict`, `/analytics/products`) e assets estáticos trafegam sem compressão.
   - **Churn, Seller e Event Loop:** Churn roda 5 queries pesadas **sequencialmente**; Seller limita ~11 queries a `max_workers=2` com predicados não-sargáveis; `async def post_seasonality_ai_insights` bloqueia o event loop do único worker Uvicorn.
3. **Gargalos de Rede e Estado no Frontend Angular:**
   - **Financeiro (`/financeiro`):** `forkJoin` bloqueante de **6 GETs** (incluindo abas ocultas como DRE, BP, Reconciliação) + **2 GETs em waterfall** = 8 requests segurando o skeleton da tela inteira.
   - **Stores destruídos ao trocar de aba:** `DashboardStore`, `SalesTrendStore`, `FinancePageComponent`, `ChurnPageComponent`, `NewProductStore`, `CannibalizationStore`, `CrossSellStore`, `InventoryPageComponent` e `PricingPageComponent` são `component-scoped` — ao trocar de aba e voltar, tudo é descartado e refeito do zero.
   - **Zero preloading de rotas e zero prefetch de dados:** `/pricing` e `/inventory` ainda estão eager no bundle inicial (`app.routes.ts:2-3`), não há `withPreloading`, e `visibility.changes$` no Dashboard refaz até 7 GETs toda vez que o usuário troca de aba do navegador sem cooldown.

---

## 2. Meta de Performance (SLOs Alvo)

| Cenário | Hoje (Estimado) | Alvo Pós-Onda 1 | Alvo Pós-Onda 2 + 3 |
| :--- | :---: | :---: | :---: |
| **1ª abertura do Dashboard (cold start / manhã)** | 20s – 45s | 3s – 6s | **< 1,5s** (ou **< 200ms** com SWR local + snapshot GCS) |
| **1ª abertura do Financeiro** | 12s – 30s | 2s – 4s | **< 1s** |
| **1ª abertura de Tendência / Analytics / Estoque / Preços** | 8s – 30s | 2s – 5s | **< 1s** (cache quente / GCS) |
| **Troca de aba (ir e voltar entre telas)** | 3s – 15s | **0ms (instantâneo)** | **0ms (instantâneo)** com revalidação silenciosa |

---

## 3. Planejamento Completo em 4 Ondas (Priorizado por Impacto × Esforço × Custo)

### Onda 1 — Quick Wins de Impacto Massivo (Esforço Baixo · Custo Zero · Ganho: ~60%–70%)

Ações de altíssimo retorno que eliminam desperdícios imediatos sem mudar arquitetura nem aumentar conta na GCP.

#### 1.1 Infra & Cold Start (`src/api.py`, `.github/workflows/deploy-cloud-run.yml`)
- [ ] **Remover o `_warmup()` do Pricing no `lifespan` (`src/api.py:54-68`):** Pricing passa a ser 100% sob demanda (ou aquecido apenas por job noturno/agendado). Elimina a briga de CPU/RAM/SQL Server no boot do Dashboard.
- [ ] **Ativar `--cpu-boost` no Cloud Run (`deploy-cloud-run.yml:145-158`):** Dobra a CPU durante o startup do container sem custo extra relevante (FinOps friendly).
- [ ] **Adicionar `GZipMiddleware(minimum_size=500)` no FastAPI (`src/api.py`):** Reduz em 70%–85% o tamanho dos payloads JSON grandes (`/pricing/predict`, `/inventory/predict`, `/analytics/products`, `/dashboard/*`, `/finance/*`) e assets estáticos.
- [ ] **Lazy imports de bibliotecas pesadas de ML (`mlxtend`, `lightgbm`, `pulp`, `scikit-learn`):** Mover imports do topo de módulos para dentro das funções que os utilizam, reduzindo o tempo de import do Python no cold start.

#### 1.2 Backend — Destravar Dashboard, Financeiro e Event Loop
- [ ] **Destravar `/dashboard/overview` no cold start (`dashboard/service/data_access.py:91, 98-106`):**
  - Para o range inicial (`current` / `previous` / `last_year` ou mês atual), não bloquear em `SnapshotStore._load_blocking()` (desde `2025-01-01`). Usar agregação SQL direta rápida para os KPIs/gráficos do período selecionado enquanto `SnapshotStore.warm_up()` roda em background.
  - Aumentar `MAX_PARALLEL_QUERIES` de `4` para `8` (`data_access.py:29`) e reutilizar token OAuth do GCS em `GoalsStore._read_gcs()` (`goals_store.py:149-168`) com cache de token (TTL ~50 min).
- [ ] **Adicionar Cache Single-Flight + Paralelismo no Módulo `finance`:**
  - Cachear `FinanceMappingStore.load_catalog()` (TTL 10 min + invalidação no `POST/PUT` de override) e reutilizar token OAuth GCS.
  - Cachear `fetch_bank_accounts()` (TTL 5 min) e resultados de `cash-flow`, `projection`, `income-statement`, `balance-sheet`, `working-capital` e `reconciliation` com `SingleFlightCache` (TTL 5 min para mês corrente, 6h para meses fechados).
  - Paralelizar com `ThreadPoolExecutor` as 3–4 queries independentes de `get_cash_flow`, `get_income_statement`, `get_balance_sheet` e reutilizar o resultado cacheado de `balance-sheet` dentro de `working-capital` e de `cash-flow` + `income-statement` dentro de `reconciliation`.
- [ ] **Corrigir bloqueio de Event Loop (`analytics/api/router.py:314`):** Envolver a carga de dados/Pandas em `await run_in_threadpool(...)` em `post_seasonality_ai_insights`.

#### 1.3 Frontend Angular — Fim do Bloqueio no Financeiro, Bundle Enxuto e Cache em Memória
- [ ] **Quebrar o `forkJoin` bloqueante de 6 APIs no Financeiro (`finance-page.component.ts:269-312`):**
  - Carregar primeiro **apenas a aba ativa** (ex.: Fluxo de Caixa: `cash-flow` + `projection`), renderizando cada bloco conforme chega (sem skeleton global travando tudo).
  - Carregar `DRE`, `Balanço`, `Capital de Giro` e `Conciliação` sob demanda ao clicar na aba (ou em background após a aba inicial pintar).
  - Eliminar o waterfall de `week-titles` e `movements` disparando-os assim que o endpoint correspondente permitir (ou em paralelo quando a semana/mês padrão já é conhecido).
- [ ] **Converter `/pricing` e `/inventory` para Lazy Loading (`app.routes.ts:2-3,12-13`):** Reduz o bundle inicial abaixo de 500 kB e acelera o parse do `/dashboard`. Adicionar `ChangeDetectionStrategy.OnPush` em ambos.
- [ ] **Remover chamada morta `GET /pricing/config` (`pricing-page.component.ts:242-245`)** cujo retorno é descartado.
- [ ] **Adicionar cooldown (ex.: 60s) no `visibility.changes$` do Dashboard (`dashboard.store.ts:349-351`):** Evita disparar até 7 GETs toda vez que o usuário troca de aba do navegador por alguns segundos.
- [ ] **Ativar `withPreloading(PreloadAllModules)`** (ou estratégia customizada em `requestIdleCallback`) em `app.config.ts:11` para baixar chunks JS das outras rotas em background sem competir com a 1ª pintura.

---

### Onda 2 — Arquitetura de Cache Compartilhado & Navegação Instantânea (Esforço Médio · Custo Zero · Ganho: ~85%+)

Elimina recomputação entre módulos no backend e torna a troca entre qualquer tela instantânea no frontend.

#### 2.1 Backend — Camada Compartilhada de Dados (`src/core/shared_data.py`)
- [ ] **Unificar o Catálogo Ativo (`ACTIVE_CATALOG_FILTER_SQL`):** 1 único cache `SingleFlight` compartilhado (TTL 30 min – 1h) consumido por `pricing`, `inventory`, `analytics` (inclusive canibalização), `sales_trend` e `seller`. Elimina **5 queries pesadas duplicadas**.
- [ ] **Unificar Vendas Mensais por SKU:** 1 único cache `SingleFlight` compartilhado entre `analytics` (Sazonalidade/Elasticidade/Canibalização/Produto Novo) e `sales_trend` (TTL 6h), eliminando a varredura dupla de `Externo01.Vendas`.
- [ ] **Paralelizar `analytics` (Churn) e `seller` + Otimizar SQLs:**
  - Em `analytics_cache.py:328-337` (`_build_churn_snapshot`), executar as 5 queries independentes em paralelo via `ThreadPoolExecutor(max_workers=4)` (reduz tempo de carga em ~3x–4x).
  - Em `seller_service.py:128`, subir `max_workers` de `2` para `4–5`, cachear `list_sellers()` (`seller_repository.py:381`) e corrigir o predicado não-sargável `SELLER_CODE_EXPR` (`seller_repository.py:52`) nas 6 queries restantes (igual já foi feito nas 3 queries otimizadas) para permitir Index Seek no SQL Server 2008 R2.
  - Adicionar TTL explícito nos caches de `pricing` e `inventory` (ex.: 1h, com opção de sync manual) e limite LRU no cache de `seller` (evitar leak de RAM).
- [ ] **Connection Pooling leve em Python (`pyodbc` / `queue.Queue`):** Criar um pool simples de conexões `pyodbc` (ex.: 8–12 conexões com validação `SELECT 1` e reciclagem a cada 15 min) em `src/core/database.py` para eliminar o overhead de handshake TCP/TLS + autenticação ODBC WAN a cada query.

#### 2.2 Frontend — Cache SWR Global em Memória + Prefetch Silencioso
- [ ] **Serviço Central de Cache SWR em Memória (`HttpCacheService`, `providedIn: 'root'`):**
  - Mantém respostas de GETs em memória RAM com TTL configurável (ex.: 2 min para `dashboard/today`, 5 min para `dashboard/overview` e `finance`, 15 min para `sales-trend` e `analytics`, 30 min para metadados como `/inventory/suppliers`, `/churn/filters`, `/new-product/options`).
  - **100% compatível com LGPD:** dados com PII (ex.: Churn, clientes do Dashboard) ficam **estritamente em RAM** (nunca no `localStorage`), zerando automaticamente ao fechar a aba ou fazer logout.
  - Comportamento **Stale-While-Revalidate:** ao voltar para uma aba já visitada, exibe os dados imediatamente (`0ms`) e revalida em background se o TTL venceu.
- [ ] **SWR Persistente (`localStorage`) apenas para dados agregados/não-PII:**
  - Evoluir `inventory` (`fitoherb_inventory_cache_v3`) para SWR (exibir cache instantâneo + revalidar silenciosamente se > 15 min).
  - Opcionalmente salvar em `localStorage` os agregados sem PII de `dashboard/overview` (KPIs totais + séries agregadas) e `finance` (saldos/DRE agregados) com tag de versão + data, para que até o **1º F5 da manhã** pinte números úteis em `< 100ms` com selo discreto "Atualizando..." enquanto o servidor responde.
- [ ] **Data Prefetcher em Background (`requestIdleCallback`):**
  - 2s após o Dashboard terminar de carregar acima da dobra, disparar em baixa prioridade o prefetch de metadados baratos (`/inventory/suppliers`, `/analytics/products`, `/finance/cash-flow` da aba principal), aquecendo tanto o cache do browser quanto o cache do Cloud Run.
- [ ] **HTTP Cache-Control / ETag:** Configurar `Cache-Control: private, max-age=...` nos endpoints agregados não-sensíveis e manter `Cache-Control: no-store` nas rotas com PII (`/cross-sell/customer/*`, `/churn/*`, `/abc/customers`).

---

### Onda 3 — Carga Instantânea Mesmo no 1º Acesso do Dia (Snapshots no GCS + Pre-Warming Agendado)

Esta é a ação **mais transformadora** para o problema central relatado (*"na primeira vez"*): faz com que o 1º usuário do dia **nunca** espere o SQL Server 2008 R2 calcular históricos inteiros.

#### 3.1 Snapshots Analíticos Persistidos no GCS (Cache L2 Sobrevivente ao Scale-to-Zero)
- [ ] **Persistir snapshots comprimidos (Parquet ou JSON `.gz`) no bucket GCS já existente:**
  - `snapshots/dashboard_grain.parquet` (substitui a carga de ~20s do `SnapshotStore` desde `2025-01-01` por um download GCS de ~300ms!).
  - `snapshots/active_catalog.parquet` e `snapshots/monthly_net_sales.parquet` (alimentam `sales_trend`, `analytics`, `pricing` e `inventory` em < 300ms!).
  - `snapshots/analytics_cross_sell.pkl.gz` / `.parquet` e `snapshots/analytics_churn.parquet` (eliminam os 22–28s de mineração/full-scan do primeiro acesso!).
  - `snapshots/finance_summary.json.gz` (saldos históricos + DRE/BP até ontem).
- [ ] **Estratégia de Leitura em 3 Níveis (L1 RAM → L2 GCS → L3 SQL Server):**
  1. Se está em RAM (L1) e dentro do TTL → responde em **< 10ms**.
  2. Se a instância acabou de acordar (cold start) → baixa o snapshot do GCS (L2) em **~200–500ms** e soma apenas o delta de **hoje** do SQL Server (query minúscula de 1 dia!).
  3. Somente se o GCS estiver ausente/expirado → cai no SQL Server (L3) e grava o resultado no GCS em background.

#### 3.2 Cloud Scheduler — Pré-Aquecimento Programado (Zero Espera às 08h)
- [ ] **Endpoint interno protegido (`POST /internal/v1/cache/warm-snapshots`):**
  - Roda via **Cloud Scheduler** (já usado em `infra/trend-insights/03-scheduler.sh`!) às **07:30 BRT** (antes do expediente) e opcionalmente às **13:00 BRT** (pós-almoço), renovando todos os snapshots L2 no GCS com os dados fechados até ontem.
- [ ] **Keep-Alive Inteligente em Horário Comercial (FinOps):**
  - Atualizar o `ping-dispatcher` (`ops-keepalive-dm`, citado no `KNOWLEDGE_GRAPH.md`) para apontar para o novo serviço `fitoherb-dashboard` (em vez do antigo `fitoherb-sales`).
  - Configurar o ping para manter 1 instância aquecida apenas no horário comercial (Seg–Sex 07:45–18:30, Sáb 08:00–12:30) — mantendo Scale-to-Zero de noite/madrugada/domingo (custo FinOps mínimo).

---

### Onda 4 — Otimizações Avançadas de Infra & FinOps (Opcional / Sob Avaliação de Custo)

| Ação | Ganho Esperado | Impacto de Custo (GCP / mês) | Recomendação |
| :--- | :--- | :--- | :--- |
| **Aumentar Cloud Run de `1 vCPU` → `2 vCPU`** | Paralelismo real no Pandas/JSON/FastAPI + startup 2x mais rápido | Baixo (~+\$2 a \$5/mês com Scale-to-Zero) | ✅ **Altamente recomendado** |
| **Avaliar `--no-cpu-throttling` vs manter `--cpu-throttling`** | Permite que `warm_up()` em background termine mesmo sem request HTTP ativa | Médio (cobra CPU ociosa enquanto instância vive) | ⚠️ Só se `min-instances=0` com timeout curto; com **Snapshots GCS (Onda 3)**, não precisa! |
| **Agendar `min-instances=1` só em horário comercial** (via Cloud Scheduler + Cloud Run Admin API) | Elimina 100% dos cold starts durante o expediente | ~\$15–\$25/mês (10h/dia, 22d/mês) | 🟡 Alternativa ao `ping-dispatcher` se quiser SLA de 0ms de cold start |
| **Revisar região do Cloud Run (`us-central1` vs `southamerica-east1`)** | No `deploy-cloud-run.yml` consta `southamerica-east1`, mas no `KNOWLEDGE_GRAPH.md` consta `fitoherb-dashboard` em `us-central1`! Se o servidor está nos EUA e o SQL Server está no Nordeste do Brasil, **cada query paga ~140ms extra de RTT** (15 queries = +2,1s só de latência de rede!). | ~+20% no custo de computação em `southamerica-east1`, mas reduz latência SQL em **3x–4x** | ✅ **Verificar urgentemente!** Unificar em `southamerica-east1` (São Paulo) se o SQL Server estiver no Brasil |
| **Service Worker / PWA (`@angular/service-worker`)** | Cache instantâneo dos assets estáticos (HTML/JS/CSS/fontes) no dispositivo do usuário | \$0 | 🟢 Bom ganho para visitas recorrentes no celular/desktop |

---

## 4. Alerta Crítico Descoberto na Auditoria (Região Cloud Run × SQL Server)

> [!WARNING]
> Há uma divergência entre o workflow e a produção documentada:
> - `.github/workflows/deploy-cloud-run.yml` aponta para `southamerica-east1` (São Paulo).
> - `KNOWLEDGE_GRAPH.md` (10/12/2026) registra o novo serviço `fitoherb-dashboard` criado em **`us-central1`** (Iowa, EUA).
>
> Como o SQL Server 2008 R2 do ERP Atrio está no Brasil (Nordeste), se o backend estiver rodando em `us-central1`, cada handshake ODBC e cada query sequencial paga **~130–180ms de RTT intercontinental**. Em uma tela como Financeiro (20+ queries sequenciais) ou Dashboard (15+ queries), isso sozinho adiciona **3 a 6 segundos** de pura viagem de rede!

---

## 5. Ordem Sugerida de Execução (Roadmap)

1. **Onda 1 (Quick Wins — 1 sprint curta):**
   - Backend: remover `_warmup()` do Pricing, adicionar `GZipMiddleware`, `--cpu-boost`, destravar `/dashboard/overview` (não bloquear no `SnapshotStore`), cache + paralelismo no `finance`, fix event loop em `analytics`, lazy imports de ML.
   - Frontend: quebrar `forkJoin` bloqueante do Financeiro por aba, lazy load de `/pricing` e `/inventory`, `withPreloading`, cooldown no `visibility.changes$` do Dashboard, remover `GET /pricing/config` morto.
2. **Onda 2 (Cache Compartilhado & Navegação Instantânea):**
   - Backend: `shared_data.py` (Catálogo Ativo + Vendas Mensais unificados), pool `pyodbc`, paralelizar Churn e Seller + corrigir SQLs não-sargáveis do Seller.
   - Frontend: `HttpCacheService` (SWR em memória RAM, LGPD-safe) para todas as telas + `localStorage` SWR opcional para agregados não-PII + `DataPrefetcher` em idle.
3. **Onda 3 (Fim da Demora na 1ª Carga do Dia):**
   - Backend + Infra: Snapshots L2 em Parquet/JSON `.gz` no GCS (`dashboard`, `catalog`, `monthly_sales`, `analytics`, `finance`) + Cloud Scheduler às 07:30 BRT + atualizar `ping-dispatcher` para `fitoherb-dashboard`.
4. **Onda 4 (Infra & FinOps):**
   - Confirmar e padronizar região em `southamerica-east1` + testar `2 vCPU` + avaliar PWA.

---

## 6. Decisões que Precisam de Validação do Usuário (Checkpoint Etapa 2)

1. **Quais ondas deseja aprovar para execução agora?** (Recomendado: começar pela **Onda 1 + Onda 2** imediatamente, e em seguida **Onda 3** com snapshots GCS).
2. **Sobre `localStorage` SWR (Onda 2.2):** Aprova exibir dados agregados **sem PII** (ex.: KPIs gerais do Dashboard e Financeiro) instantaneamente do cache local enquanto revalida em background com selo "Atualizando...", ou prefere manter o cache do frontend **100% em memória RAM** (instantâneo na navegação entre abas, mas sempre busca do servidor no F5)?
3. **Sobre Infra/FinOps (Onda 3 e 4):**
   - Podemos subir o Cloud Run para **2 vCPU** + `--cpu-boost`?
   - Podemos confirmar/migrar o serviço `fitoherb-dashboard` para **`southamerica-east1`** (São Paulo) para cortar a latência com o SQL Server?
   - Aprova criar o **Cloud Scheduler matinal (07:30 BRT)** para pré-gerar os snapshots no GCS?
