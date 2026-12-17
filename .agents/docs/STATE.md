# STATE — Esteira Consolidada (Orquestrador Integrador)

**Status das Features em Paralelo (Atualizado 2026-11-13 após Auditoria & Otimização UI/UX):**
- **F5 Elasticidade:** Concluída até Etapa 4 + Revisão UI/UX (`02011f6` · 14/14 pytest, 128/128 karma, `ng build` OK) · Branch `feature/analytics-elasticidade`
- **F1 Sazonalidade:** Concluída até Etapa 4 + Revisão UI/UX (`7c45cbf` · 17/17 pytest, 112/112 karma, `ng build` OK) · Branch `feature/analytics-sazonalidade`
- **F3 Churn:** Concluída até Etapa 4 + Revisão UI/UX (`df5853f` · 17/17 pytest, 112/112 karma, `ng build` OK) · Branch `feature/analytics-churn`
- **F6 Canibalização:** Checkpoint da Etapa 2 + Revisão Design Plan Papel & Tinta (`6082025` · Pausada para Etapa 3 aguardando F5) · Branch `feature/analytics-canibalizacao`
- **F2 Produto Novo:** Checkpoint da Etapa 2 + Revisão Design Plan Papel & Tinta (`e987be3` · Pausada para Etapa 3 aguardando F1) · Branch `feature/analytics-produto-novo`
- **Tendência de Vendas (`sales-trend`):** Revisão UI/UX concluída (`fe68131` · 56/56 pytest na feature, 160/160 karma; `ng build` pendente pós-remoção externa da worktree) · Branch `feature/sales-trend`
**Feature ativa:** F7 — Diagnóstico de motivos da Tendência de Vendas com IA (Gemini 4 Hydrogen/Neon) · worktree `claude/ai-sales-trend-analysis-8b0d75`
**Etapa atual:** Etapas 1 a 5 concluídas na branch (2026-11-25), sem push/PR; pendentes de execução humana: infra GCP (`infra/trend-insights/`), gate de memória 7.1-M, spike do SDK google-genai, 7.4 visão por fornecedor, parecer jurídico CP-10
**Faixa reservada para F7:** `P-150+`, erros `TIA-XXX`, `ADR-009` (P-128..P-138 canibalização e P-139..P-149 produto novo estão nas worktrees de origem)
**Último ID de regra usado:** `P-187` (P-150..P-187: F7 diagnóstico da tendência com IA; P-128..P-138 canibalização; P-139..P-149 produto novo, em worktree)

- **F1 Sazonalidade v2 (Relativa + Fix UI + IA Sob Demanda):** Concluída até Etapa 4 Quality Gate 360 em 2026-12-08 (`P-166..P-173`, `ADR-010`, Contrato v2.0, Design Plan v2 · 102/102 pytest + 195 regressão + 31/31 Karma + `ng build` OK · `reviewer`, `ux_reviewer` e `security` APROVADOS) · Agentes: `analyst`, `architect`, `ai_specialist`, `designer`, `backend_engineer`, `frontend_engineer`, `reviewer`, `ux_reviewer`, `security` (Bypass: `dba` sem DDL, `privacy_officer` dedicado sem PII — allowlist estrita Zero PII no LLM)
- **Financeiro (BP, DFC, DRE gerenciais + IA `gemini-4-hydrogen`):** Concluída até Etapa 4 Quality Gate 360 em 2026-12-09 (`P-150..P-165`, `ADR-009`, Contrato `finance.md`, Design Plan `financeiro.md`, Privacidade `financeiro.md` · 21/21 pytest incluindo auth hardening 429 + 2/2 Karma + `ng build` OK · chunk lazy 29,20 kB) · `STATE_Financeiro.md`

- **Dashboard de Vendas (tela inicial):** ⏸️ Checkpoint da Etapa 2 em 2026-12-09 (`P-174..P-193`, `ADR-011`, contrato `dashboard-vendas.md`, Design Plan, parecer LGPD) · Agentes: PO/analista, arquiteto e designer consolidados pelo orquestrador; `privacy_officer` parecer prévio (Bypass: `dba` sem DDL, `ai_specialist` sem IA, `security` dedicado sem mudança de auth) · `STATE_Dashboard.md`

- **Sessão do Hub Fitoherb (login único, só ADMIN):** Etapa 3 concluída na branch `feat/hub-por-cargo` em 2026-12-10 (`P-200..P-209`, `ADR-012` substitui o Basic P-033, `business_rules/hub.md` · pytest 1674 passed + 12 falhas pré-existentes de DB sem `.env` · Karma 583/589 com as mesmas 6 falhas do baseline · `ng build` OK) · Pendente: deploy depende das Fases 0/1 do hub (`api.fitoherb.com.br` + JWKS); até lá `AUTH_MODE=basic` como variável do repositório

- **Performance de Carregamento Inicial (Full-Stack — Todas as Telas):** ✅ Etapas 2, 3 e 4 concluídas em 2026-12-16 · Plano mestre em `.agents/docs/tasks/performance-carregamento-inicial.md` (4 Ondas implementadas: Quick Wins, Cache Compartilhado + SWR LGPD-safe, Snapshots L2 GCS + Scheduler matinal/meio-dia, Infra Cloud Run `--cpu=2` + `--cpu-boost` em `southamerica-east1`) · Validação: **1.079/1.079 pytest** integrados + **129/129 Karma** nos módulos alterados/criados + **`ng build` limpo** (bundle inicial **595,13 kB → 344,17 kB, -42,2%**, zero warning de budget) + YAML/Bash validados · Pendente de execução humana em produção: rodar scripts em `infra/cache-warmup/` e fazer commit/push quando desejar.

- **Responsividade Mobile-First do Dashboard Principal (T3 — Frontend/UI):** ✅ Concluída em 2026-12-17 · Seção 9 adicionada em `.agents/docs/design/plans/dashboard-vendas.md` · Agentes acionados: `designer` → `developer` (24 arquivos de UI/CSS) → `ux_reviewer` (APROVADO) + `reviewer` (APROVADO COM RESSALVAS → 3 pontos de polish aplicados) · Bypasses justificados: `product_owner` e `analyst` (ajuste responsivo em tela existente sem novo escopo funcional), `dba` (sem banco), `ai_specialist` (sem IA), `privacy_officer` (sem novo tratamento de PII), `security` dedicado (sem mudança de auth/cripto; checagem padrão no `reviewer`), `devops` (entrega local sem release) · Validação: `ng build` limpo (`exit code 0`, zero warnings de budget CSS) + 123/125 Karma (2 falhas pré-existentes no baseline).

- **Hotfix Classificador IA Financeiro — Vertex AI ADC + Resiliência + GCS Overlay (T4 — Bugfix):** ✅ Concluído em 2026-12-17 · Agentes acionados: `tester` (TDD Red) → `developer` (implementação) → `reviewer` (APROVADO COM RESSALVAS → 3 pontos de polish aplicados) · Bypasses justificados: `product_owner`, `analyst`, `architect`, `designer`, `dba`, `privacy_officer`, `ux_reviewer`, `security` dedicado e `devops` (hotfix pontual de backend/LLM sem novo escopo de produto, UI, DDL, PII ou mudança de auth) · Correções: suporte a Vertex AI via ADC/Metadata Server quando `GEMINI_API_KEY` está ausente (padrão Cloud Run), `thinkingConfig: {"thinkingLevel": "LOW"}`, `MAX_BATCH_ENTRIES = 30`, `LLM_MAX_OUTPUT_TOKENS = 8192`, `LLM_TIMEOUT_SECONDS = 60.0`, fallback automático `gemini-4-hydrogen` → `gemini-3.8-flash` e fallback `FINANCE_GCS_BUCKET` → `DASHBOARD_GCS_BUCKET` em `FinanceMappingStore` · Validação: 24/24 pytest em `tests/finance/`.

- **Revisão Automática por IA ao Abrir o Financeiro (Evolução P-153 — Full-Stack FinOps):** ✅ Concluída em 2026-12-17 · Regra `P-153` atualizada em `.agents/docs/business_rules/financeiro.md` · Backend: cache persistente de sugestões por fingerprint sanitizado `(chave, descricao_sanitizada, tipo_movimento)` em GCS/local (`finance/finance_ai_suggestions_cache.json`) com `asyncio.Lock` anti-race-condition, zero chamadas à LLM quando nada mudou e limpeza automática ao aprovar · Frontend: disparo automático em segundo plano no `ngOnInit`, remoção do botão manual "Classificar pendentes com IA", guarda de cobertura por fingerprint e poda de chaves já resolvidas · Validação: 27/27 pytest + 3/3 Karma + `ng build` limpo · `reviewer`: APROVADO COM RESSALVAS (3 pontos de polish aplicados).

**Último ID de regra alocado:** `P-209` (`P-200..P-209` sessão do hub, ADR-012; `P-174..P-199` reservados para o Dashboard de Vendas)
**Anterior:** `P-173` (`P-166..P-173` para F1 Sazonalidade v2; `P-150..P-165` reservados para Financeiro)
- `P-150..P-165`: Financeiro (`business_rules/financeiro.md`, ADR-009)
- `P-058..P-071` e `P-094`: F4 Cross-sell
- `P-072..P-093`: Tendência de vendas (`sales_trend`)
- `P-095..P-105`: F5 Elasticidade-preço (`ELA-XXX`)
- `P-106..P-116`: F1 Sazonalidade por produto (`SEA-XXX`)
- `P-117..P-127`: F3 Churn de clientes (`CHU-XXX`)
- `P-128..P-138`: F6 Canibalização e substituição (`CAN-XXX`)
- `P-139..P-149`: F2 Viabilidade de produto novo (`NEW-XXX`)

---

## 1. Matriz de Agentes Acionados vs Bypasses Homologados por Fase

| Fase | analyst | architect | designer | dba | ai_specialist | privacy_officer | tester | developer | reviewer | ux_reviewer |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **F5 Elasticidade** | ✅ | ✅ | ✅ | ⏭️ Bypass (1) | ⏭️ Bypass (2) | ✅ Obrigatório (3) | ✅ | ✅ | ✅ | ✅ |
| **F1 Sazonalidade** | ✅ | ✅ | ✅ | ⏭️ Bypass (1) | ⏭️ Bypass (4) | ⏭️ Bypass (5) | ✅ | ✅ | ✅ | ✅ |
| **F3 Churn** | ✅ | ✅ | ✅ | ⏭️ Bypass (1) | ⏭️ Bypass (6) | ✅ Obrigatório (3) | ✅ | ✅ | ✅ | ✅ |
| **F6 Canibalização** | ✅ | ✅ | ✅ | ⏭️ Bypass (1) | ✅ Modelagem DiD | ⏭️ Bypass c/ Parecer (7) | ⏸️ Pausado (8) | ⏸️ Pausado (8) | ⏸️ Pausado (8) | ⏸️ Pausado (8) |
| **F2 Produto Novo** | ✅ | ✅ | ✅ | ⏭️ Bypass (1) | ✅ Modelagem P25 | ⏭️ Bypass c/ Parecer (5) | ⏸️ Pausado (8) | ⏸️ Pausado (8) | ⏸️ Pausado (8) | ⏸️ Pausado (8) |

**Justificativas dos Bypasses:**
1. **`dba` em todas as fases:** Consultas de leitura sobre tabelas/views existentes (`Externo01.Vendas`, etc.), com agregação estrita no SQL Server. Nenhuma criação de tabela, migration ou alteração DDL.
2. **`ai_specialist` em F5:** O modelo econométrico log-log e shrinkage bayesiano é formulado de forma analítica e determinística reaproveitando `elasticity_model.py`, sem redes neurais nem treinamento iterativo pesado.
3. **`privacy_officer` obrigatório em F5 e F3:** Operam sobre `Cod Cliente` (PF/PJ). Exigiram análise de minimização, anti-overfetching, ausência de PII em logs de nuvem e aprovação com poder de veto.
4. **`ai_specialist` em F1:** Algoritmo determinístico ano a ano com detrending linear e razão de médias, sem necessidade de LLM ou bibliotecas como `statsmodels`.
5. **`privacy_officer` em F1 e F2:** Ambas as features operam estritamente sobre produtos (SKUs reais ou atributos conceituais hipotéticos), sem envolver dados de clientes.
6. **`ai_specialist` em F3:** O Score de Prioridade de Retenção é determinístico ($\text{faturamentoMedioMensal} \times \text{fatorTempo}$), mitigando churn sem dependência de modelos de caixa-preta.
7. **`privacy_officer` em F6:** Parecer formal de bypass emitido: uso efêmero de códigos de clientes para cômputo de Jaccard de compradores em memória, sem exposição externa em APIs nem logs.
8. **Etapas 3 e 4 pausadas em F6 e F2:** Conforme plano mestre (§1.2 e PASSO 2), paradas no Checkpoint da Etapa 2 para aguardar o merge e disponibilização das funções de domínio de F5 (elasticidade) e F1 (sazonalidade).

---

## 2. Consolidação dos Estados Locais (Mesclagem dos `STATE_<Feature>.md`)

### F5 — Elasticidade-Preço (`STATE_Elasticidade.md`)
- **Regras:** `P-095` a `P-105` | **ADR:** `ADR-004-elasticidade-preco.md` | **Contrato:** `analytics-elasticidade.md`
- **Resultados TDD:** 14/14 testes pytest (elasticidade sintética de -2.0 recuperada na tolerância; monotonicidade do shrinkage bayesiano comprovada; devoluções abatidas; simulação de volume/receita/margem validada).
- **Frontend:** Aba Elasticidade Angular com 99/99 specs Karma aprovados e build de produção limpo.
- **Commits atômicos na branch:** `fa33893`, `f3a629a`, `c58f1e9`, `7656364`, `088a3bf`.

### F1 — Sazonalidade por Produto (`STATE_Sazonalidade.md`)
- **Regras:** `P-106` a `P-116` | **ADR:** `ADR-005-sazonalidade-produto.md` | **Contrato:** `analytics-sazonalidade.md`
- **Resultados TDD:** 17/17 testes pytest (série de 23m com pico em março recuperado com 1.40x, força FORTE e confiança ALTA; série plana força ~0; <18m INSUFICIENTE; pico em dezembro com confiança BAIXA).
- **Interface Exportada:** `get_seasonality_index(...)` exposta no domínio para consumo por F6 e F2.
- **Frontend:** Aba Sazonalidade Angular com 100/100 specs Karma aprovados e chunk de 7.75 kB.
- **Commits atômicos na branch:** `4 commits atômicos` cobrindo especificação, arquitetura, testes e código.

### F3 — Churn de Clientes (`STATE_Churn.md`)
- **Regras:** `P-117` a `P-127` | **ADR:** `ADR-006-churn-clientes.md` | **Contrato:** `analytics-churn.md`
- **Resultados TDD:** 17/17 testes pytest (critério quantitativo P-127 comprovado: ordenação por score captura significativamente mais receita em risco que ordenação por dias parados; cliente R$ 50k a 70d > cliente R$ 2k a 120d; gap típico protege compras bimestrais/trimestrais; inativos >180d segregados).
- **Frontend:** Aba Churn com drawer de detalhes, exportação CSV, 4/4 specs Karma e chunk de 31 kB.
- **Commits atômicos na branch:** `5 commits atômicos` cobrindo especificação, arquitetura, testes, código e UI.

### F6 — Canibalização e Substituição (`STATE_Canibalizacao.md`)
- **Regras:** `P-128` a `P-138` | **ADR:** `ADR-007-canibalizacao.md` | **Contrato:** `analytics-canibalizacao.md`
- **Status:** Checkpoint da Etapa 2 Concluído com sucesso.
- **Modelagem:** Diferença em Diferenças (DiD) com grupo de controle categorial do mesmo `Tipo`, correção FDR Benjamini-Hochberg ($\le 0.05$) e interface `CrossElasticityProvider` estruturada para receber a elasticidade de F5.
- **Commits atômicos na branch:** `a8646f7`, `9177f65`.

### F2 — Viabilidade de Produto Novo (`STATE_ProdutoNovo.md`)
- **Regras:** `P-139` a `P-149` | **ADR:** `ADR-008-produto-novo.md` | **Contrato:** `analytics-produto-novo.md`
- **Status:** Checkpoint da Etapa 2 Concluído com sucesso.
- **Modelagem:** Entrada por atributos (sem SKU, D2), corte de lançamentos reais $\ge 2025-04-01$ com $\ge 3$ meses de histórico, busca de similares multicritério (Tipo, Fornecedor, Preço log, TF-IDF), projeção P25 com haircut de 0.70 ($83,1\%$ de taxa conservadora no backtest) e porta `SeasonalityProvider` para consumir F1.
- **Commits atômicos na branch:** `e5ef0c5`, `57e4f24`.

---

## 3. Próximos Passos
1. Aguardar autorização expressa do usuário para a **Onda 1 de Merge** (Fases F5, F1 e F3 em `main`).
2. Resolver sobreposições nos arquivos compartilhados durante o merge da Onda 1.
3. Atualizar as branches de F6 e F2 com a nova `main` rebaseada/mergeada.
4. Apresentar decisões do Checkpoint da Etapa 2 de F6 e F2 para autorização do avanço à Etapa 3.
## Log
- **2026-11-23 — F7 planejada (Orquestrador).** Triagem: Categoria A, T1 full-stack com LLM. Acionar: `analyst` (Etapa 1), `architect` + `ai_specialist` + `designer` + `privacy_officer` leve (Etapa 2), `tester`/`developer`/`ai_specialist` (Etapa 3), `reviewer` + `security` + `ux_reviewer` (Etapa 4), `devops` (Etapa 5). Dispensados: `product_owner` (escopo já fatiado no plano) e `dba` (ERP só leitura; cache de diagnósticos em GCS, sem migration). Dependências: F6 canibalização v2 e F2 produto novo ainda em worktrees; Fase 7.1 desenhada para rodar sem elas (portas "não avaliado").
- **2026-11-24 — F7 plano v2.** F6 Canibalização entrou em produção (#13) com Índice de Afinidade Semântica (`product_affinity`), também adotado pelo F2 Produto Novo (worktree). Plano revisado: afinidade como fonte única de "produto semelhante"; migração da F6 recalculada nas janelas da Tendência e separada por `sameSupplier`; lançamento afim sem depender do F2; diagnóstico mercado × concorrência pelo grupo afim. Pendências novas: merge de `origin/main` na worktree, doc do índice ausente nas regras/ADR-007, índice salvo em disco efêmero do Cloud Run (Q-8).
- **2026-11-24 — F7 orquestração do LLM.** Avaliadas as skills `langchain-expert` e `langgraph-expert`: decisão de **não usar** LangChain nem LangGraph. SDK oficial `google-genai` atrás da interface `LlmClient`, fluxo linear em Python (1 chamada por diagnóstico, 1 retry, escalonamento Neon, fallback). Gatilhos para revisitar registrados no §3.10 do plano (investigação agêntica multi-rodada, chat sobre o diagnóstico, segundo agente).
- **2026-11-24 — Q-1 decidida pelo usuário.** A análise de IA só é gerada ao apertar o botão "Gerar análise com IA" (sem lote noturno, sem chamada em GET ou carga de página). Plano §3.7 e §3.9 atualizados.
- **2026-11-24 — F7 Etapa 1 (`analyst`).** Regras P-150..P-187 e TIA-001..005 em `business_rules/analytics-tendencia-ia.md`; P-129/P-130 da canibalização corrigidas para a migração por afinidade (sub-regras P-130.3a, P-130.4..12); glossário seção 6. Achados: Tendência usa `comparisonMode` point/average (migração precisa de consulta com 4 datas); índice não é reconstruído no cold start. Detalhe em `STATE_TendenciaIA.md`.
- **2026-11-24 — F7 Etapa 2 (paralela).** `architect`: `adr/ADR-009-diagnostico-tendencia-ia.md`, `api_contracts/sales-trend-insights.md` 1.0.0, `tasks/analytics-tendencia-ia.md`, `comparisonMode` documentado no contrato da Tendência; memória estimada ≤ 130 MB de pico (medição 7.1-M bloqueia deploy). `ai_specialist`: `architecture/trend-insights-llm.md` (Gemini 4 confirmado na doc oficial: Hydrogen US$ 1,50/7,50, Neon US$ 3,00/15,00 por 1M; busca US$ 14/1.000 após 5.000 grátis; busca + JSON Schema juntos em Preview; ~US$ 0,10 por diagnóstico ≈ 300/mês). `designer`: `design/plans/analytics-tendencia-ia.md`. `privacy_officer`: `privacy/analytics-tendencia-ia.md`, APROVADO COM CONDIÇÕES (LGPD-TIA-01..14), sem RIPD. Pulados: `product_owner` e `dba` (justificados no plano). Estados isolados: `STATE_TendenciaIA.md`, `STATE_Arquitetura_TendenciaIA.md`, `STATE_IA_TendenciaIA.md`, `STATE_Design_TendenciaIA.md`, `STATE_Privacidade_TendenciaIA.md`.
- **2026-11-24 — Achado fora do escopo (segurança).** `.github/workflows/deploy-cloud-run.yml` usa um valor padrão literal para `AUTH_PASSWORD` quando o secret falta, e passa senhas por `--set-env-vars`. Repositório é público.
- **2026-11-24 — F7 decisões de custo (usuário).** Sempre Gemini 4 Hydrogen (Neon removido); Gemini 3.8 Flash como fallback; meta de gasto ≤ US$ 2/mês com a IA; usuário liberou execução ("pode executar") após complementar o plano. CP-9 = Vertex AI e CP-10 = "IA sem números no texto" adotados pela recomendação. Acionados: `ai_specialist` (custo/cache/prompts) → `analyst` (regras) → `architect` (ADR/contrato) → Etapa 3 (`tester` antes de `developer`).
- **2026-11-25 — F7 Etapas 3 a 5.** Hydrogen único, Flash fallback, teto US$ 2/mês (~96 gerações/mês com Vertex regional +10%). Backend `trend_insights` + frontend painel "Por que?"; auditorias reviewer/security/UX/privacidade aprovadas com ressalvas; corrigidas. Dívida: refatoração de parâmetros, 5 testes de Churn, nits de UX. devops entregou scripts em `infra/trend-insights/` (nada executado). F-01 (senha padrão no workflow) segue em aberto.
