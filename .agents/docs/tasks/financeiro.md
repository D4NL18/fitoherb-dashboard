# Tarefa — Aba Financeiro: Fluxo de Caixa, DRE e Balanço Patrimonial (gerenciais)

| Campo | Valor |
| :--- | :--- |
| **ID** | `P-150..P-165` |
| **Branch sugerida** | `feature/financeiro` |
| **Módulo** | Backend `src/modules/finance/` · Frontend `frontend/src/app/features/finance/` (rota `financeiro`) |
| **Regras** | `.agents/docs/business_rules/financeiro.md` |
| **ADR** | `.agents/docs/adr/ADR-009-financeiro-demonstracoes-gerenciais.md` |
| **Base técnica** | skill `tech-finance-expert` |
| **Etapa** | Checkpoint concluído (`/grill-me` em 2026-12-09). Próximo: Spike F0, depois Contrato REST + Design Plan |
| **Data** | 2026-11-25 (atualizado em 2026-12-09) |

---

## 1. Problema e objetivo

A Fitoherb acompanha vendas, estoque e preço no app, mas não enxerga **caixa, resultado e posição patrimonial** no mesmo lugar. Sem isso, não há resposta rápida a: "o caixa fecha nas próximas 13 semanas?", "qual a margem real do mês?", "quanto capital está preso em estoque e recebíveis?".

**Objetivo:** nova aba **Financeiro** com três demonstrações gerenciais (Fluxo de Caixa, DRE, Balanço) e indicadores de capital de giro, calculadas só com dados que o ERP já tem, com **controles de reconciliação** que mostram quando os números não fecham.

## 2. Triagem (Orquestrador)

**Tipo:** T1, nova feature full-stack. **Categoria:** A, com método financeiro da skill `tech-finance-expert`.

| Agente | Decisão | Motivo |
| :--- | :---: | :--- |
| `product_owner`, `analyst` | ✅ | Escopo novo. Este planejamento cobre a Etapa 1 (US abaixo e `P-150..P-165`) |
| `architect` | ✅ | Contratos REST, módulo, ADR-009 |
| `designer` | ✅ | Três telas novas, Design Plan em `.agents/docs/design/plans/financeiro.md` |
| `dba` | ⏭️ Bypass | Somente leitura, sem DDL. O de-para fica em arquivo versionado (D2) |
| `ai_specialist` | ✅ | Classificação assistida via `gemini-4-hydrogen` (D9) para entradas sem classificação no ERP (Balanço, DRE e DFC), com batching, prompt anti-injection e saída estruturada |
| `privacy_officer` | ✅ | Revisão da allowlist zero-PII e sanitização de textos do ERP enviados ao `gemini-4-hydrogen` (P-165); reacionar para RIPD completo se houver drill-down nominal |
| `security` | ✅ | Dados financeiros sob credencial Basic única (D8) |
| `tester`, `developer`, `reviewer`, `ux_reviewer` | ✅ | Etapas 3 e 4 |
| `devops` | ✅ | Release |
| `finance_advisor` (aux.) | 🔁 Sob demanda | Validar premissas de PDD, regime tributário e método de CMV |

## 3. Mapa de dados: demonstração × fonte do ERP

| Demonstração | Fontes principais | Situação |
| :--- | :--- | :--- |
| **Fluxo de Caixa realizado** | `MovimentoConta`, `Contas`, `MovimentoContasReceber`, `MovimentoContasPagar`, `Historico` | ✅ Dados existem. Falta validar sinais e classificação (H5) |
| **Fluxo de Caixa projetado** | `ContasReceber.Saldo_Trc/Vencimento_Trc`, `ContasPagar.Saldo_tpg/Vencimento_tpg` | ✅ O mais confiável. Maior valor imediato |
| **DRE** | `Externo01.Vendas`, `Produtos.CustoMedio_Pro`/`Movimentacao`, `ContasPagar`, `CCusto`, módulo fiscal | ⚠️ Receita ok. **CMV e impostos dependem de H2/H3**. Despesas dependem do de-para |
| **Balanço** | Caixa, receber, pagar, estoque (`Balanco`/`Produtos`), fiscal | ⚠️ Faltam imobilizado, empréstimos e capital (entrada manual). PL é resíduo |
| **Capital de giro** | DRE + Balanço | Derivado: sai depois das duas |

## 4. Arquitetura proposta

**Backend** (`src/modules/finance/`, mesmo layout de `sales_trend`):
- `domain/` funções puras e testáveis, tudo em `Decimal`: `income_statement.py`, `cash_flow.py`, `balance_sheet.py`, `working_capital.py`, `account_mapping.py`, `reconciliation.py`.
- `repository/` consultas SQL agregadas (`CAST` para `DECIMAL(18,2)`), sem trazer linhas brutas.
- `service/` orquestra, aplica o de-para determinístico, aciona o classificador LLM (`classification_ai_client.py` via `httpx.AsyncClient` + `gemini-4-hydrogen`, padrão `ADR-010 DA-04`) em batch para chaves sem classificação e mantém cache por período fechado e por chave classificada.
- `api/` rotas e schemas, envelope `data`/`meta`, validação Pydantic de todo `query param`.
- `config/finance_mapping.yaml` (de-para determinístico) e `config/finance_manual_balances.yaml` (imobilizado, empréstimos, capital).

**Endpoints** (`/api/v1/finance/...`, contrato em `.agents/docs/api_contracts/finance.md`):

| Rota | Entrega |
| :--- | :--- |
| `GET /cash-flow?from&to&company` | DFC direta mensal + controle de saldo |
| `GET /cash-flow/projection?weeks&scenario` | Projeção 13 semanas, cenários nominal e conservador |
| `GET /income-statement?from&to&company` | DRE mensal + margens |
| `GET /balance-sheet?date&company` | Balanço na data + resíduo de PL (com marcação de itens classificados por IA) |
| `GET /working-capital?date` | PMR, PMP, PME, ciclo e NCG |
| `GET /reconciliation?from&to` | Resultado dos controles (P-159, P-161, P-153) e lista de itens classificados por IA pendentes de revisão |
| `POST /classifications/suggest` | Aciona **sob demanda** classificação em batch via `gemini-4-hydrogen` para entradas sem classificação no ERP (Caixa, DRE e Balanço) |
| `POST /classifications/approve` | Persiste no overlay **GCS** (mesclado ao `finance_mapping.yaml`) as classificações revisadas e aprovadas pelo usuário |

**Frontend** (`features/finance/`): rota lazy `financeiro` com abas **Fluxo de Caixa · DRE · Balanço** e faixa de KPIs (caixa atual, saldo mínimo projetado, margem bruta, EBITDA, ciclo financeiro). Estados de carregamento, vazio e erro; selo "Gerencial — não contábil"; painel "Premissas e controles" sempre visível.

## 5. Backlog em fases

**Ordem recomendada:** Caixa → DRE → Balanço. O caixa tem os dados mais limpos e responde à pergunta de maior risco. A DRE depende de CMV e de-para. O Balanço depende dos dois e tem mais lacunas.

### F0 — Spike de dados e validação (bloqueia as demais) · `analyst` + `developer`
- [ ] **US-F0.1** Rodar consultas de descoberta (skill `banco`, somente leitura): quantas empresas (H1), sinais de `Valor_MCnt` e `tipo_hist` (H5), os 140 `Historico` e 43 `CCusto` com valores movimentados.
- [ ] **US-F0.2** Fechar com finanças o de-para inicial, o método de CMV (H3), a origem dos impostos (H2), o regime tributário (H4) e as faixas de PDD.
- [ ] **US-F0.3** Conferir contra um número conhecido: saldo bancário de uma data e faturamento de um mês fechado. **Critério:** diferença ≤ tolerância P-152.
- **Saída:** `P-150..P-165` promovidas de rascunho a regras aprovadas, hipóteses H1–H6 fechadas.

### F1 — Fluxo de Caixa (realizado + projetado) · [PARALLEL] backend/frontend após contrato
- [ ] **US-F1.1** DFC direta mensal com controle de saldo (P-159).
- [ ] **US-F1.2** Projeção de 13 semanas, nominal e conservador (P-160).
- [ ] **US-F1.3** Tela Fluxo de Caixa com alertas de semana negativa.

### F2 — DRE gerencial
- [ ] **US-F2.1** Cascata completa mensal e margens (P-154..P-158).
- [ ] **US-F2.2** Painel "Não classificado" e alerta de 2% (P-153).
- [ ] **US-F2.3** Reconciliação DFC × DRE (P-161).
- [ ] **US-F2.4** Tela DRE com comparativo mês contra mês anterior e contra o mesmo mês do ano anterior.

### F3 — Balanço e capital de giro
- [ ] **US-F3.1** Balanço na data, com PDD e PL como resíduo (P-162, P-163).
- [ ] **US-F3.1b** Classificador assistido por LLM (`gemini-4-hydrogen`, ADR-009 D9) em batch para entradas do Balanço (e DRE/DFC) sem classificação no ERP/YAML, com sanitização zero-PII, selo *"Classificado por IA"* e fallback seguro para *"Não classificado"*.
- [ ] **US-F3.2** Indicadores de capital de giro (P-164).
- [ ] **US-F3.3** Tela Balanço + KPIs + revisão de classificações sugeridas pela IA; arquivo de saldos manuais.
- [ ] **US-F3.4** Decisão sobre histórico: reconstrução por movimentos ou snapshot mensal (ADR-009 §3).

### F4 — Evoluções (fora do MVP)
Exportação CSV/PDF, drill-down nominal (com `privacy_officer`), cenários otimista/conservador editáveis, unit economics (LTV/CAC com o módulo de churn), previsão de recebimento por ML.

## 6. Quality gates financeiros (Definition of Done)

Vêm dos *Quality Gates* da skill `tech-finance-expert`:
- [ ] Saldo final do DFC = soma dos saldos bancários (± tolerância).
- [ ] FCO direto reconcilia com EBITDA ± ΔNCG, com diferença exibida (P-161).
- [ ] Balanço fecha (`Ativo = Passivo + PL`) e o resíduo de PL está rotulado.
- [ ] "Não classificado" ≤ 2% ou alerta visível.
- [ ] Capex versus Opex classificados de forma explícita no de-para, com efeito no EBITDA mostrado.
- [ ] Nenhum `float` em cálculo monetário; testes com casos de centavos e arredondamento.
- [ ] Nenhuma PII em resposta, log ou payload enviado ao `gemini-4-hydrogen`; testes de contrato cobrindo o envelope `data`/`meta` e mock de `httpx.MockTransport` para sucesso, baixa confiança e fallback em indisponibilidade do LLM.
- [ ] Specs Karma das três abas, `ng build` limpo, `pytest` do módulo verde.

## 7. Estratégia de testes (TDD)

- **Domínio puro** com séries sintéticas: mês com resultado conhecido, devoluções, título com baixa parcial, soma de `real` que diverge em `float`.
- **Reconciliação** como teste de propriedade: para qualquer conjunto de lançamentos, `saldo inicial + Σ movimentos = saldo final`.
- **Contrato** da API e snapshot dos schemas. **Repository** com fixtures, sem banco real.
- **Golden test** contra os números conferidos na F0.3.

## 8. Decisões fechadas no Checkpoint (`/grill-me` · 2026-12-09)

1. ✅ **Escopo e ordem:** 100% gerencial (não contábil), ordem **Caixa → DRE → Balanço**.
2. ✅ **Controle de acesso (D8):** perímetro único (quem acessa o dashboard acessa o Financeiro), acompanhado de **auditoria e hardening da autenticação global** na Etapa 4 (`security`: rate limiting / proteção contra brute-force ou Cloud IAP).
3. ✅ **Classificação via `gemini-4-hydrogen` (D9):** abrangência unificada nas **3 demonstrações**, acionamento **sob demanda** por botão com **revisão humana obrigatória** antes de consolidar.
4. ✅ **Persistência das aprovações (D2):** overlay JSON/YAML salvo em **bucket GCS**, mesclado sobre o `config/finance_mapping.yaml` base do Git (aprovação direto na tela, sem deploy).
5. ✅ **Regime tributário (H2/H4):** configurável (`Simples` / `Presumido` / `Real`) e confirmado no Spike F0.
6. ✅ **Saldos fora do ERP (D4):** imobilizado, empréstimos e capital ficam **"não disponível" no MVP** (100% foco nos dados automáticos do ERP).
7. ✅ **Histórico do Balanço (`US-F3.4`):** posição atual no MVP + **snapshot mensal em GCS** daqui pra frente (só reconstruir passado se o Spike F0 provar fechamento).
8. ✅ **Validação F0 e PDD:** validado pelo próprio usuário no Spike F0, mantendo as faixas iniciais de PDD propostas (`1–30d: 1%`, `31–90d: 5%`, `91–180d: 30%`, `>180d: 100%`) configuráveis.

## 9. Riscos

| Risco | Impacto | Mitigação |
| :--- | :--- | :--- |
| CMV com custo atual distorce a margem de meses antigos | Margem bruta enganosa | Premissa visível; validar método na F0 (H3) |
| De-para incompleto | DRE e DFC com "Não classificado" alto | Alerta de 2% e revisão por finanças |
| Soma de `real` em ponto flutuante | Diferença de centavos nos controles | `CAST` para `DECIMAL` no SQL, `Decimal` no domínio, tolerância explícita |
| Balanço histórico não reconstruível | Só posição atual | Snapshot mensal em GCS (US-F3.4) |
| Exposição de dado financeiro | Vazamento interno | Decisão de acesso (§8.1), `security` na Etapa 4 |
| Consultas pesadas em `MovimentoContasReceber` (≈1,5 mi) | Lentidão no SQL Server 2008 R2 | Agregar no SQL, filtros por data (chave), cache por período fechado |
| Classificação incorreta ou vazamento de PII no fallback LLM (`gemini-4-hydrogen`) | Grupo errado no Balanço/DRE ou exposição de dados de terceiros | Classificar apenas chaves únicas sanitizadas (sem PII/valores nominais), `temperature=0.0`, schema fechado Pydantic, selo *"Classificado por IA"* para revisão humana e fallback para *"Não classificado"* |
