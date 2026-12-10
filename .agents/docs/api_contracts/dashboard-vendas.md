# Contrato REST — Dashboard de Vendas (`/api/v1/dashboard`) · v1.2.0

> **Regras:** `P-174..P-193` · **ADR:** `ADR-011` · **Auth:** HTTP Basic (igual às demais rotas) · **JSON:** `camelCase` · **Moeda:** número decimal em R$ (2 casas), percentuais em fração (`0.3787` = 37,87%).

## 1. Convenções
- Envelope obrigatório: `{ "data": {...}, "meta": { "generatedAt", "cacheAgeSeconds", "reference": { "period", "date", "start", "end" } } }`.
- `period ∈ { DIA, SEMANA, MES, ANO }` (padrão `MES`); `date` = `YYYY-MM-DD` (padrão hoje, `America/Bahia`).
- Objeto `Comparison` (reutilizado em todo KPI):
```json
{ "value": 1234567.89, "previous": { "value": 1100000.00, "deltaAbs": 134567.89, "deltaPct": 0.1223, "start": "2026-11-01", "end": "2026-11-09" },
  "lastYear": { "value": 980000.00, "deltaAbs": 254567.89, "deltaPct": 0.2597, "start": "2025-12-01", "end": "2025-12-09" } }
```
(`previous = null` em `ANO`; `deltaPct = null` se a base for 0.) **Percentuais (`grossMarginPct`)**: `value` e `deltaAbs` são **frações** (`deltaAbs = 0.008` = +0,8 p.p.) e `deltaPct = null`.

## 2. Endpoints

### 2.1 `GET /today` — Relatório do Dia (P-187, P-189, P-190, P-191)
```json
{ "data": {
  "forecast": { "invoiced": 190000.00, "toInvoice": 105000.00, "total": 295000.00, "dayGoal": 150000.00,
                "invoicedGoalPct": 1.2667, "totalGoalPct": 1.9667, "status": "ON_TRACK",
                "pacePerHour": 36875.00, "projection18h": 368750.00, "projection18hGoalPct": 2.4583, "hoursLeft": 2.0 },
  "invoices": { "count": 129, "invoicedValue": 190000.00 },
  "openOrders": { "count": 53, "value": 105000.00, "byStage": [ { "stage": "ANALISE", "label": "aguard. análise", "count": 4 }, { "stage": "SEPARACAO", "label": "aguard. separação", "count": 10 } ] },
  "avgTicket": 1455.96, "customersServed": 115,
  "composition": { "grossSales": 310000.00, "discounts": 15500.00, "discountPct": 0.05, "icmsSt": 60.00, "netSales": 294500.00,
                   "promoSales": 140000.00, "promoPct": 0.4754, "cmv": 183000.00, "cmvPct": 0.6214, "icmsCost": 0.00, "spread": 0.00,
                   "grossMargin": 111500.00, "grossMarginPct": 0.3786 },
  "discountBySeller": [ { "seller": "VENDEDOR 1", "revenue": 40000.00, "discount": 5000.00, "discountPct": 0.1111, "promoSales": 18000.00, "promoPct": 0.45 } ]
}, "meta": { "generatedAt": "...", "cacheAgeSeconds": 12, "businessHours": { "start": "08:00", "end": "18:00" } } }
```
`status ∈ { ON_TRACK, ATTENTION, BELOW, NO_GOAL }` pela **projeção 18h** vs meta do dia (≥100% / 80–99% / <80%). `NO_GOAL` também em fim de semana/feriado (`dayGoal = null`); meta do mês já batida → `dayGoal = 0` e `ON_TRACK`. **Expediente (v1.2.0, decisão R-1):** `pacePerHour`, `projection18h` e `projection18hGoalPct` são `null` antes das 08:00 (expediente não iniciado, `hoursLeft = 10`) e em dia não útil (sem expediente; `hoursLeft` também `null`). Das 08:00 às 08:30 não há extrapolação (`pacePerHour = 0`, `projection18h = total`); após 18:00 `hoursLeft = 0`. O `status` usa a projeção interna (igual ao `total` sem extrapolação) mesmo quando os campos saem `null`; em dia não útil é `NO_GOAL`. `discountBySeller` completo, ordenado por desconto R$ decrescente.
Composição (P-190): base = pedidos do dia em status `0..5` (venda bruta = Σ qtd × preço de tabela; líquida = Σ qtd × preço praticado; descontos = bruta − líquida); `cmv` = Movimentacao (faturados) + `CustoMedio_Pro` (a faturar); `grossMargin = netSales − cmv` (custo ICM só informativo; `spread = 0` até D-03); `promoSales` = itens de pedido com `Promocao_IPed > 0` (mesma base da líquida e do desconto por vendedor).

### 2.2 `GET /overview?period=&date=` — KPIs do período (P-178..P-183, P-185)
```json
{ "data": {
  "kpis": { "revenue": Comparison, "grossMargin": Comparison, "grossMarginPct": Comparison, "avgTicket": Comparison,
            "customers": Comparison, "ordersPerCustomer": Comparison, "skusPerOrder": Comparison, "orders": Comparison },
  "goal": { "value": 4800000.00, "source": "DASHBOARD", "achieved": 1234567.89, "achievedPct": 0.257, "expectedPctToDate": 0.333,
            "workdaysLeft": 15, "dailyGoal": 237000.00 },
  "series": [ { "label": "2026-12-01", "revenue": 52121.17, "previous": 48000.0, "lastYear": 61000.0, "goalCumulative": 220000.0 } ],
  "monthly": [ { "month": "2026-01", "revenue": 3900000.0, "lastYear": 3500000.0, "goal": 4048062.67, "marginPct": 0.36 } ]
}, "meta": { ... } }
```
`goal.source ∈ { DASHBOARD, ERP_SELLERS, NONE }`; `goal.incomplete = true` no `ANO` quando há meses sem meta. Meta do período: `DIA` = meta do dia; `SEMANA` = soma das metas diárias dos dias úteis de segunda até `date`; `MES` = meta do mês; `ANO` = soma das metas mensais. Mês sem meta própria usa a soma `MetaMes` (`ERP_SELLERS`). `series`: granularidade automática (hora em `DIA`, dia em `SEMANA`/`MES`, mês em `ANO`); `revenue`, `previous` e `lastYear` são valores **por ponto** (não acumulados) e `goalCumulative` já vem acumulado. `monthly`: sempre os 12 meses do ano de `date` (meses futuros com `revenue = null`).

### 2.3 `GET /series/{metric}?period=&date=` — Modais de detalhe (P-193)
`metric ∈ { revenue, grossMargin, avgTicket, customers, ordersPerCustomer, skusPerOrder }` → `{ data: { metric, granularity: "HOUR|DAY|MONTH", points: [ { label, value, previous, lastYear } ] } }`. `DIA`+`revenue` = pedidos por hora (`HOUR`, sem comparativos); `DIA` + demais métricas = últimos 7 dias terminando em `date` (`DAY`, `lastYear` alinhado pela semana ISO); `SEMANA`/`MES` = `DAY` com `previous`/`lastYear` alinhados por posição (`null` onde o período comparado é mais curto); `ANO` = `MONTH` (`previous = null`).
- **Gráfico semanal no `MES` (v1.3.0, 10/12/2026):** a resposta traz também `chartGranularity: "WEEK"` e `chartPoints: [ { label, end, value, previous, lastYear } ]`, uma semana por ponto (segunda a domingo, cortada no início do mês e na data de referência). `label` é o primeiro dia (ISO) e `end` o último. `previous` e `lastYear` usam os **mesmos dias do mês** no mês anterior e no mesmo mês do ano anterior. Razões (ticket, pedidos por cliente, mix, margem) e clientes distintos são calculados sobre a semana inteira, não somados dia a dia. O modal desenha o gráfico com `chartPoints` e a tabela segue com `points` diários. Nos demais períodos os dois campos vêm `null`.

### 2.4 `GET /rankings?period=&date=&dimension=SELLER|SUPPLIER&limit=15` (P-184)
`{ data: { items: [ { rank, key, name, revenue, share, orders, lastYearDeltaPct } ], others: { revenue, share, count }, total } }`. `key`: em `SELLER` é **pseudônimo** (HMAC-SHA256 de `seller:<Cod Vendedor>`, 16 hex; domínio separado do de clientes) e serve só de chave de lista; em `SUPPLIER` continua sendo o nome do fornecedor.

### 2.5 `GET /cities?period=&date=&uf=` (P-184)
`{ data: { items: [ { rank, city, uf, revenue, share, orders, lat, lng } ], ufs: [ { uf, share } ], totals: { cities, ufs, withoutCoords }, topCity } }` — máx. 500 itens.

### 2.6 Curva ABC (P-186)
**`GET /abc/{products|customers}?period=&date=&q=&cls=A|B|C&limit=50&offset=0`**
`{ data: { items: [ { rank, code, name, revenue, share, cumulativeShare, cls } ], counts: { A, B, C }, total }, meta: { page, limit, totalItems } }`. `counts` e `data.total` referem-se à classificação completa (independem de `q`/`cls`); `meta.totalItems` = itens após filtros; `meta.page = offset / limit + 1`. `cls` inválido → `DSH-001`. `limit ≤ 200`; `q` com 2–60 caracteres (validação Pydantic).
- **`q` só existe em `products`** (v1.2.0, CD-1): `GET /abc/customers` com `q` → `400 DSH-001` (`fields: ["q"]`), porque o termo (que pode ser nome de pessoa física) iria na URL e chegaria a logs de infraestrutura.
- Clientes: `code` é **pseudônimo** (hash HMAC do `Cod Cliente`, P-LGPD), não o código do ERP.

**`POST /abc/customers/search`** (v1.2.0, CD-1): busca de clientes com o termo no corpo JSON (camelCase, validado por Pydantic; campo desconhecido → `DSH-001`).
```json
{ "period": "MES", "date": "2026-12-09", "q": "nome do cliente", "cls": "A", "limit": 50, "offset": 0 }
```
`q` obrigatório (2–60 caracteres após `trim`); `period` (padrão `MES`), `date` (padrão hoje), `cls` (opcional), `limit` (1–200, padrão 50) e `offset` (≥ 0, padrão 0) com as mesmas regras do GET. Resposta idêntica à de `GET /abc/customers` (`data.items/counts/total`, `meta.page/limit/totalItems`, pseudônimos no `code`), sempre com `Cache-Control: no-store`. O termo nunca é registrado em log e o contêiner sobe o uvicorn com `--no-access-log`.

### 2.7 Metas (P-185, P-188)
- `GET /goals?year=2026` (padrão: ano corrente) → `{ data: { items: [ { month: "2026-12", value, updatedAt, updatedBy } ] }, meta: { version: "17" } }` (`version = "0"` sem metas gravadas).
- `GET /goals/{YYYY-MM}/suggestions?lyPct=0.10&avg3Pct=0.05` (percentuais opcionais, fração 0–1; fora disso `DSH-001`) → `AVG3_PLUS` usa a média dos meses **completos** entre os 3 anteriores (o mês parcial só aparece em `previousMonths` com `isPartial = true`); sugestões sem base positiva são omitidas →
```json
{ "data": { "month": "2027-01", "workdays": 20,
  "history": { "sameMonthPreviousYears": [ { "year": 2026, "revenue": 4100000.0, "goal": 4048062.67, "achievedPct": 1.01 } ],
               "previousMonths": [ { "month": "2026-12", "revenue": 3500000.0, "isPartial": true } ] },
  "erpSellersGoal": 3356158.38,
  "suggestions": [ { "id": "LY_PLUS", "label": "Ano anterior +10%", "pct": 0.10, "value": 4510000.0 },
                   { "id": "AVG3_PLUS", "label": "Média 3 meses +5%", "pct": 0.05, "value": 4300000.0 },
                   { "id": "ERP", "label": "Meta ERP (vendedores)", "pct": null, "value": 3356158.38 } ] } }
```
- `PUT /goals/{YYYY-MM}` body `{ "value": 4510000.00, "expectedVersion": "17" }` → `200 { data: { month, value, updatedAt }, meta: { version: "18" } }`. `expectedVersion` é opcional (dígitos); se informado e divergente, `409 DSH-003`; a gravação também é atômica no GCS (`ifGenerationMatch`). `updatedBy` = usuário do HTTP Basic (`local` sem autenticação). Valor ≤ 0 / > 100 mi / mês fora da janela → `DSH-002`; corpo malformado (`value` não numérico) → `DSH-001`.

## 3. Erros (`{ "error": "...", "code": "DSH-00X", "fields": [...] }`)
| Código | HTTP | Quando |
| :--- | :---: | :--- |
| `DSH-001` | 400 | `period`/`date`/`limit`/`q`/`metric` inválidos (corpo do POST de busca inclusive); `q` em `GET /abc/customers`; data futura ou < 2025-01-07 |
| `DSH-002` | 400 | Meta fora dos limites (valor ≤ 0, > 100 mi, mês fora da janela) |
| `DSH-003` | 409 | `expectedVersion` divergente (meta alterada por outra pessoa) |
| `DSH-004` | 503 | Banco do ERP indisponível |
| `DSH-005` | 503 | Falha ao ler/gravar metas (GCS) |
| `DSH-006` | 504 | Consulta excedeu 25 s |

Nunca retornar `str(e)`/stacktrace (DA-11). Cabeçalho `Cache-Control: no-store` em `/today`, `GET /abc/customers` e `POST /abc/customers/search`, **inclusive nas respostas de erro** (v1.2.0). Falha ao **ler** as metas em `/today` e `/overview` degrada para "sem meta do dashboard" (usa ERP/NONE) em vez de `503`; `DSH-005` só em `/goals*`.

## 4. Changelog v1.1.0 (implementação backend)
`goal.incomplete`; `lyPct`/`avg3Pct` nas sugestões; `GET /goals` com `meta.version` e `year` opcional; `expectedVersion` opcional; `deltaAbs` de `grossMarginPct` em fração; `data.workdays` (dias úteis do mês-alvo) nas sugestões; comportamento de `/series` em `DIA`; `data.total` do ABC; composição do dia (promo por itens de pedido). Códigos de cliente no ABC = HMAC-SHA256 (16 hex) com `DASHBOARD_PSEUDONYM_KEY`.

## 5. Changelog v1.2.0 (rodada de correções: parecer LGPD CD-1/CD-2/OBS-1..3 e parecer do Reviewer R-1/R-4/R-5/R-7)
- **Quebra (CD-1):** `GET /abc/customers` deixa de aceitar `q` (`400 DSH-001`); a busca de clientes passa a `POST /abc/customers/search` com `q` no corpo. `GET /abc/products` mantém `q`.
- **Quebra suave (R-1):** `forecast.pacePerHour`, `projection18h`, `projection18hGoalPct` e `hoursLeft` passam a `number | null` (nulos antes das 08:00 e em dia não útil; `hoursLeft` nulo só em dia não útil). O frontend já trata `null` (`NOT_STARTED` / `NO_WORKDAY`).
- **OBS-2:** `rankings[].key` com `dimension=SELLER` é pseudônimo (HMAC, prefixo de domínio `seller:`), não mais o `Cod Vendedor` do ERP.
- **Performance (sem mudança de formato):** `name` do vendedor (rankings e `discountBySeller[].seller`) é o **nome curto** do ERP (`Vendedores.nomemapa_vnd` / `Vendas.[Vendedor]`, sem espaços à direita; `nome_Vnd` só como fallback). Períodos longos (ANO, comparativos) são servidos de um snapshot diário em memória (ADR-011 D7); na carga fria um intervalo longo pode levar até ~30 s uma única vez (intervalos de até ~2 meses respondem pelo SQL sem esperar).
- **OBS-3:** `Cache-Control: no-store` também nas respostas de erro de `/today` e de `/abc/customers` (GET e POST).
- **R-7:** `GET /cities` devolve `meta.cacheAgeSeconds` real (antes sempre 0). **R-5:** `GET /goals` sem `year` usa o ano do relógio `America/Bahia`.
- **CD-2 (operacional):** `DASHBOARD_PSEUDONYM_KEY` vem do Secret Manager (`fitoherb-dashboard-pseudonym-key`); chave fixa de dev só com `ENVIRONMENT ∈ {development, dev, test, local}`, demais casos usam chave efêmera por processo (aviso único no log).
