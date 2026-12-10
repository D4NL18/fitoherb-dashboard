# Entidade / Feature: Dashboard de Vendas (tela inicial)

> **Branch prevista:** `feature/dashboard-vendas` (a partir de `main`) · **Regras:** `P-174..P-193` · **ADR:** `ADR-011` · **Contrato:** `api_contracts/dashboard-vendas.md` · **Design:** `design/plans/dashboard-vendas.md` · **Privacidade:** `privacy/dashboard-vendas.md`

## 1. Dúvidas Resolvidas (Especificação)
- **Semana:** segunda-feira até a data de referência, nunca "últimos 7 dias" (pedido do usuário) → `P-174`.
- **Comparações:** mês anterior e ano anterior cortados exatamente no mesmo dia (pedido do usuário) → `P-175`, `P-176`.
- **Relatório do dia no topo, com anexos 3, 4 e 5** → `P-187..P-191`; anexos 4 e 5 fundidos num card em cascata (Design Plan §3.4).
- **Mapa e Curva ABC iguais aos anexos 1 e 2** → Design Plan §3.12 e §3.13.
- **Meta mensal simples, com histórico e botões de sugestão** → `P-185`, `P-188`, Design Plan §3.10.
- **Onde gravar a meta:** o banco é somente leitura (P-022) → overlay JSON em GCS (ADR-011 D4). `dbo.MetaMes` (metas por vendedor do ERP) só como referência.
- **Pendentes para o Checkpoint:** D-01 (legenda de `Status_CabPed`), D-02 (janela 08–18h), D-03 (Spread/Custo ICM na margem), D-04 (feriados municipais).

---

## 2. Tarefas e Etapas de Desenvolvimento

> Ordem: **T1 → (T2 ∥ T3) → T4 → T5 → T6 → T7**. `[PARALLEL]` = pode rodar em sessão/worktree separada (estado isolado em `STATE_Dashboard_<Frente>.md`).

### Tarefa 1: Fundação de dados e conciliação (gate antes do código)
**Descritivo:** provar no banco real cada fórmula do relatório do dia e das métricas, usando os anexos 3–5 como gabarito, e fechar D-01..D-03.
**Critérios de Aceite:**
- [ ] Composição de um dia de referência reproduz o anexo 4/5 com erro ≤ 0,5% (venda bruta, descontos, CMV, margem).
- [ ] Legenda de `Status_CabPed` confirmada pelo usuário e registrada em `P-187`/`P-189`.
- [ ] Planos de execução das consultas `overview`, `abc` e `cities` com mês e ano < 8 s cada no banco real.
**Checklist:**
- [ ] **T1.1** Script de conciliação em `tests/dashboard/fixtures/` (somente SELECT, agregados, sem nomes de clientes) — compara `Externo01.Vendas` × `dbo.Movimentacao` por dia.
- [ ] **T1.2** Medir tempo de `COUNT(DISTINCT)` por nota (mix médio) e ABC no ano; se > 8 s, pré-agregar por dia em memória (snapshot diário, padrão `sales_trend`).
- [ ] **T1.3** Fechar D-03 (Spread = `ValorVerbaVenda_Mov`? `MovimentacaoSpread`?) e atualizar `P-179`.
- [x] **T1.4** *(municipios_coords.json + holidays.json criados; cobertura medida: ver STATE_Dashboard_Backend.md)* Gerar `src/modules/dashboard/config/municipios_coords.json` a partir da base pública do IBGE (código, nome normalizado, UF, lat, lng) e medir cobertura das cidades vendidas (meta ≥ 98%); criar `config/holidays.json` (nacionais 2025–2027 + Salvador).

### Tarefa 2: Backend — domínio puro (TDD) `[PARALLEL com T3 após T1]`
**Critérios de Aceite:** testes unitários sem banco cobrindo `P-174..P-193`.
**Checklist:**
- [x] **T2.1 `domain/periods.py`:** `resolve_period(period, ref_date) -> DateRange`, `previous_range(...)`, `last_year_range(...)` — casos: 31/03→28/02, 29/02→28/02, semana ISO 1 que cruza o ano, segunda-feira (semana de 1 dia), domingo.
- [x] **T2.2 `domain/workdays.py`:** dias úteis com feriados; dias úteis restantes incluindo hoje.
- [x] **T2.3 `domain/metrics.py`:** faturamento, margem (R$/%/p.p.), ticket, clientes, pedidos/cliente, mix; `Comparison` com `deltaPct=None` em base 0.
- [x] **T2.4 `domain/abc.py`:** classificação 80/95 com a regra da fronteira (`P-186`); exclusão de faturamento ≤ 0.
- [x] **T2.5 `domain/goals.py`:** meta diária/semanal/anual, esperado até hoje, sugestões (`LY_PLUS`, `AVG3_PLUS`, `ERP`) com percentual parametrizável; validação de limites (`DSH-002`).
- [x] **T2.6 `domain/today.py`:** previsão, status (ON_TRACK/ATTENTION/BELOW/NO_GOAL), ritmo/projeção 18h, horas restantes; casos antes das 08h, após 18h, fim de semana.
- [x] **T2.7 `domain/exceptions.py`:** `DashboardDomainError` + subclasses com códigos `DSH-001..006`.

### Tarefa 3: Backend — repositório, cache, metas e API
**Checklist:**
- [x] **T3.1 `repository/dashboard_repository.py`:** *(implementado; validação das SQL no banco real: ver `STATE_Dashboard_Backend.md`)* consultas parametrizadas e agregadas (vendas por dia; por dia×vendedor; por dia×fornecedor; por cidade/UF; ABC produto/cliente; notas/clientes/mix por período; `Movimentacao` por dia; `CabPedidos` do dia por status/hora; `MetaMes` por mês). Sem `SELECT *`, sem loop de consultas. Usa `src/core/database.py` (somente leitura).
- [x] **T3.2 `service/cache.py`:** TTL por natureza (60 s / 5 min / 6 h) + single-flight por chave.
- [x] **T3.3 `service/goals_store.py`:** leitura/escrita de `dashboard/goals.json` no GCS com `ifGenerationMatch` (local em `outputs/` em dev); `409 DSH-003` em conflito; `updatedBy` = usuário do HTTP Basic.
- [x] **T3.4 `service/dashboard_service.py`:** orquestra repo + domínio + cache; pseudonimiza `Cod Cliente` (HMAC com segredo do Secret Manager) no ABC de clientes.
- [x] **T3.5 `api/schemas.py` + `api/router.py`:** Pydantic v2 para query/body (period enum, date, limit ≤ 200, q 2–60, value > 0 ≤ 1e8); router fino; handler de erros do módulo (padrão `TrendAPIRoute`); `Cache-Control: no-store` em `/today` e `/abc/customers`; registrar router em `src/api.py`.
- [x] **T3.6** Testes de contrato (TestClient + repositório fake): envelope `data/meta`, códigos HTTP, camelCase, ausência de campos PII.

### Tarefa 4: Frontend — fundação e Relatório do Dia
**Checklist:**
- [ ] **T4.1** Rota `/dashboard` lazy (`features/dashboard/`), redirecionamentos `''`/`'**'` → `dashboard`, "Dashboard" como 1ª aba da navbar.
- [ ] **T4.2** `models/dashboard.models.ts` (tipos do contrato, sem `any`), `services/dashboard-api.service.ts`, `store/dashboard.store.ts` (Signals: período, data, estado por bloco, auto-refresh 5 min com `visibilitychange`), estado na URL.
- [ ] **T4.3** Pipes/utilitários: moeda cheia/compacta, %, p.p., rótulos de comparação, frase de comparação do período.
- [ ] **T4.4** Componentes: `today-forecast-card`, `today-ops-card` (×4), `today-composition-card`, `seller-discount-table` (limite em `localStorage`).

### Tarefa 5: Frontend — período, metas e modais
- [ ] **T5.1** `period-filter` (segmented + date picker, sticky).
- [ ] **T5.2** `revenue-goal-card`, `kpi-card` (com sparkline SVG), `monthly-revenue-chart` (barras SVG), `period-evolution-chart` (linha SVG).
- [ ] **T5.3** `kpi-detail-modal` (série + tabela, foco preso, Esc), `goal-modal` (referências, 3 sugestões com ±, input moeda, conflito 409).

### Tarefa 6: Frontend — rankings, mapa e Curva ABC (`@defer on viewport`)
- [ ] **T6.1** `ranking-card` genérico (vendedor/fornecedor) + modal "ver todos".
- [ ] **T6.2** `city-map` com Leaflet lazy (`npm i leaflet @types/leaflet`), tiles CARTO Positron, bolhas √valor, sincronismo lista↔mapa, chips de UF, busca.
- [ ] **T6.3** `abc-table` genérico (produtos/clientes): busca com debounce 300 ms, chips A/B/C, scroll interno, "carregar mais".

### Tarefa 7: Quality Gate e release
- [ ] **T7.1** Karma: store (troca de período, refresh, erro por bloco), pipes, goal-modal (sugestões e 409), abc-table; pytest completo do módulo.
- [ ] **T7.2** `ng build` (bundle inicial não pode crescer > 15 kB; chunk do dashboard e do mapa separados), Lighthouse ≥ 90 em Performance/Accessibility na rota `/dashboard`.
- [ ] **T7.3** Revisões: `reviewer`, `ux_reviewer` (8 estados, Anti-IA, fidelidade aos anexos), `privacy_officer` (ABC de clientes/vendedores), `security` básico pelo `reviewer` (somente leitura no SQL, escrita só no GCS de metas).
- [ ] **T7.4** `devops`: variável do bucket de metas e segredo HMAC no Cloud Run; PR com descrição.

## 3. Estimativa
| Bloco | Esforço |
| :--- | :--- |
| T1 Conciliação | 0,5–1 dia |
| T2 + T3 Backend | 2–3 dias |
| T4 + T5 Frontend topo/período/metas | 3 dias |
| T6 Rankings/mapa/ABC | 2 dias |
| T7 Qualidade/release | 1 dia |
| **Total** | **~9–10 dias úteis** |
