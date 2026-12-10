# Regras de Negócio: Dashboard de Vendas (Tela Inicial)

> **Localização Mandatória:** `.agents/docs/business_rules/dashboard-vendas.md`
> **Responsável:** Analista (`business-rules-expert`) · **Faixa de IDs:** `P-174..P-199` · **Erros:** `DSH-001..DSH-006`
> **Relacionados:** `adr/ADR-011-dashboard-vendas.md`, `api_contracts/dashboard-vendas.md`, `design/plans/dashboard-vendas.md`, `tasks/dashboard-vendas.md`, `privacy/dashboard-vendas.md`
> **Status:** Rascunho para o Checkpoint da Etapa 2 (2026-12-09)

---

## 1. Contexto e Objetivo
- **User Story:** US-DSH-01 — "Como gestor comercial, quero abrir o sistema e ver, em uma única tela, como estão as vendas do dia, da semana, do mês e do ano, contra a meta e contra os períodos anteriores, para agir no mesmo dia."
- **Objetivo:** tela inicial (primeira aba) com o Relatório do Dia no topo e, abaixo, métricas de vendas filtráveis por **Dia / Semana / Mês / Ano**, cadastro de meta mensal, rankings, mapa de cidades e Curva ABC.
- **Atores:** Gestor comercial / diretoria (usuário autenticado por HTTP Basic, perfil único atual).

### 1.1 Fontes de dados (validadas no banco real em 2026-12-09)
| Dado | Fonte | Observação |
| :--- | :--- | :--- |
| Faturamento líquido, clientes, notas, pedidos, SKUs, vendedor, fornecedor, cidade/UF | `Externo01.Vendas` | Só data (sem hora). Devoluções negativas (`Operação LIKE 'DEVOLU%'`). Histórico desde 2025-01-07 |
| CMV, custo ICM, ICMS-ST, desconto, promoção | `dbo.Movimentacao` (CFOPs de venda) | Soma de `Valor_Mov` confere 100% com `Externo01.Vendas` nos dias 04–09/12/2026 |
| Spread / verba | `dbo.Movimentacao.ValorVerbaVenda_Mov` e/ou `dbo.MovimentacaoSpread` | **A confirmar (D-03)** |
| Preço de tabela (desconto por vendedor) | `dbo.ItensPedido.Preco_IPed` × `dbo.Produtos.pcvenda_pro` | `Desconto_IPed` vem sempre 0: desconto é derivado do preço praticado vs tabela |
| Pedidos em aberto, a faturar, horário | `dbo.CabPedidos` (`Status_CabPed`, `Total_CabPed`, `Fim_CabPed`) | Status `0..4` = em fluxo; `5` = faturado; `C` = cancelado (**legenda a confirmar, D-01**) |
| Meta mensal por vendedor (ERP) | `dbo.MetaMes` (`Mesano_Met`, `Vendedor_met`, `valor_Met`) | Somente leitura; usada como referência/sugestão |
| Meta mensal da empresa (dashboard) | Overlay JSON em GCS (padrão ADR-009 D2) | O banco é somente leitura (P-022) |

---

## 2. Catálogo de Regras de Negócio (P-XXX)

### Bloco A — Períodos e comparações

### `P-174`: Períodos suportados e data de referência
- **Declaração:** O sistema DEVE oferecer quatro períodos — `DIA`, `SEMANA`, `MES`, `ANO` — calculados a partir de uma **data de referência** `D` (padrão: hoje, fuso `America/Bahia`).
  - `DIA` = `D`.
  - `SEMANA` = **segunda-feira da semana de `D` até `D`** (nunca "últimos 7 dias").
  - `MES` = dia 1 do mês de `D` até `D` (mês-até-a-data).
  - `ANO` = 01/01 do ano de `D` até `D` (ano-até-a-data).
- **Exceção:** `D` futura ou anterior a 2025-01-07 → `400 DSH-001`.

### `P-175`: Comparação "mesmo dia" com o período anterior (MoM / WoW)
- **Declaração:** Toda métrica de valor DEVE trazer a comparação com o período anterior **cortado no mesmo ponto**:
  - `DIA` → mesmo dia do mês anterior; `SEMANA` → semana anterior de segunda até o mesmo dia da semana; `MES` → mês anterior do dia 1 até o mesmo dia do mês; `ANO` → não se aplica (apenas YoY).
  - Se o dia não existir no mês anterior (ex.: 31/03 → fevereiro), usar o último dia do mês anterior.
- **Resultado:** `{ valorAnterior, deltaAbs, deltaPct }`; `deltaPct = null` quando `valorAnterior = 0`.

### `P-176`: Comparação com o ano anterior (YoY) no mesmo dia
- **Declaração:** Toda métrica DEVE trazer a comparação com o **mesmo intervalo de calendário do ano anterior** (`DIA`: mesma data; `SEMANA`: semana ISO de mesmo número, segunda até o mesmo dia da semana; `MES`: dia 1 até o mesmo dia do mesmo mês; `ANO`: 01/01 até a mesma data). 29/02 → 28/02.
- **Observação:** em `DIA`, se a data comparada for fim de semana/feriado, a UI sinaliza "dia sem expediente" e não colore o delta.

### `P-177`: Dias úteis e feriados
- **Declaração:** Dia útil = segunda a sexta, excluídos feriados nacionais e os feriados de Salvador/BA cadastrados em `config/holidays.json` (versionado). Sábado com venda conta como venda, mas não como dia útil.
- **Uso:** meta diária (`P-185`), projeção (`P-187`) e média por dia útil.

### Bloco B — Métricas de vendas (valem para os 4 períodos)

### `P-178`: Faturamento líquido
- **Declaração:** `faturamento = SUM([Valor Venda])` de `Externo01.Vendas` no período, **com devoluções abatidas** (já negativas). Exibe também o bruto (sem devoluções) no modal de detalhe.

### `P-179`: Margem bruta (valor e %)
- **Declaração:** `margemValor = (vendaLiquida) − (CMV + custoICM + spread)` usando `dbo.Movimentacao` nos CFOPs de venda (lista canônica da skill `banco`), com `CMV = SUM(Quantidade_Mov × CustoPro_Mov)` e `custoICM = SUM(CustoIcm_Mov)`. `margemPct = margemValor / vendaLiquida`.
- **Gabarito de conciliação:** o anexo 4 do pedido (Venda bruta R$ 308.893,93, CMV R$ 182.973,79 = 62,1%, Margem R$ 111.527,64 = 37,87%) é o teste de aceitação da fórmula; a tarefa T1.3 concilia e fecha D-03 antes do código.
- **Exceção:** `vendaLiquida ≤ 0` → `margemPct = null`.

### `P-180`: Ticket médio
- **Declaração:** `ticketMedio = faturamento / quantidade de notas de venda distintas` (`Numero Nota` com `Valor Venda > 0`). Devoluções não contam como nota.

### `P-181`: Número de clientes (positivação)
- **Declaração:** `clientes = COUNT(DISTINCT [Cod Cliente])` com faturamento líquido > 0 no período.

### `P-182`: Pedidos por cliente
- **Declaração:** `pedidosPorCliente = notasDistintas / clientes` (1 pedido = 1 nota; validado: 0 pedidos com 2 notas no período amostrado).

### `P-183`: Mix médio por pedido
- **Declaração:** `mixMedio = média, por nota de venda, de COUNT(DISTINCT [Cod Produto])` (SKUs distintos por pedido). Calculado no SQL.

### `P-184`: Rankings (vendedor, fornecedor, cidade)
- **Declaração:** Ranking por faturamento líquido decrescente, com participação (%), nº de pedidos e delta YoY. Vendedor: top 15 + "demais"; Fornecedor: top 15 + "demais"; Cidade: todas (paginadas no cliente, máx. 500 cidades), agrupáveis por UF.
- **Cidade:** chave `Cidade + UF` normalizada (maiúsculas, sem acento) e geocodificada pelo arquivo estático de municípios IBGE (`config/municipios_coords.json`); cidade sem coordenada entra na lista mas não no mapa (contador "sem localização").

### `P-186`: Curva ABC (produtos e clientes)
- **Declaração:** Ordena por faturamento líquido decrescente; acumulado ≤ 80% = **A**, ≤ 95% = **B**, restante = **C** (o item que cruza a fronteira fica na classe inferior à fronteira, ex.: o que leva de 79% a 81% é A). Itens com faturamento líquido ≤ 0 ficam fora.
- **Paginação:** servidor devolve top 50 + contagens A/B/C; busca textual e "carregar mais" paginados (`limit` máx. 200).

### Bloco C — Metas

### `P-185`: Meta mensal da empresa e meta do dia
- **Declaração:** O usuário DEVE poder cadastrar **uma meta de faturamento por mês** (empresa inteira). Valor > 0 e ≤ R$ 100 milhões, mês entre o mês corrente − 1 e o mês corrente + 12.
- **Meta do dia** = `(metaMes − faturadoAteOntem) / diasUteisRestantesIncluindoHoje` (mín. 0). **Meta da semana** = soma das metas diárias dos dias úteis da semana. **Meta do ano** = soma das metas mensais cadastradas (meses sem meta: aviso "meta incompleta").
- **Sem meta cadastrada:** UI mostra CTA "Definir meta de <mês>" e usa a soma `dbo.MetaMes` (metas dos vendedores no ERP) como referência pré-preenchida, rotulada "meta ERP".
- **Exceção:** valor/mês inválido → `400 DSH-002`. Falha de persistência → `503 DSH-005`.

### `P-188`: Apoio à definição da meta (sugestões)
- **Declaração:** O modal de meta DEVE mostrar, para o mês-alvo: faturamento do **mesmo mês nos anos anteriores** (2025, ...), dos **3 meses anteriores**, a meta ERP (`MetaMes`) e o atingimento da meta do mesmo mês do ano anterior (se houver).
- **Botões de sugestão (um clique preenche o campo, o usuário confirma):**
  1. `Ano anterior +10%` (mesmo mês A-1 × 1,10)
  2. `Ano anterior +15%`
  3. `Média 3 meses +5%`
  4. `Meta ERP` (soma `MetaMes`)
  - O percentual dos botões 1–3 é editável (chip com stepper ±1 p.p.), para não multiplicar botões.

### Bloco D — Relatório do Dia (topo da tela; sempre "hoje", independente do filtro)

### `P-187`: Previsão do dia (faturado + a faturar) e ritmo
- **Declaração:**
  - `faturado` = faturamento líquido de hoje (`P-178`).
  - `aFaturar` = `SUM(Total_CabPed)` de pedidos de hoje com status em fluxo (`0..4`, legenda D-01), sem nota.
  - `previsao = faturado + aFaturar`; `% da meta` = `previsao / metaDia` e `faturado / metaDia`.
  - `ritmoHora` = `previsao / horas decorridas desde 08:00` (por `Fim_CabPed`); `projecao18h = previsao + ritmoHora × horasRestantesAte18h`; `horasRestantes` = até 18:00 (0 após 18:00).
  - Selo: `No caminho da meta` (projeção ≥ 100% da meta do dia), `Atenção` (80–99%), `Abaixo` (< 80%), `Sem meta`.

### `P-189`: Cartões operacionais do dia
- **NF-e emitidas** = notas distintas de hoje; subtítulo "Faturado: R$ X".
- **Pedidos em aberto** = pedidos de hoje em status `0..4` sem nota; subtítulo "R$ X a faturar"; chips por etapa (ex.: "4 aguard. análise", "10 aguard. separação").
- **Ticket médio** = `P-180` no dia; **Clientes atendidos** = `P-181` no dia.

### `P-190`: Composição da venda do dia (DRE do dia)
- **Venda bruta** = `SUM(Quantidade × pcvenda_pro)` (preço de tabela) dos itens faturados hoje.
- **Descontos** = `Venda bruta − Venda líquida`; % sobre a bruta.
- **Impostos (ICMS-ST)** = `SUM(IcmSub_Mov)`.
- **Venda líquida** = `P-178` do dia.
- **Venda em promoção** = `SUM(Valor_Mov)` com `Promocao_Mov > 0`; % da líquida.
- **CMV**, **Margem bruta** e **Custo ICM** conforme `P-179` (CMV com % da líquida).

### `P-191`: Desconto por vendedor (sobre preço de tabela)
- **Declaração:** Por vendedor, no dia: receita, desconto (R$) e `% sobre preço de tabela = desconto / vendaBrutaTabela`, venda em promoção (R$ e % da receita). Ordenação por desconto R$ decrescente.
- **Limite de alerta:** campo numérico (padrão 30%, persistido por navegador em `localStorage` — dado não sensível, não é token); vendedor acima do limite tem a barra e o % em `--color-danger`.

### Bloco E — Cache, atualização e erros

### `P-192`: Atualização e cache
- **Declaração:** Relatório do Dia: cache de 60 s no servidor + auto-refresh na tela a cada 5 min (pausa com aba oculta) e botão "Atualizar". Períodos fechados (mês/ano anteriores) em cache de 6 h; período corrente 5 min. Single-flight por chave de cache (padrão `sales_trend`).
- **Exceções:** banco indisponível → `503 DSH-004`; consulta > 25 s → `504 DSH-006`.

### `P-193`: Detalhamento em modal (drill-down)
- **Declaração:** Cada KPI DEVE abrir um modal com a série que o compõe, conforme o período: `DIA` → por hora (pedidos) ; `SEMANA` → por dia (seg→hoje, com a semana anterior sobreposta); `MES` → por dia do mês (com o mês anterior e o ano anterior sobrepostos e linha de meta diária acumulada); `ANO` → por mês (com o ano anterior sobreposto e meta mensal).

---

## 3. Enquadramento LGPD & Privacidade

| Dado / Atributo | Classificação | Base Legal | Finalidade |
| :--- | :--- | :--- | :--- |
| Nome de cliente (PJ e **PF**) na Curva ABC | Dado pessoal quando PF | Art. 7º, IX (legítimo interesse — gestão comercial) | Priorização comercial por faturamento |
| Código de cliente | Identificador | Art. 7º, IX | Somente agregação no SQL; não exibido |
| Nome de vendedor | Dado pessoal de colaborador | Art. 7º, V/IX (execução do contrato de trabalho / gestão) | Ranking e desconto por vendedor |
| Cidade/UF | Não pessoal (agregado) | — | Mapa |

- Sem CNPJ/CPF, endereço, telefone ou e-mail em qualquer resposta (anti-overfetching).
- Logs nunca registram nomes de clientes nem corpos de resposta. Detalhe em `privacy/dashboard-vendas.md`.

---

## 3.1 Resultado da conciliação T1 (2026-12-10, dia 09/12/2026)
- `dbo.Movimentacao` (CFOPs de venda): Valor R$ 241.601,50; `Σ Quantidade×CustoPro_Mov` R$ 149.599,86 → **CMV 61,9%** (anexo: 62,1%) ✅ fonte do CMV faturado.
- Pedidos do dia (`CabPedidos.Data_CabPed`, status `5`): líquido `Σ Qtd×Preco_IPed` R$ 243.845,08; tabela `Σ Qtd×Produtos.pcvenda_pro` R$ 271.085,23; `Σ Qtd×CustoMedio_Pro` = 61,7%.
- **Decisão:** o Relatório do Dia (`P-190`) é calculado sobre os **pedidos do dia não cancelados** (status `0..5`): faturados usam `Movimentacao` (CMV `CustoPro_Mov`, ICMS-ST `IcmSub_Mov`); a faturar usam `ItensPedido` (CMV estimado por `Produtos.CustoMedio_Pro`). Venda bruta = preço de tabela `pcvenda_pro`.
- `CustoIcm_Mov` soma R$ 14.556 no dia, mas o anexo mostra custo ICM R$ 0,00 → até fechar D-03, **margem bruta = venda líquida − CMV**, e custo ICM é exibido só como informação (não subtraído). Spread não exibido até D-03.

## 4. Decisões em aberto (fechadas no Checkpoint / T1.3)
- **D-01:** legenda de `Status_CabPed` (`0`, `1`, `2`, `3`, `4`, `A`, `R`). Hipótese pela amostra de 09/12: `1` = aguardando análise, `2` = aguardando separação, `3` = em separação, `4` = conferência/faturamento, `0` = em digitação, `A`/`R` fora do fluxo.
- **D-02:** fuso e janela comercial (08:00–18:00) para ritmo/projeção.
- **D-03:** origem exata do "Spread" na margem (`ValorVerbaVenda_Mov` vs `MovimentacaoSpread`) e se o "Total custo ICM" do anexo é `CustoIcm_Mov`.
- **D-04:** feriados municipais a cadastrar.

### 3.2 Conciliação com o painel de referência (10/12/2026)
- **Pedidos só de operações de VENDA:** todo cálculo sobre `CabPedidos` (a faturar, pedidos em aberto por etapa, composição, projeção) filtra `dbo.operacoes.vendas_opr = 1`. Ficam fora orçamento (op. 2), bonificação (op. 3/42, CFOP 5910/6910), simples remessa e perdas, que nunca viram faturamento. Antes da correção o "a faturar" do dia incluía R$ 45,3 mil desses pedidos (R$ 35,5 mil só de orçamentos).
- **Faturado = NF-e de venda emitidas** (`Externo01.Vendas` = `Movimentacao` CFOP de venda). O painel de referência soma os itens dos pedidos com status 5 e por isso inclui bonificação (diferença de R$ 730,70 em 10/12: 5 pedidos de bonificação).
- **Meta do dia:** o dashboard usa (meta do mês − faturado até ontem) ÷ dias úteis restantes, com feriados (R$ 167,6 mil em 10/12); o painel de referência usa meta do mês ÷ dias úteis do mês sem feriados (R$ 145,9 mil).
- Tabela "Desconto por vendedor" removida da tela a pedido do usuário (o campo segue no contrato `/today`, sem consumo).
