# Parecer do Reviewer: Dashboard de Vendas (Etapa 4, Quality Gate)

> **Data:** 2026-12-10 · **Branch:** `feature/dashboard-vendas` (sem commit, sem troca de branch)
> **Escopo:** `src/modules/dashboard/`, `tests/dashboard/`, o acréscimo em `src/api.py`, `frontend/src/app/features/dashboard/` e os acréscimos do dashboard em `app.routes.ts`, `navbar.component.html`, `styles.scss`, `angular.json` e `package.json`.
> **Referências:** `business_rules/dashboard-vendas.md` (P-174..P-193), `api_contracts/dashboard-vendas.md` v1.1.0, `ADR-011`, rules globais e `.agents/rules/`.

## Veredito: APROVADO COM RESSALVAS

Havia uma divergência de contrato que quebrava a UI. Eu a corrigi (A-1). Não há bloqueio restante de segurança, SQL ou regra de negócio. As ressalvas abaixo devem ser tratadas antes do release, com destaque para R-1, R-2 e as condições CD-1/CD-2 do `privacy_officer`.

**Verificações executadas**
- `python -m pytest tests/dashboard -q`: 230 passed, antes e depois das correções.
- `npx ng build` em `frontend/`: sucesso, antes e depois. Há um aviso de orçamento do bundle inicial (587,45 kB contra 512 kB), sem relação clara com o dashboard (rota lazy). Veja R-8.
- Specs do frontend (karma): não executei.

## 1. O que foi corrigido por mim

| ID | Severidade | Arquivo | Correção |
| :--- | :---: | :--- | :--- |
| A-1 | **Alta** | `src/modules/dashboard/api/schemas.py:270-277` | `AbcCounts` tem os campos `A`, `B`, `C` e herda `alias_generator=to_camel`, que os serializava como `a`, `b`, `c`. O frontend lê `counts()[cls]` com `'A' \| 'B' \| 'C'` (`abc-table.component.ts:44,121`). Resultado: os contadores A/B/C da Curva ABC ficavam `undefined`. Desliguei o `alias_generator` só nessa classe, e as chaves agora saem como no contrato. O teste não pegava o erro porque só somava `counts.values()`. |
| A-1t | - | `tests/dashboard/test_api_contract.py:195` | Acrescentei `assert set(body["data"]["counts"]) == {"A", "B", "C"}`. |
| A-2 | Baixa | `frontend/.../models/dashboard.models.ts` | `CitiesData.topCity` estava tipado como `CityItem` (com `revenue`, `lat` e outros), mas o backend devolve só `{ city, uf, share }`. Criei a interface `TopCity`. |
| A-3 | Baixa | `frontend/.../models/dashboard.models.ts` | `OverviewGoal` não tinha `incomplete?: boolean`, campo que o backend envia (`GoalBlock.incomplete`, contrato §2.2). Acrescentei. |

## 2. Achados abertos (para o Desenvolvedor)

### Média

**R-1. `pacePerHour` tem semântica diferente no backend e no frontend**
- Backend: `domain/today.py:_pace_per_hour` devolve `0.0` antes das 08:30 e `projection18h = total`. O campo é `float`, nunca `null` (`schemas.py:84`, contrato §2.1).
- Frontend: `forecast-view.ts:50-53` (`resolveWorkdayState`) e `dashboard.models.ts:87` (`pacePerHour: number | null`) entendem `null` como "expediente não iniciado" ou "sem expediente".
- Efeito: os estados `NOT_STARTED` e `NO_WORKDAY` nunca ocorrem. Antes das 08:30 e em fim de semana ou feriado, o card mostra "Ritmo atual R$ 0/h", projeção igual ao total e "10 h restantes" (ou "0 h").
- Correção sugerida: derivar o estado de `status === 'NO_GOAL'` e `hoursLeft`, ou fazer o contrato devolver `pacePerHour = null` antes das 08:30. Isso exige decisão do arquiteto, por isso não alterei.

**R-2. Pendências do `privacy_officer` ainda abertas** (`privacy/dashboard-vendas.md` §4)
- CD-1 (Alta): a busca `q` de clientes, inclusive PF, vai na query string do GET e chega ao access log do uvicorn e ao log do Cloud Run. É mudança de contrato (POST com corpo ou filtro no cliente) mais `--no-access-log`.
- CD-2 (Média): `DASHBOARD_PSEUDONYM_KEY` não está provisionada. O fallback com chave fixa é "fail-open" quando `ENVIRONMENT != production`. `service/pseudonym.py:_resolve_key` emite um `logger.warning` por item pseudonimizado, até 200 por requisição.
- Confirmei na leitura do código: nenhum log traz PII, nenhum erro devolve `str(e)` ou stacktrace, e o auth não foi relaxado (`tests/dashboard/test_auth_integration.py`).

### Baixa

**R-3. Estado do modal de meta pode gerar falso 409** (`frontend/.../store/goal-editor.store.ts:121-135`, `:158`)
- `reset()` não limpa `version`. Se `getGoals` falhar ao trocar de mês, a versão do mês anterior é enviada como `expectedVersion` no `PUT`.

**R-4. `DashboardService` concentra responsabilidades** (`service/dashboard_service.py`, 442 linhas)
- Orquestração, séries, rankings, ABC, metas e sugestões estão na mesma classe, o que fere o SRP.
- `_suggestion_payload` (~35 linhas, dois loops) passa do limite de 30 linhas da regra de Clean Code.
- Números mágicos: `6 * 3600` (`_erp_goals`), `round(..., 2)` e `round(..., 4)` (`_suggestion_payload`), as strings `"SELLER"` e `"SUPPLIER"` em `get_rankings`.
- Sugestão: mover as sugestões de meta para um `suggestions_builder.py` e usar as constantes `MONEY_DECIMALS`, `RATIO_DECIMALS` e `TTL_CLOSED_PERIOD_SECONDS`.

**R-5. `GET /goals` usa o ano do relógio do servidor** (`api/router.py:144`)
- `Date.today().year` não usa `America/Bahia`. Perto da virada do ano em UTC, o padrão fica errado. O serviço já tem `self._now()`, e a decisão do padrão pertence a ele (a rota não deveria decidir).

**R-6. `/series` em `DIA` para métricas diferentes de `revenue`** (`dashboard_service.py:_build_series`)
- A janela atual tem 7 dias, e o `lastYear` vem de `last_year_range(SEMANA)`, que tem `weekday+1` dias e é alinhado por posição. Os pontos podem comparar dias de semana diferentes. O contrato diz "alinhado pela semana ISO", então está conforme, mas o rótulo na UI pode induzir ao erro.

**R-7. Detalhes menores**
- `get_cities` devolve `cache_age_seconds = 0` mesmo quando serve do cache.
- `SingleFlightCache._evict_if_full` (`cache.py:49`) pode descartar o lock de uma chave em carga e provocar carga duplicada (raro, sem corrupção).
- `ComparisonDelta.value: number` no TS, enquanto o backend declara `Optional[float]` (na prática nunca é nulo).
- `utils/goal-editor.ts` importa `formatDecimal` de `features/sales-trend/utils` (acoplamento entre features).
- `.scss` com larguras e alturas em `px` literais (`city-map`, `modal-shell`, `abc-table`); são dimensões de layout, não de cor ou espaçamento. `city-map.component.ts:47` tem a cor `#1D4528` como fallback.
- O mapa carrega tiles de `*.basemaps.cartocdn.com`: o navegador expõe IP e viewport a terceiros. Não há dado do sistema. Registrar no RIPD ou aceitar o risco.
- Fixtures (`ABEL`, `BIA`, `CARLA`) com valores que coincidem com a conciliação real (OBS-1 do `privacy_officer`).

**R-8. Orçamento do bundle inicial** (angular.json): 587,45 kB contra 512 kB. A rota do dashboard é lazy e o Leaflet usa `import()` dinâmico, então a causa está no restante do working tree. Verificar na integração.

## 3. Conferido sem ressalvas

- **Períodos "mesmo dia" (P-174..P-176):** `domain/periods.py` implementa semana de segunda até `D`, mês e ano até a data, `previous` com 31→último dia do mês anterior, `previous = null` em ANO, e YoY com 29/02→28/02 e semana ISO (W53 sem par usa a última semana). Coberto por `test_periods.py`.
- **ABC (P-186):** `classify_by_previous` classifica pelo acumulado ANTES do item. 79%→81% fica em A, e itens ≤ 0 são excluídos, com aritmética em centavos. `counts` e `total` independem de `q` e `cls`.
- **Meta (P-185):** `daily_goal` = (meta − faturado até ontem) / dias úteis restantes incluindo hoje, com mínimo 0. Meta da semana, do ano e `incomplete` estão corretos. A janela da meta (mês−1..mês+12) e o limite de R$ 100 mi são validados no domínio (DSH-002).
- **Previsão (P-187):** `faturado + aFaturar`, ritmo desde 08:00, sem extrapolar antes de 08:30, `hoursLeft` 0 depois das 18h, selo ≥100% / 80–99% / <80%, `NO_GOAL` em dia não útil e `ON_TRACK` com meta 0.
- **SQL:** todas as consultas são `SELECT` agregados e parametrizados (`?`). Só constantes do módulo são interpoladas e todas passam por `is_readonly_query`. O texto não usa `FORMAT`, `IIF`, `OFFSET/FETCH`, `TRY_CAST`, `CONCAT`, `EOMONTH` nem `DATEFROMPARTS`; `CAST(... AS date)` é aceito no 2008 R2 e já é usado em `analytics`. Não há N+1: uma consulta por conceito, em paralelo, com cache single-flight.
- **Contrato backend × frontend:** conferi por script todos os campos camelCase dos schemas Pydantic contra `dashboard.models.ts`; após A-1 e A-3, nenhum campo ficou sem par. Rotas, query params (`period`, `date`, `dimension`, `limit`, `offset`, `q`, `cls`, `year`), enums (`period`, `status`, `source`, `granularity`, `metric`, `cls`) e o corpo de erro `{ error, code, fields }` batem com `dashboard-api.service.ts` e `dashboard-error.ts`. O envelope `data`/`meta`, `AbcMeta` (`page`, `limit`, `totalItems`) e `meta.version` de `/goals` também.
- **Segurança:** o erro de validação vira DSH-001 apenas com nomes de campos. Exceções de domínio têm mensagem fixa. `from None` evita vazar a mensagem do driver. A entrada passa por Pydantic (`Literal`, `Enum`, `ge/le`, `pattern`, `min/max_length`). `localStorage` guarda só o limite de desconto (não é token). O `PUT` exige JSON. Não há `innerHTML` nem `bypassSecurityTrust*` no frontend.
- **Clean Code do frontend:** nenhum `any`. HTTP só em `dashboard-api.service.ts`. Formatação em pipes e utils; os componentes recebem dados prontos. Estado em `DashboardStore` e `GoalEditorStore`. Há skeletons, empty states, focus trap e `aria-label` nos controles.
- **Governança:** toda a documentação do dashboard está em `.agents/docs/` (regras, contrato, ADR-011, design plan, privacidade e tasks). Nenhum arquivo solto na raiz do repositório.
- **Git:** as mudanças ainda não estão commitadas (arquivos novos não rastreados). Ao commitar, usar Conventional Commits atômicos (backend, testes, frontend) com rastreio de P-174..P-193.
