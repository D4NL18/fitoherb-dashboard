# STATE — Esteira Consolidada (Orquestrador Integrador)

**Status das Features em Paralelo (Atualizado 2026-11-13 após Auditoria & Otimização UI/UX):**
- **F5 Elasticidade:** Concluída até Etapa 4 + Revisão UI/UX (`02011f6` · 14/14 pytest, 128/128 karma, `ng build` OK) · Branch `feature/analytics-elasticidade`
- **F1 Sazonalidade:** Concluída até Etapa 4 + Revisão UI/UX (`7c45cbf` · 17/17 pytest, 112/112 karma, `ng build` OK) · Branch `feature/analytics-sazonalidade`
- **F3 Churn:** Concluída até Etapa 4 + Revisão UI/UX (`df5853f` · 17/17 pytest, 112/112 karma, `ng build` OK) · Branch `feature/analytics-churn`
- **F6 Canibalização:** Checkpoint da Etapa 2 + Revisão Design Plan Papel & Tinta (`6082025` · Pausada para Etapa 3 aguardando F5) · Branch `feature/analytics-canibalizacao`
- **F2 Produto Novo:** Checkpoint da Etapa 2 + Revisão Design Plan Papel & Tinta (`e987be3` · Pausada para Etapa 3 aguardando F1) · Branch `feature/analytics-produto-novo`
- **Tendência de Vendas (`sales-trend`):** Revisão UI/UX concluída (`fe68131` · 56/56 pytest na feature, 160/160 karma; `ng build` pendente pós-remoção externa da worktree) · Branch `feature/sales-trend`

- **F1 Sazonalidade v2 (Relativa + Fix UI + IA Sob Demanda):** Concluída até Etapa 4 Quality Gate 360 em 2026-12-08 (`P-166..P-173`, `ADR-010`, Contrato v2.0, Design Plan v2 · 102/102 pytest + 195 regressão + 31/31 Karma + `ng build` OK · `reviewer`, `ux_reviewer` e `security` APROVADOS) · Agentes: `analyst`, `architect`, `ai_specialist`, `designer`, `backend_engineer`, `frontend_engineer`, `reviewer`, `ux_reviewer`, `security` (Bypass: `dba` sem DDL, `privacy_officer` dedicado sem PII — allowlist estrita Zero PII no LLM)
- **Financeiro (BP, DFC, DRE gerenciais + IA `gemini-4-hydrogen`):** Concluída até Etapa 4 Quality Gate 360 em 2026-12-09 (`P-150..P-165`, `ADR-009`, Contrato `finance.md`, Design Plan `financeiro.md`, Privacidade `financeiro.md` · 21/21 pytest incluindo auth hardening 429 + 2/2 Karma + `ng build` OK · chunk lazy 29,20 kB) · `STATE_Financeiro.md`

- **Dashboard de Vendas (tela inicial):** ⏸️ Checkpoint da Etapa 2 em 2026-12-09 (`P-174..P-193`, `ADR-011`, contrato `dashboard-vendas.md`, Design Plan, parecer LGPD) · Agentes: PO/analista, arquiteto e designer consolidados pelo orquestrador; `privacy_officer` parecer prévio (Bypass: `dba` sem DDL, `ai_specialist` sem IA, `security` dedicado sem mudança de auth) · `STATE_Dashboard.md`

**Último ID de regra alocado:** `P-193` (`P-174..P-199` reservados para o Dashboard de Vendas)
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
