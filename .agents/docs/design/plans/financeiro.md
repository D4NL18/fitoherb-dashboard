# Design Plan v2 — Aba Financeiro (Papel & Tinta · Interpretabilidade & Detalhamento)

> **Localização Mandatória:** `.agents/docs/design/plans/financeiro.md`
> **Base:** `frontend/src/styles.scss` (Padrão Editorial Utilitário Papel & Tinta: `--bg-canvas: #F5F2EB`, `--brand-primary: #1D4528`, `'Signika'` + `'Source Sans 3'` + `'Overpass Mono'`, `<app-info-help>`).

## Mudanças Estruturais da v2 (foco em clareza e tomada de decisão)
1. **Diagnóstico Executivo no Topo (3 Semáforos em Português Claro):** responde de imediato *Caixa 13 semanas*, *Rentabilidade do último mês fechado* (nunca distorcida pelo mês corrente parcial) e *Saúde do Capital de Giro*.
2. **Separação Limpa em 4 Abas:**
   - **Fluxo de Caixa:** composição por conta bancária + gráfico visual de barras da projeção 13 semanas (Nominal vs Conservador) + tabela DFC mensal com **drill-down expansível** por linha.
   - **DRE Gerencial (Cascata Vertical):** linhas = estrutura contábil/gerencial hierárquica com `% AV` (análise vertical sobre ROL) e **expand/collapse** em Despesas Operacionais; colunas = meses (destacando mês parcial).
   - **Balanço e Capital de Giro:** barras proporcionais de composição do Ativo e Passivo + equação visual do Ciclo Financeiro (`PME + PMR − PMP = Ciclo`) + aging PDD.
   - **Reconciliação & IA (`gemini-4-hydrogen`):** remove a poluição do rodapé das 3 demonstrações; concentra controles de fechamento (`DFC × Saldo`, `DFC × DRE`), lista prévia de chaves sem classificação do ERP, acionamento sob demanda da IA e **edição/aprovação** dos grupos antes de salvar no overlay GCS.
3. **Interpretabilidade Nativa:** `<app-info-help>` em cada KPI e demonstração (`utils/finance-help-copy.ts`), explicando *o que é*, *como analisar* e *insight prático*.
