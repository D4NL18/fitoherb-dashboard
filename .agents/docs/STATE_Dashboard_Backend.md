# STATE — Dashboard de Vendas · Backend (T2 + T3)

**Data:** 2026-12-10 · **Branch:** `feature/dashboard-vendas` (sem commit; o orquestrador commita) · **Regras:** `P-174..P-193` · **Contrato:** `api_contracts/dashboard-vendas.md` v1.2.0

## Entregue
- `src/modules/dashboard/domain/`: `constants`, `exceptions` (DSH-001..006), `periods`, `workdays` (+ `config/holidays.json`, 48 feriados 2025–2027), `metrics`, `abc`, `goals`, `today`, `order_stages` (legenda D-01 em constante).
- `repository/dashboard_repository.py` (16 consultas agregadas e parametrizadas, `?`), `records.py`.
- `service/`: `cache` (TTL 60 s / 5 min / 6 h + single-flight), `goals_store` (GCS `ifGenerationMatch` ou `outputs/dashboard_goals.json`), `geocoding`, `pseudonym` (HMAC-SHA256), `history`, `goal_resolver`, `overview_builder`, `today_builder`, `lists_builder`, `dashboard_service`.
- `api/`: `schemas` (camelCase), `router` (9 rotas), `error_handlers` (`DashboardAPIRoute`), `identity`. Registro em `src/api.py` (2 linhas).
- Testes: `tests/dashboard/` (283 casos após a rodada de correções).

## Variáveis de ambiente (para o devops, T7.4)
`DASHBOARD_GCS_BUCKET` (fallback `FINANCE_GCS_BUCKET`), `DASHBOARD_GCS_GOALS_OBJECT` (padrão `dashboard/goals.json`), `DASHBOARD_PSEUDONYM_KEY` (obrigatória em produção, via Secret Manager; sem ela usa chave efêmera por processo). Em produção sem bucket a gravação de meta falha com DSH-005 (arquivo local seria perdido no scale-to-zero).

## Decisões
- Histórico diário único (`Externo01.Vendas` agregado por dia/nota desde 2025-01-01, 6 h até ontem + linha de hoje 60 s) alimenta overview, séries e sugestões; clientes distintos têm consulta própria por intervalo.
- Pool de 4 threads com tarefas planas (sem `_parallel` aninhado: evita deadlock).
- Composição do dia: base = pedidos 0..5; promoção por `Promocao_IPed > 0` (mesma base da líquida e do desconto por vendedor); `LEFT JOIN Produtos` com fallback para o preço praticado.
- Semana: meta = soma das metas diárias dos dias úteis de segunda até a data.
- Falha ao ler metas em `/today` e `/overview` degrada para "sem meta do dashboard" (ERP/NONE); `DSH-005` só em `/goals*`.

## PENDÊNCIAS (bloqueio de ambiente)
O SQL Server do ERP ficou **inacessível durante toda a sessão** (timeout TCP; internet OK). Nenhuma das 16 consultas foi executada no banco real; tempos de mês/ano, cobertura de geocodificação das cidades vendidas e aceite 09/12/2026 (líquido 243.845,08; tabela 271.085,23; CMV 149.599,86) **não foram medidos**. Script pronto em `C:/Users/danie/AppData/Local/Temp/claude/s/255950436503/scratchpad/val.py` (aguarda conexão, mede e imprime tudo). Verificações a fazer quando houver acesso: filtro `[Operação]` (VENDA + DEVOLU%) vs. total da view; nome do vendedor (`Vendedores.nome_Vnd` vs `Vendas.[Vendedor]`); `Promocao_IPed` vs `Promocao_Mov`; tempo da consulta `daily_sales` desde 2025 (se > 25 s, fatiar por ano); cobertura IBGE (meta ≥ 98%).

## Rodada de correções (2026-12-10) — pareceres `privacy/dashboard-vendas.md` §4 e `STATE_Dashboard_Review.md`
Sem commit; branch `feature/dashboard-vendas`. Contrato v1.2.0. Testes: `tests/dashboard` 283 passed; `tests/dashboard tests/finance tests/sales_trend tests/test_auth.py` 360 passed.

| Item | O que mudou |
| :--- | :--- |
| CD-1 | `GET /abc/customers` com `q` → `400 DSH-001` (`fields: ["q"]`); nova `POST /abc/customers/search` (corpo camelCase validado por `AbcCustomerSearchBody`, `extra=forbid`, `q` 2–60 após `trim`, `limit ≤ 200`), mesma resposta e `no-store`. Dockerfile: `--no-access-log`. Testes `caplog` (inclui `uvicorn.access` e os loggers do módulo) e teste do CMD do Dockerfile em `test_privacy_controls.py`. |
| CD-2 | `deploy-cloud-run.yml`: `--set-secrets ...DASHBOARD_PSEUDONYM_KEY=fitoherb-dashboard-pseudonym-key:latest` (fora de `--set-env-vars`). `.env.example` com `DASHBOARD_PSEUDONYM_KEY=` e `DASHBOARD_GCS_BUCKET=` vazios. `pseudonym.py`: chave fixa só com `ENVIRONMENT ∈ {development, dev, test, local}`; senão efêmera; resolução cacheada (`_key_for`) com aviso único. `test_service_support.py` afirma que a chave difere do HMAC com `DEV_FALLBACK_KEY`, cobre ambiente ausente/errado e conta o aviso (1 em 200 itens). |
| OBS-1 | Fixtures sem ABEL/BIA/CARLA nem valores da conciliação real: `VENDEDOR 1..3`, valores arredondados; fórmula de aceite mantida com números sintéticos (bruta 270 mil, líquida 243 mil, CMV 150 mil, margem 93 mil / 0,3827) em `test_today.py` e `test_api_contract.py`. |
| OBS-2 | `RankingItem.key` de `SELLER` = `pseudonymize_seller` (HMAC de `seller:<cod>`); `SUPPLIER` mantém o nome. YoY continua pareado pela chave crua. |
| OBS-3 | `no-store` aplicado em `DashboardAPIRoute` (sucesso e erro) a `/today`, `GET /abc/customers` e `POST /abc/customers/search`; testes com 400/503/504. |
| R-1 | `Forecast.pace_per_hour`, `projection_18h`, `projection_18h_goal_pct` = `None` antes das 08:00 e em dia não útil; `hours_left = None` em dia não útil. Status continua pela projeção interna. |
| R-4 | `DashboardService` (442 linhas) dividido: `service_models.py` (pedido/resultado/dependências), `data_access.py` (caches, pool, histórico, metas), `series_builder.py`, `suggestions_builder.py`; a fachada ficou com ~210 linhas e nenhuma função > 30 linhas. Constantes `ERP_GOALS_TTL_SECONDS`, `MONEY_DECIMALS`, `RATIO_DECIMALS`, `DIMENSION_SELLER/SUPPLIER`, `DETAIL_WINDOW_DAYS`. |
| R-5 | Router não usa mais `Date.today()`; `get_goals(year=None)` usa o relógio `America/Bahia` do serviço. |
| R-7 | `get_cities` devolve a idade real do cache. `SingleFlightCache`: slots com contagem de usuários (a evicção nunca descarta chave em carga ou com threads à espera, garantindo single-flight também na recarga), `clear()` durante carga não regrava valor obsoleto, sem travas órfãs de cargas com falha. |

Pendências fora do escopo desta rodada: `DASHBOARD_GCS_BUCKET` ainda não está em `--set-env-vars` do deploy (decisão do devops); criar o segredo `fitoherb-dashboard-pseudonym-key` no Secret Manager antes do próximo deploy; frontend precisa migrar a busca de clientes para o POST. R-2 (frontend), R-3, R-6 e R-8 não são backend.
