# ADR-011 — Dashboard de Vendas como tela inicial

- **Status:** Proposto (Checkpoint Etapa 2) · **Data:** 2026-12-09
- **Regras:** `P-174..P-193` (`business_rules/dashboard-vendas.md`) · **Contrato:** `api_contracts/dashboard-vendas.md`

## Contexto
O sistema abre hoje em `/pricing`. A diretoria precisa de uma tela inicial com o resultado do dia e as métricas de vendas por Dia/Semana/Mês/Ano, meta mensal, rankings, mapa e Curva ABC. O banco do ERP (SQL Server 2008 R2) é somente leitura para a aplicação (P-022), `Externo01.Vendas` não tem hora, e o frontend (Angular 18, Signals) não usa bibliotecas de gráfico — os módulos existentes desenham SVG próprio.

## Decisões

**D1 — Novo módulo backend isolado `src/modules/dashboard/`** (`api/`, `domain/`, `repository/`, `service/`), prefixo `/api/v1/dashboard`, no mesmo padrão de `finance` e `sales_trend`. Nada é importado de outros módulos além de `src/core` (DB, auth).

**D2 — Agregação no SQL, regra no domínio.** O repositório executa poucas consultas agregadas e parametrizadas (`GROUP BY` dia/vendedor/fornecedor/cidade/produto/cliente) e devolve DTOs crus; o domínio (funções puras, testáveis sem banco) calcula períodos (`P-174..P-177`), comparativos, margem, ABC, meta diária e projeção. Sem N+1, sem linhas brutas em memória.

**D3 — Uma chamada "overview" + chamadas sob demanda.** Para o primeiro paint:
- `GET /today` — Relatório do Dia (topo), cache 60 s.
- `GET /overview?period=&date=` — KPIs + comparativos + série do período + faturamento mensal do ano.
- Seções abaixo da dobra carregam ao entrar na viewport (`@defer (on viewport)`): `/rankings`, `/cities`, `/abc/{products|customers}`.
- Modais: `/series/{metric}` sob demanda.

**D4 — Metas fora do ERP, em overlay JSON (GCS em produção / arquivo local em dev)**, reaproveitando o padrão do `FinanceMappingStore` (ADR-009 D2), num objeto próprio `dashboard/goals.json` com versão e `updatedAt`. Escrita com *optimistic concurrency* (`ifGenerationMatch`) para evitar perda em salvamentos simultâneos. `dbo.MetaMes` só é lida como referência.

**D5 — Mapa com Leaflet + tiles padrão do OpenStreetMap (sem chave de API; atualizado em 2026-12-10: o CARTO Positron passou a exigir chave — tom claro via filtro CSS)**, carregado em chunk lazy só quando a seção entra na viewport. Coordenadas por arquivo estático IBGE (`src/modules/dashboard/config/municipios_coords.json`, ~5.570 linhas, ~200 kB, servido pelo backend com cache longo) — sem geocodificação online. Google Maps descartado (chave, custo e termos).

**D6 — Gráficos em SVG próprio (sem dependência nova)**: barras mensais, linha diária acumulada vs meta, sparkline. Mantém o bundle inicial (já no limite de 500 kB) e o padrão das abas existentes.

**D7 — Cache em memória com TTL por natureza do período + single-flight** (padrão `sales_trend`): hoje 60 s; período corrente 5 min; períodos fechados 6 h. Escala-a-zero do Cloud Run torna o cache best-effort (aceito).

**D8 — Rota padrão** `''` e `'**'` passam a redirecionar para `/dashboard`; "Dashboard" vira a primeira aba da navbar. Pricing continua acessível.

## Consequências
- (+) Primeiro paint com 2 requisições; seções pesadas (ABC, mapa) não bloqueiam o topo.
- (+) Regras testáveis sem banco; conciliação com o anexo 4 vira teste de aceitação.
- (−) Dependência nova `leaflet` (~40 kB gzip, lazy). (−) Metas fora do ERP: duas fontes de "meta" (empresa no dashboard, vendedor no ERP) — explicitado na UI.
- (−) Ritmo por hora depende de `CabPedidos.Fim_CabPed` (hora de digitação do pedido), não da hora da nota.

## Alternativas descartadas
- Gravar metas no SQL Server (`dbo.MetaMes`): viola P-022 (somente leitura) e mistura meta da empresa com meta de vendedor.
- Biblioteca de gráficos (ECharts/Chart.js): +150–300 kB para gráficos simples.
- Uma única chamada com tudo: ABC + cidades deixariam o primeiro paint em 10–20 s.
