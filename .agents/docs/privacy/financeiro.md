# Parecer de Privacidade & Privacy by Design — Módulo Financeiro (`finance`)

> **Localização Mandatória:** `.agents/docs/privacy/financeiro.md`
> **Responsável:** Encarregado de Dados (`privacy_officer`)
> **Base Legal & Regras:** LGPD (Lei 13.709/2018) · `P-165` · `ADR-009` (`D7`, `D8`, `D9`) · `security-anti-patterns.md`

---

## 1. Classificação de Dados Tratados
- **Respostas da API (`/api/v1/finance/*`):** estritamente **valores financeiros agregados** (totais por mês, semana, conta bancária, grupo contábil ou faixa de aging). **Zero PII**: nenhum CPF, CNPJ, nome de cliente, nome de fornecedor, telefone, e-mail ou código individual de titular é retornado no MVP (`D7`, `P-165`).
- **Payload enviado ao LLM externo (`gemini-4-hydrogen`, `D9`):** contém **exclusivamente** códigos e descrições genéricas de plano/histórico (`Historico.ID_Hist`, `Historico.descricao_hist`, `CCusto.ID_CCus`, `CCusto.descricao_ccus`, `tipo_movimento`: `ENTRADA`|`SAIDA`).

## 2. Controles Obrigatórios de Minimização e Sanitização (LLM)
1. **Allowlist estrita:** proibido enviar `Complemento_MCnt`, `Obs_Trc`, `RazaoBenef_tpg`, `CnpjBenef_tpg`, nomes de clientes/fornecedores ou valores monetários individuais ao `gemini-4-hydrogen`.
2. **Sanitizador regex pré-envio:** antes de serializar qualquer `descricao_hist` ou `descricao_ccus` no payload LLM, aplicar máscara removendo padrões de CPF (`\d{3}\.?\d{3}\.?\d{3}-?\d{2}`), CNPJ (`\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}`), e-mails e telefones, além de truncamento máximo (120 caracteres por descrição, máx. 40 chaves por batch).
3. **Anti-Prompt Injection:** encapsular os itens em `<erp_entry_data>...</erp_entry_data>` com `system_instruction` imutável declarando que os textos são dados não confiáveis.
4. **Logs de nuvem:** proibido logar payloads completos de requisição/resposta HTTP ou respostas cruas do LLM. Logar apenas metadados operacionais (quantidade de chaves, latência, status HTTP, modelo).

## 3. Enquadramento de Decisão Assistida por IA (Art. 20 LGPD)
- O classificador `gemini-4-hydrogen` **não toma decisões automatizadas sobre pessoas naturais**; atua exclusivamente sobre taxonomia contábil/gerencial interna e exige **revisão e aprovação humana explícita** antes de persistir no overlay GCS. Portanto, não requer RIPD completo nesta fase.
- **Condição de Reativação / Drill-down Nominal Autorizado (2026-12-09):** o usuário autorizou o detalhamento nominal interno de títulos (`GET /cash-flow/projection/week-titles`) e movimentações bancárias (`GET /cash-flow/movements`) sob o perímetro autenticado com rate limiting anti-brute-force (`src/core/auth.py`). Controles aplicados: `Cache-Control: no-store` nas rotas nominais, nenhum CPF/CNPJ exposto, nenhum dado nominal enviado ao LLM (`gemini-4-hydrogen`) nem gravado em logs.

## 4. Parecer
✅ **APROVADO COM CONDIÇÕES CUMPRÍVEIS EM CÓDIGO:** validar nos testes unitários (Etapa 3) e na auditoria da Etapa 4 a eficácia do sanitizador de PII, a allowlist no payload LLM e a ausência de PII nas respostas e logs.
