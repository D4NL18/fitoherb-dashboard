# STATE — Dashboard de Vendas (tela inicial)

**Data:** 2026-12-09 · **Branch prevista:** `feature/dashboard-vendas` · **Regras reservadas:** `P-174..P-199` (usadas `P-174..P-193`) · **Erros:** `DSH-001..DSH-006` · **ADR:** `ADR-011`

## Etapa atual
⏸️ **Checkpoint Obrigatório da Etapa 2** — plano completo entregue, aguardando validação do usuário e respostas D-01..D-04 antes da Etapa 3 (TDD).

## Triagem
- **Tipo:** T1 — Nova feature full-stack (Categoria A).
- **7 perguntas:** (1) novo escopo → SIM; (2) UI → SIM; (3) schema/DDL → NÃO (somente leitura + overlay GCS); (4) PII → SIM (nomes de clientes PF e vendedores); (5) auth/cripto → NÃO (HMAC só para pseudônimo); (6) IA/LLM → NÃO; (7) release → SIM (Cloud Run).

## Agentes
| Agente | Situação |
| :--- | :--- |
| `product_owner` / `analyst` | ✅ Consolidados pelo orquestrador na thread principal (escopo veio detalhado do usuário + 5 anexos) → `business_rules/dashboard-vendas.md`, `tasks/dashboard-vendas.md` |
| `architect` | ✅ `ADR-011`, `api_contracts/dashboard-vendas.md` |
| `designer` | ✅ `design/plans/dashboard-vendas.md` |
| `privacy_officer` | ✅ Parecer prévio `privacy/dashboard-vendas.md` (revisão formal na Etapa 4) |
| `dba` | ⏭️ Bypass: sem DDL; consultas de leitura validadas no banco real em 2026-12-09 |
| `ai_specialist` | ⏭️ Bypass: sem IA/ML |
| `security` dedicado | ⏭️ Bypass: sem mudança de auth; checagem básica no `reviewer` |
| `tester` / `developer` / `reviewer` / `ux_reviewer` / `devops` | ⏳ Etapas 3–5, após o Checkpoint |

## Evidências do banco (2026-12-09)
- `Externo01.Vendas`: 868.274 linhas, 2025-01-07 → 2026-12-09, só data (sem hora).
- `dbo.Movimentacao` (CFOPs de venda) = `Externo01.Vendas` dia a dia (04–09/12).
- `CabPedidos.Fim_CabPed` tem hora (base do ritmo/hora); status em fluxo hoje: `0`(3) `1`(4) `2`(12) `3`(32) `4`(19).
- `ItensPedido.Desconto_IPed` = 0 → desconto derivado de preço praticado × `Produtos.pcvenda_pro`.
- `dbo.MetaMes`: metas por vendedor (14 vendedores/mês; dez/2026 = R$ 3,36 mi).
- `dbo.Municipio_Ibge` sem lat/lng → arquivo estático IBGE.
