# Regras de Negócio — Aba Financeiro (BP, DFC, DRE) · `P-150` a `P-165`

> **Status:** APROVADO (Checkpoint `/grill-me` + Spike F0 concluídos em 2026-12-09). Hipóteses H1..H6 validadas no ERP Atrio.
> **Base técnica:** skill `tech-finance-expert` · **ADR:** `ADR-009-financeiro-demonstracoes-gerenciais.md` · **Contrato:** `.agents/docs/api_contracts/finance.md` · **Tarefas:** `.agents/docs/tasks/financeiro.md`

---

## Bloco A — Princípios

**P-150 · Natureza gerencial.** As demonstrações são gerenciais, derivadas do ERP em modo leitura. Não substituem escrituração, ECD nem balancete. Toda tela e exportação exibe "Gerencial — não contábil".

**P-151 · Período e empresa.** Granularidade mensal (mês-calendário), máximo de 24 meses por consulta. *Fato F0 (H1):* o ERP opera com **1 empresa (`Empresa = 1`)** em todas as tabelas (`Parametros`, `Contas`, `MovimentoConta`, `ContasReceber`, `ContasPagar`); não há necessidade de eliminação intercompany.

**P-152 · Convenção numérica.** Receitas e entradas positivas; custos, despesas e saídas negativos. Valores em R$ com `Decimal`, arredondamento `ROUND_HALF_UP` a 2 casas. Agregação no SQL com `CAST(... AS DECIMAL(18,2))`, porque os campos `real` do ERP são de 32 bits. Tolerância de reconciliação padrão: R$ 1,00 por controle, configurável.

**P-153 · De-para de classificação e revisão automática por IA (`gemini-4-hydrogen`).** A classificação segue duas camadas ordenadas, unificadas para **Fluxo de Caixa, DRE e Balanço**:
1. **Camada determinística (prioritária):** mapeamento `Historico`/`CCusto`/natureza → linha da demonstração, combinando `config/finance_mapping.json` (base no Git) + overlay de aprovações persistido no **GCS (Cloud Storage)** (ADR-009 D2).
2. **Camada assistida por LLM automática sob mudança (`gemini-4-hydrogen`, fallback `gemini-3.8-flash`, ADR-009 D9):** disparada **automaticamente ao abrir o Financeiro** em segundo plano (sem botão manual), mas **aciona a LLM estritamente quando houver chaves pendentes novas ou com descrição/tipo alterados**. Sugestões geradas ficam em cache persistente por fingerprint sanitizado `(chave, descricao_sanitizada, tipo_movimento)` (GCS/local), garantindo **zero chamadas e zero tokens** em reaberturas enquanto nada mudar ou quando não houver pendências. Agrupa entradas sem mapeamento por chave distinta (nunca título a título) e envia em lotes de até 30 chaves (`temperature=0.0`, `thinkingLevel=LOW`, saída JSON validada, lista fechada de grupos/linhas válidas). O retorno informa `linha_destino`, `confianca` (`ALTA` | `MEDIA` | `BAIXA`) e `justificativa`.
- **Revisão humana obrigatória:** sugestões são exibidas com selo **"Sugerido por IA (pendente de aprovação)"**; ao aprovar na tela, a regra é gravada no overlay GCS e passa a ser determinística (zero custo futuro).
- Itens não aprovados, com confiança `BAIXA`, ou em caso de indisponibilidade/timeout do LLM permanecem em **"Não classificado"** (nunca bloqueiam o cálculo). Se "Não classificado" passar de **2%** do total do período, a tela mostra alerta. *(2% é premissa proposta, a validar.)*

## Bloco B — DRE gerencial (competência)

**P-154 · Estrutura.** Segue a cascata da skill §1.1:
`Receita Bruta − Deduções = ROL` → `− CMV = Lucro Bruto` → `− Despesas operacionais = EBITDA` → `− D&A = EBIT` → `± Resultado financeiro = LAIR` → `− IRPJ/CSLL = Lucro Líquido`.
Margem Bruta = Lucro Bruto ÷ ROL. Margem EBITDA = EBITDA ÷ ROL.

**P-155 · Receita e deduções.** Receita Bruta = faturamento de venda (`Externo01.Vendas`, onde `[Operação] = 'VENDA'` é positivo e `[Operação] LIKE 'DEVOLU%'` já vem negativo — confirmado no F0). *Fato F0 (H2):* os impostos sobre vendas (`Icm_Mov`, `ValorPis_Mov`, `ValorCofins_Mov`, `IPI_Mov`) estão populados em `dbo.Movimentacao` (`Operacao_Mov = 1`, `Status_Mov = 0`); tabelas `CabCreditoFiscal`/`SaldoApuracao` estão vazias.

**P-156 · CMV.** *Fato F0 (H3):* `dbo.Movimentacao.CustoPro_Mov` está preenchido em >99% das movimentações de venda, permitindo apurar o **custo histórico na data da venda** (`Quantidade_Mov × CustoPro_Mov`), com fallback para `Produtos.CustoMedio_Pro` quando nulo/zero. O método adotado aparece visível nas premissas da tela.

**P-157 · Despesas operacionais.** Vêm de `ContasPagar` por competência (`MesAnoComp_Tpg`, fallback `Emissao_tpg`), excluindo compras de mercadoria para revenda (já refletidas no CMV — `CCusto = 1 ESTOQUE DE MERCADORIA`) e impostos sobre venda/lucro, classificadas pelo de-para (P-153) em Comerciais, Logísticas, Administrativas e Pessoal. Distribuidora: sem linha de P&D.

**P-158 · Abaixo do EBITDA.** D&A = 0 com nota "imobilizado não disponível no MVP" (D4). Resultado financeiro = juros e multas pagos/recebidos, descontos concedidos e tarifas bancárias. *Fato F0 (H4):* `ParametrosCusto` indica padrão de **Lucro Presumido** (PIS 0,65%, COFINS 3,0%, IRPJ 2,17%, CSLL 1,22%), adotado como default configurável (`presumido` | `real` | `simples`), rotulado como estimativa.

## Bloco C — Fluxo de Caixa (regime de caixa)

**P-159 · DFC direta realizada.** Entradas e saídas reais por data de movimento (`MovimentoConta`), agrupadas em FCO, FCI e FCF (skill §1.2). *Fato F0 (H5):* `Valor_MCnt` já traz o sinal pronto (`tipo_hist = 1` positivo/entrada, `tipo_hist = 0` negativo/saída) e `Contas` não possui coluna de saldo — o saldo bancário é a soma acumulada de `MovimentoConta`. Controle: `saldo inicial + variação = saldo final`, batendo com a soma acumulada por conta dentro da tolerância (P-152).

**P-160 · Fluxo de caixa projetado.** Títulos em aberto (`Saldo_Trc`, `Saldo_tpg`) por vencimento, em 13 semanas e meses seguintes. Dois cenários: **nominal** (vence e paga no dia) e **conservador** (aplica atraso médio e inadimplência históricos aos recebíveis). Destaca o saldo mínimo projetado e as semanas com saldo negativo.

**P-161 · Reconciliação indireta.** Para cada mês: `FCO direto` versus `EBITDA ± ΔNCG ± demais itens`. A diferença é exibida como "diferença de reconciliação", nunca absorvida.

## Bloco D — Balanço Patrimonial gerencial

**P-162 · Grupos e fontes.**

| Grupo | Fonte | Observação |
| :--- | :--- | :--- |
| Caixa e bancos | `MovimentoConta` por `Contas` | fato |
| Contas a receber | `ContasReceber` (`Saldo_Trc`) menos PDD | PDD pela regra P-163 |
| Estoques | quantidade × custo (`Balanco`/`Produtos`) | método igual ao P-156 |
| Tributos a recuperar | módulo fiscal (`CabCreditoFiscal`, `SaldoApuracao`) | *H6: validar* |
| Imobilizado, empréstimos, capital | **"não disponível" no MVP** (ADR-009 D4) | Foco 100% nos dados automáticos do ERP; entrada manual fica para fase futura |
| Fornecedores | `ContasPagar` (`Saldo_tpg`) | fato |
| Obrigações fiscais | módulo fiscal | *H6* |
| **PL gerencial** | **Ativo − Passivo (resíduo)** | rotulado como resíduo |

*Nota sobre entradas sem classificação no Balanço:* contas, títulos ou movimentações sem grupo definido no ERP passam pelo fallback de classificação via `gemini-4-hydrogen` (P-153), com rastreabilidade na UI e opção de consolidação definitiva no `finance_mapping.yaml`.

**P-163 · Posição em data e PDD.** Saldo de título em data `T` = valor original − liquidações até `T`. PDD gerencial por faixa de atraso (aging), com percentuais configuráveis. *Proposta inicial a validar com finanças:* 1–30d 1%, 31–90d 5%, 91–180d 30%, >180d 100%.

**P-164 · Capital de giro.** Janela de 90 dias, fórmulas da skill §2:
`PMR = Contas a Receber ÷ Receita × dias`, `PMP = Fornecedores ÷ CMV(compras) × dias`, `PME = Estoque ÷ CMV × dias`.
`Ciclo Operacional = PME + PMR`; `Ciclo Financeiro = Ciclo Operacional − PMP`; `NCG = Ativo Circulante Operacional − Passivo Circulante Operacional`.

## Bloco E — Governança

**P-165 · Acesso, privacidade, IA segura e logs.** API devolve só valores agregados. Nenhum CPF/CNPJ nem código de cliente/fornecedor no MVP, e nenhum corpo de requisição ou resposta em log. No fallback de classificação por LLM (`gemini-4-hydrogen`), aplica-se allowlist estrita de metadados sanitizados (remoção de padrões de CPF/CNPJ/e-mail/telefone e exclusão de nomes de clientes/fornecedores e valores nominais), encapsulamento `<erp_entry_data>` com `system_instruction` imutável anti-prompt-injection e limite rígido de tamanho de entrada. Drill-down nominal exige parecer do `privacy_officer` e controle de acesso aprovado (D8).

---

## Termos novos para o Glossário
**ROL**, **CMV**, **EBITDA**, **FCO/FCI/FCF**, **NCG**, **PMR/PMP/PME**, **PDD**, **De-para**, **Não classificado**, **Demonstração gerencial**.
