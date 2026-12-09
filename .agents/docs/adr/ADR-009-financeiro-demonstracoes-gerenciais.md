# ADR-009 — Aba Financeiro: Demonstrações Gerenciais (BP, DFC, DRE)

| Campo | Valor |
| :--- | :--- |
| **Status** | Aprovado no Checkpoint (aguardando Spike F0 para validar H1..H6) |
| **Data** | 2026-11-25 (atualizado em 2026-12-09 após /grill-me) |
| **Feature** | `financeiro` · Regras `P-150..P-165` · Tarefas `.agents/docs/tasks/financeiro.md` |
| **Skill de base** | `tech-finance-expert` (DRE §1.1, DFC §1.2, Ciclo Financeiro/NCG §2) · Padrão LLM de `ADR-010` (`DA-04`/`DA-05`) |

---

## 1. Contexto

A aplicação é analítica e **somente leitura** sobre o ERP Atrio (SQL Server 2008 R2). O mapeamento da documentação de banco (`.agents/docs/db/`) mostra:

- **Não existe razão contábil nem plano de contas.** Só há códigos soltos (`Historico.CodContabil_hist`, `CCusto.CodContabil_ccus`; 140 e 43 linhas) e os subsidiários operacionais.
- Os dados financeiros estão em: `ContasReceber` (≈707 mil), `ContasPagar` (≈44 mil), `MovimentoContasReceber` (≈1,5 mi), `MovimentoContasPagar` (≈68 mil), `MovimentoConta` (≈91 mil, movimento bancário), `Contas` (7 contas bancárias), `Historico`, `CCusto`, `Produtos`/`InformacoesProdutos` (custo), `Balanco` (contagem de estoque com `Custo_pro`) e `Externo01.Vendas` (faturamento).
- Vários campos monetários são `real` (32 bits). Somar em ponto flutuante gera diferença de centavos.
- A autenticação atual é um único HTTP Basic compartilhado (`src/core/auth.py`). Todo usuário do app hoje vê tudo.

## 2. Decisões

| # | Decisão | Alternativa descartada |
| :-: | :--- | :--- |
| D1 | As três demonstrações são **gerenciais**, nunca contábeis. Rótulo fixo "Gerencial — não contábil" em telas e exportações. | Simular escrituração contábil completa: exigiria dados que o ERP não expõe. |
| D2 | **Sem DDL no ERP.** O de-para base (`Historico`/`CCusto` → linha da demonstração) fica em `config/finance_mapping.yaml` (Git), mesclado com um overlay de aprovações persistido em **GCS (Cloud Storage)** para aprovar classificações direto na tela sem deploy. | Tabela nova no ERP (viola acesso somente leitura) ou exigir PR/deploy para cada aprovação. |
| D3 | Cálculo monetário em **`Decimal`**, com agregação no SQL via `CAST` para `DECIMAL(18,2)`. Tolerância de reconciliação explícita e configurável. | `float` em Python: erro acumulado em milhares de títulos. |
| D4 | O Balanço traz o **Patrimônio Líquido gerencial como resíduo** (Ativo − Passivo), rotulado como resíduo. Imobilizado, empréstimos e capital ficam **"não disponível" no MVP** (100% foco nos dados automáticos do ERP). Histórico de Balanço: posição atual no MVP + snapshot mensal gravado em GCS (só reconstruir passado se F0 provar fechamento). | Esconder a diferença num "ajuste" ou criar CRUD manual de saldos no MVP. |
| D5 | Fluxo de caixa realizado pelo **método direto** (movimento bancário + liquidações). A reconciliação com o **método indireto** (EBITDA ± ΔNCG) aparece como controle, e a diferença é sempre exibida. | Só método indireto: depende da qualidade da DRE, que é a parte mais frágil. |
| D6 | Módulo novo `src/modules/finance/` (camadas `api/domain/repository/service`, como `sales_trend`). Frontend `features/finance/` com rota lazy `financeiro` e três abas. Contratos REST com envelope `data`/`meta`. | Misturar com `analytics`: domínio e público diferentes. |
| D7 | Resposta **agregada**. Sem CPF/CNPJ, sem código de cliente na API do MVP. Detalhe por cliente ou fornecedor só em fase posterior, com parecer do `privacy_officer`. | Drill-down no MVP: exige RIPD e controle de acesso. |
| D8 | **Perímetro único de acesso (Dashboard = Financeiro) + hardening global:** quem já acessa o dashboard acessa o Financeiro; não haverá credencial separada por aba. Em contrapartida, a Etapa 4 (`security`) revisará e endurecerá a autenticação global (`src/core/auth.py` — ex.: rate limiting / proteção contra brute-force ou Cloud IAP) para proteger todo o sistema contra vazamento/invasão. | Criar segunda senha só para o Financeiro ou deixar auth global sem auditoria de brute-force. |
| D9 | **Classificação assistida por LLM (`gemini-4-hydrogen`) sob demanda nas 3 demonstrações:** entradas do Fluxo de Caixa, DRE e Balanço sem classificação no ERP nem regra no de-para são classificadas **sob demanda** (botão *"Classificar pendentes com IA"* — zero custo automático ao abrir a tela), em **batch por chave única** (`Historico`, `CCusto`, tipo/natureza) via `httpx.AsyncClient` (`gemini-4-hydrogen`, `temperature=0.0`, sem `google_search`, saída estruturada Pydantic v2, padrão `ADR-010 DA-04/DA-05`). Sugestões passam por **revisão humana** antes de consolidar no overlay GCS (D2); baixa confiança ou falha da API mantém o item em *"Não classificado"*. | Classificar linha a linha, acionar IA automaticamente a cada abertura de tela ou consolidar sem revisão humana. |

## 3. Consequências e riscos

- **Qualidade depende do de-para (D2) e da curadoria da IA (D9):** o de-para determinístico em YAML tem precedência absoluta. O `gemini-4-hydrogen` atua apenas sobre combinações não mapeadas (universo reduzido: ~140 `Historico` × ~43 `CCusto`), com cache em memória e sem enviar PII (allowlist estrita + encapsulamento `<erp_entry_data>` anti-prompt-injection). Itens de baixa confiança ou erro do provedor caem em *"Não classificado"* (alerta se > 2%).
- **Custo da mercadoria (CMV):** o custo médio no ERP é o atual, não o da época da venda. O método do CMV (custo médio atual × quantidade, ou custo da movimentação) precisa ser validado no spike F0. O erro do método fica visível como premissa na tela.
- **Balanço em data passada** exige reconstruir saldos por movimentos. Se a reconstrução não fechar, o fallback é snapshot mensal gravado (GCS), valendo só do go-live em diante.
- **Acesso:** dado financeiro com credencial única compartilhada é risco de segurança. Precisa de decisão (ver tarefas §8) e aciona o `security` na Etapa 4.
- **Regime tributário** (Simples, Presumido ou Real) define IRPJ/CSLL e a dedução de impostos sobre vendas. Sem essa informação, a linha de imposto sobre o lucro sai como estimativa rotulada.
- **Alucinação ou vazamento em texto livre do ERP (D9):** descrições de `Historico`/`CCusto` podem conter texto livre com nomes/CNPJs. O sanitizador remove padrões de CPF/CNPJ/e-mail/telefone antes do envio ao LLM, aplica `temperature=0.0` e exige schema Pydantic fechado apenas para as contas/linhas válidas do plano gerencial.
