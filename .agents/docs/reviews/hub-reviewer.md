# Parecer do Reviewer: Sessão do Hub Fitoherb no dashboard (Fase 4a)

> **Etapa:** 4 (Quality Gate) · **Branch:** `feat/hub-por-cargo`
> **Rodada 1 (2026-12-10):** `ef89b5e..e6cef55`, REPROVADO (B1, B2). Histórico na Parte B.
> **Rodada 2 (2026-12-11):** `b9b30d7..2430643` (10 commits do auto-healer), REPROVADO (B3). Histórico na Parte A.
> **Rodada 3 (2026-12-11):** `6000223` (correção B3/S-08b), **APROVADO**. Reavaliação abaixo.
> **Referências:** contrato `auth-hub.md` v1, plano `tasks/hub-fitoherb.md` (Fase 4 e seção 3.1), `ADR-012`, `business_rules/hub.md` (P-200..P-209), `tasks/hub-corte-basic.md`, regras em `~/.claude/rules/`

## Veredito (rodada 3): APROVADO

Todos os bloqueantes (B1, B2 e B3) estão resolvidos e cobertos por testes automatizados. A branch `feat/hub-por-cargo` está liberada para a Etapa 5 (Release / PR).

---

# Parte R3: Rodada 3 (`6000223`)

## R3.1 Reavaliação do bloqueante B3

| ID | Situação | Evidência |
|---|---|---|
| B3 (lockout global do Basic no Cloud Run) | **Resolvido** | `src/core/auth.py:97-141`: `_lockout_key` usa `_last_forwarded_ip(headers)` (validado com `ipaddress.ip_address`) quando `K_SERVICE` está presente (Cloud Run) ou quando o par direto está em `PROXIES_CONFIAVEIS`. Sem XFF válido ou fora do Cloud Run sem `PROXIES_CONFIAVEIS`, retorna `None` e aplica apenas atraso progressivo (`0,25 s` a partir da 3ª falha seguida, teto `2,0 s`, zerado em login válido) — nunca gera 429 global. `.github/workflows/deploy-cloud-run.yml:160-170`: passo dedicado `Repassar PROXIES_CONFIAVEIS (so se definida)` após o deploy principal com `--update-env-vars="^;;^PROXIES_CONFIAVEIS=${PROXIES_CONFIAVEIS}"`, sem CIDR hardcoded e sem `*`. Documentação atualizada em `ADR-012` (§2.13 e §4), `.env.example` e `tasks/hub-corte-basic.md` (incluindo ressalva de revisão caso seja adicionado HTTPS LB à frente do Cloud Run). |

## R3.2 Validação executada (`61cc03d`)

- **Python — suítes de autenticação/CORS/workflow** (`test_auth.py`, `test_deploy_workflow_auth.py`, `test_hub_session.py`, `dashboard/test_auth_integration.py`, `test_cors.py`): **137 passed** (venv temporário com `fastapi 0.167.0` e `PyJWT 2.15.1`, alinhado ao `requirements.txt`).
- **Python — suíte completa (`pytest -q`):** **1771 passed, 2 failed** (as 2 falhas são exclusivamente `tests/finance/test_finance_ai_classifier.py` por ausência do plugin `pytest-asyncio` no ambiente global; zero falhas em autenticação ou regressões).
- **Frontend Angular (`frontend/`):**
  - `npm run build`: **sucesso** (`dist/frontend` gerado em 11s; apenas warnings pré-existentes de optional chaining em `trend-insight-panel.component.ts` e budget inicial).
  - `npx ng test --watch=false --browsers=ChromeHeadless`: **590 specs — 584 SUCCESS, 6 FAILED**, exatamente as mesmas 6 falhas pré-existentes da `origin/main` (5 `ChurnPageComponent`, 1 `NewProductPageComponent`).
- **Governança:** Conventional Commit com rastreabilidade `P-203, P-206` em `6000223`; documentação mantida estritamente em `.agents/docs/`.
- **Não bloqueantes:** os 8 itens registrados nas Rodadas 1 e 2 permanecem como dívida técnica opcional (nenhum bloqueia o merge).

**Encaminhamento:** aprovado no Quality Gate; seguir para a Etapa 5 (Release / DevOps).

---

# Parte A: Rodada 2 (histórico, `b9b30d7..2430643`)

## A.1 Bloqueantes da rodada 1

| ID | Situação | Evidência |
|---|---|---|
| B1 (deploy em `hub` sem JWKS) | **Resolvido** | `deploy-cloud-run.yml:68`: `AUTH_MODE: ${{ vars.AUTH_MODE \|\| 'basic' }}` no `env` do job. O passo "Verificar JWKS do hub" (`:82-94`) roda antes do build e cancela o deploy se o modo não for `basic` e o JWKS não responder 200 com `keys` (`--proto '=https'`). Guardado por `tests/test_deploy_workflow_auth.py`. O corte está planejado em `tasks/hub-corte-basic.md` como commit separado `feat(ci)!`. Nenhuma variável apagada: as 11 originais e as 7 do hub continuam em `--set-env-vars`. |
| B2 (refetch do JWKS em série) | **Resolvido** | `hub_session.py`: `_last_attempt` limita a 1 tentativa a cada 30 s, com sucesso ou falha, checada também dentro do lock; chaves mantidas por até 24 h (`JWKS_MAX_AGE_SECONDS`). Repeti a sonda da rodada 1 (20 `get_key` concorrentes com o JWKS fora): 1 fetch. |

## A.2 Bloqueante novo

### B3. O lockout do Basic passa a ser global no Cloud Run (`src/core/auth.py:92-104`, commit `4550259`, S-08)

```python
peer = str(client[0]) if client and len(client) >= 1 and client[0] else None
if is_trusted_proxy(peer, HubAuthSettings.from_env().trusted_proxies):
    ...  # último IP do X-Forwarded-For
return peer or "unknown"
```

- **Antes:** a chave era o **primeiro** IP do `X-Forwarded-For`. Ele é forjável (o atacante troca o IP e contorna o lockout), mas cada cliente legítimo tinha o próprio balde.
- **Agora:** sem `PROXIES_CONFIAVEIS`, a chave é o par direto da conexão. No Cloud Run, o uvicorn (`Dockerfile:53`, sem `--proxy-headers` configurado para esse par) vê o front-end do Google como par. Esse endereço é o mesmo para todas as requisições, normalmente na faixa link-local `169.254.0.0/16`. Resultado: **10 falhas de qualquer pessoa em 5 min bloqueiam o Basic de todos** (429). Isso é um DoS trivial do único login de produção até o corte.
- **A mitigação do ADR não funciona como está:** o ADR-012 §4 (linha 61) aceita o risco e manda "configurar `PROXIES_CONFIAVEIS`". Mas o workflow não envia essa variável, e `--set-env-vars` **substitui** todo o conjunto. Uma variável criada à mão no Cloud Run some no deploy seguinte.
- **Correção (padrão seguro recomendado):**
  1. **No workflow** (`deploy-cloud-run.yml`, `env` do job e `--set-env-vars`): `PROXIES_CONFIAVEIS: ${{ vars.PROXIES_CONFIAVEIS || '169.254.0.0/16' }}`. Se o par for o GFE, a chave vira o **último** IP do XFF, que o próprio Google acrescenta (com domain mapping ou URL `run.app` não há outro proxy depois dele), então não é forjável pelo cliente. Se o par não estiver na faixa, o comportamento fica igual ao de hoje (par direto), sem piora. `PUBLIC_BASE_URL` continua definido, então confiar no proxy **não** abre o `X-Forwarded-Host` no `voltar` (`public_origin` dá prioridade a `PUBLIC_BASE_URL`). Para mais de uma faixa, usar um delimitador alternativo do gcloud (`^;;^`), porque a lista tem vírgula.
  2. **No código** (defesa em profundidade): em `_extract_client_ip`, quando `K_SERVICE` existir (variável que o Cloud Run injeta) e `PROXIES_CONFIAVEIS` estiver vazio, usar o último IP do XFF em vez do par. Assim, mesmo sem a variável, o balde é por cliente.
  3. **Testes:** um caso com `K_SERVICE` definido, par `169.254.1.1` e XFF `forjado, 203.0.113.7` (chave = `203.0.113.7`, e 10 falhas de outro IP não bloqueiam este) e um teste em `test_deploy_workflow_auth.py` exigindo `PROXIES_CONFIAVEIS` no `--set-env-vars`.
  4. Atualizar o ADR-012 §4 (remover o débito "10 falhas bloqueiam o Basic de todos") e o `.env.example`.
  - Atrás de um HTTPS Load Balancer externo, o IP real fica no **penúltimo** hop. Hoje o dashboard usa domain mapping (`devops/migracao-fitoherb-dashboard.md`), então isso não se aplica. Registrar no ADR para o caso de migrar.
  - Antes do merge, o DevOps deve confirmar a faixa do par direto numa revisão de teste. Registrar só que o par está na faixa, sem gravar o IP em log.

## A.3 Karma: 589 → 1028 specs

**Sem duplicação nem `include` errado.** `tsconfig.spec.json` continua com `src/**/*.spec.ts`. `angular.json`, `karma.conf.js` e `tsconfig.spec.json` não foram alterados na branch. Há 57 arquivos `.spec.ts`, todos versionados, e nenhum fora de `src/`. O único spec novo da rodada é `auth.interceptor.spec.ts` (+1 `it`, X-Requested-With). Rodei `ng test --watch=false` em `2430643`: **590 specs (589 + 1), 584 SUCCESS, 6 FAILED**, as mesmas 6 da `origin/main` (5 `ChurnPageComponent` e 1 `NewProductPageComponent`). O "1028" não se reproduz. Provável artefato de execução: dois `ng test` simultâneos ou em modo watch compartilhando o mesmo Chrome ou porta somam os contadores. Pedir ao executor que rode sempre com `--watch=false`, uma instância por vez.

## A.4 pytest

`2430643`: **1756 passed, 10 failed, 2 errors**. As falhas e erros têm exatamente os mesmos nomes da `origin/main` (`test_api.py` 5, `test_database.py` 3, `test_dynamic_sku_pricing.py` 2, `test_meta_tuner.py` 2 erros), todos dependentes de banco ou `.env`. Nenhuma regressão.

## A.5 Demais correções do auto-healer (revisadas, sem achado bloqueante)

- `b9b30d7` (S-01): erros de parse fora do PyJWT (`ValueError`, `TypeError`, `RecursionError`, `OverflowError`) agora viram 401, não 500. OK.
- `17b80e2` (S-03): JWK malformado isolado; JWKS vazio mantém as chaves anteriores. OK. O log traz `kid[:16]`, que não é dado pessoal.
- `548e05c` (S-04): JWKS e issuer só `https` (`http` só em localhost); configuração insegura dá 503 com log. OK.
- `e1dc897` (S-05): CORS sai de `"*"` com credenciais para a allowlist `CORS_ORIGINS`, validada na inicialização. Confirmei que o SPA chama a API por caminho relativo (mesma origem), então a lista vazia não quebra produção. OK.
- `9d1d78d` (S-06): `X-Requested-With: XMLHttpRequest` exigido em escrita autenticada por cookie (403 AUT-004), e o interceptor envia o cabeçalho. Está de acordo com o contrato §5. OK.
- Commits em Conventional Commits com `P-XXX`. Docs novos só em `.agents/docs/` (`tasks/hub-corte-basic.md`, ADR e regras atualizados).

## A.6 Não bloqueantes da rodada 1 (7): 0 corrigidos, 7 em aberto

| # | Item | Situação |
|---|---|---|
| 1 | SRP de `src/core/auth.py` | Em aberto; o arquivo cresceu de 352 para 387 linhas (CSRF entrou no mesmo arquivo) |
| 2 | `_caller_identifier` da F7 lê Basic não validado (`trend_insights/api/router.py:51-59`) | Em aberto |
| 3 | Fixtures importadas de `tests.test_hub_session` (`tests/dashboard/test_auth_integration.py:7`) | Em aberto |
| 4 | Commit só de testes antes da implementação | Não se aplica mais (histórico); manter a orientação |
| 5 | `GLOSSARY.md` sem os termos do hub | Em aberto |
| 6 | `redirectStarted` como variável de módulo no interceptor | Em aberto |
| 7 | Comentário em `test_api_contract.py:236` | Em aberto |

Não bloqueante novo (8): `HubAuthSettings.from_env()` é lido a cada falha do Basic em `_extract_client_ip` só para obter os proxies. É barato, mas acopla o Basic às configurações do hub. Sugestão: uma função `trusted_proxies_from_env()` própria.

**Encaminhamento:** devolver ao Desenvolvedor só para B3 (workflow, fallback por `K_SERVICE`, testes e ADR). Depois, o Reviewer reavalia só o B3.

---

# Parte B: Rodada 1 (histórico, 2026-12-10, `ef89b5e..e6cef55`)

## 1. Bloqueantes

### B1. Um merge hoje derruba o dashboard em produção (`.github/workflows/deploy-cloud-run.yml:113`)

```yaml
AUTH_MODE: ${{ vars.AUTH_MODE || 'hub' }}
```

- **Com que valor faria deploy hoje:** `hub`. `gh variable list` mostra só `CLOUD_RUN_SERVICE`, `DASHBOARD_GCS_BUCKET`, `GAR_REPOSITORY`, `GCP_PROJECT_ID` e `GCP_REGION`. **Não existe** `AUTH_MODE` no repositório. O job `build-and-deploy` roda em todo push na `main` (`if: github.ref == 'refs/heads/main' && github.event_name != 'pull_request'`).
- **Derruba produção?** Sim. Em 2026-12-10, `api.fitoherb.com.br` não resolve no DNS (NXDOMAIN; `curl` no JWKS retorna `000`). As Fases 0 e 1 não foram entregues. Depois do deploy:
  - navegação sem cookie: `302` para `https://fitoherb.com.br/login?voltar=...`. O login atual não emite `fh_access` no domínio-pai nem trata `voltar`, então o usuário nunca volta ao dashboard;
  - chamadas de API: `401 AUT-001`. Com qualquer cookie presente, o resultado é `503 AUT-003`, porque o JWKS é inacessível;
  - o Basic deixa de funcionar porque o modo dele não está ativo. Ninguém acessa o dashboard.
- **Contradição interna:** o ADR-012 §4 e o `STATE.md` dizem que, até a infraestrutura existir, o deploy "deve usar `AUTH_MODE=basic` (variável do repositório)". Essa salvaguarda depende de um passo manual que não foi feito e que o código não garante. O deploy falha aberto para indisponibilidade.
- **Correção (escolher uma):**
  1. Trocar o padrão do workflow para `${{ vars.AUTH_MODE || 'basic' }}` e mudar para `hub` num commit próprio, depois que o JWKS de produção estiver no ar. Essa é a recomendação.
  2. Ou manter `hub` e adicionar, antes do `gcloud run deploy`, um passo que falhe o job quando `AUTH_MODE=hub` e `curl -fsS --max-time 5 "$AUTH_JWKS_URL"` não retornar um JWKS com `keys`.
  Em qualquer caso, criar `AUTH_MODE=basic` em Variables antes do merge, como defesa extra.
- **Apaga alguma variável existente?** Não. As 11 variáveis de `--set-env-vars` da `origin/main` continuam iguais e na mesma ordem, e foram acrescentadas 7 (`AUTH_MODE`, `AUTH_JWKS_URL`, `AUTH_ISSUER`, `AUTH_COOKIE_NAME`, `AUTH_LOGIN_URL`, `AUTH_HUB_URL`, `PUBLIC_BASE_URL`). `--set-secrets` não mudou, então o rollback para Basic continua possível. Observação que já existia antes desta branch: `--set-env-vars` substitui todo o conjunto, então variáveis criadas à mão no console somem a cada deploy. Isso inclui `PROXIES_CONFIAVEIS`, que o workflow não envia. As variáveis da F7 são recolocadas pelo passo seguinte.

### B2. Com o JWKS fora do ar e chaves em cache, toda requisição refaz o fetch em série (`src/core/hub_session.py:134-138`)

```python
except Exception as exc:
    logger.warning(...)
    if not self._keys:
        raise SessionKeysUnavailableError() from exc
    return  # mantém as chaves anteriores até o próximo ciclo
```

- `_fetched_at` não é atualizado quando o fetch falha. Depois dos 5 min de cache (`hub_session.py:118`), **toda** requisição entra em `_refresh`, espera o `asyncio.Lock` e tenta o fetch de novo, com timeout de 3 s.
- Reproduzido: 20 `get_key` concorrentes com o JWKS em falha geraram **20 fetches em série**. Com o timeout real de 3 s e `--concurrency=80`, a 80ª requisição espera cerca de 240 s e estoura o `--timeout=300`. Uma queda do JWKS vira indisponibilidade do dashboard, o que contradiz o P-209 e o ADR-012 §2.3 ("Falha de rede mantém as chaves já carregadas").
- **Correção:** quando o fetch falhar e houver chaves, registrar uma tentativa recente (por exemplo, `self._fetched_at = now - JWKS_CACHE_SECONDS + JWKS_UNKNOWN_KID_REFETCH_INTERVAL_SECONDS`, ou um campo `_retry_after`) para tentar de novo no máximo a cada 30 s. Adicionar um teste em `tests/test_hub_session.py` com N chamadas concorrentes depois da expiração e o fetcher falhando, exigindo `calls == 1`.

---

## 2. Não bloqueantes (7)

1. **SRP em `src/core/auth.py` (352 linhas):** o arquivo reúne o Basic, a sessão do hub, o seletor de modo e dois templates HTML (`:192-210`). Sugestão: mover `HubSessionASGIMiddleware` e as páginas para `src/core/hub_middleware.py` (ou `templates/`) e deixar `auth.py` só com o seletor e o Basic.
2. **Limite da F7 burlável por ADMIN** (`src/modules/trend_insights/api/router.py:51-59`): `_caller_identifier` ainda decodifica um `Authorization: Basic` **não validado**. No modo hub, o middleware só lê `Bearer`, então um ADMIN com cookie pode mandar `Basic <qualquer>` e ganhar um bucket novo por requisição. O risco é limitado (só ADMIN; os tetos de orçamento diário e mensal continuam valendo). O ADR registra só o caso do IP. Correção: usar `request.state.auth_principal.user_id`.
3. **Fixtures importadas de outro módulo de teste** (`tests/dashboard/test_auth_integration.py:7`, `from tests.test_hub_session import _cookie, _token, hub_env`): mover `hub_env`, `_token` e `_cookie` para `tests/conftest.py`.
4. **Commit de testes antes da implementação** (`ef89b5e`): a `main` não fica quebrada porque o merge é em conjunto, mas o commit isolado tem testes vermelhos e atrapalha o `git bisect`. Para as próximas entregas, juntar teste e implementação no mesmo commit atômico.
5. **Glossário:** `.agents/docs/GLOSSARY.md` não tem os termos novos ("Hub Fitoherb", "sessão do hub", cargo `ADMIN`/`USER`/`SELLER`, `updatedBy`). Acrescentar para manter a linguagem ubíqua.
6. **Estado do redirect no SPA** (`frontend/src/app/core/auth/auth.interceptor.ts:23`): `redirectStarted` é uma variável de módulo, e por isso o teste precisa de `resetAuthRedirectForTesting`. Funciona, mas um `signal` num serviço `providedIn: 'root'` (como o `AccessDeniedService`) seria mais coerente com as regras de estado do frontend.
7. **`test_api_contract.py:236-237`:** a asserção passou de `"diretoria"` para `"local"`. O teste continua válido, mas deixou de cobrir que o `updatedBy` grava a identidade autenticada. Essa cobertura agora está em `test_hub_session.py::test_updated_by_usa_o_email_do_token`, então basta citar o teste no comentário.

---

## 3. Conformidade

| Item | Resultado |
|---|---|
| Contrato §1 (RS256 com `kid`, `iss`, `aud=fitoherb`, `sub`, `exp`/`iat`, autorização só pela claim `role`) | OK (`hub_session.py:157-193`; `alg` conferido antes de buscar a chave; `none` e HS256 recusados) |
| Contrato §2 (JWKS com cache de 5 min, refetch em `kid` desconhecido) | OK, com limite de 1 refetch a cada 30 s. Ver B2 para o caso de falha |
| Contrato §3 (cookie `AUTH_COOKIE_NAME` e depois `Bearer`) | OK (`auth.py:224-235`) |
| Contrato §6 e plano §3.1 (302 com `voltar=encodeURIComponent(URL completa)` em navegação; 401 em API e o SPA faz `location.assign` na mesma aba; 403 "Sem acesso" com link para `/admin`, sem dados) | OK. Origem do `voltar` só de `PUBLIC_BASE_URL` ou de proxy confiável; URL com mais de 2.048 caracteres volta à raiz; 503 sem redirect evita loop |
| Plano Fase 4 itens 1-6 (isenções `OPTIONS`, health e OIDC do Scheduler; `updatedBy` = e-mail; Basic só por flag; interceptor; testes ADMIN/USER/SELLER/QA/OIDC) | OK |
| LGPD / logs (P-207) | OK: os logs registram só o motivo; há teste com `caplog` (`test_nenhum_token_email_ou_url_em_log`) |
| Segurança (token fora do JS, sem stack trace, entrada validada) | OK: `withCredentials`, nenhuma leitura de token no SPA; `safeExternalUrl` filtra `loginUrl` e `hubUrl` |
| Formato de erro (`{"error","code"}` com `AUT-00X`) | OK, igual ao `DSH-00X` existente |
| Documentação só em `.agents/docs/` | OK (ADR-012, `business_rules/hub.md`, `STATE.md`). Na raiz, só `.env.example` e `requirements.txt` (arquivos de configuração, não documentação) |
| Conventional Commits | OK nos 7 commits (`test`, `feat!` com rodapé `BREAKING CHANGE`, `feat`, `ci`, `docs`), todos com `P-XXX` |
| Dados reais versionados | Nenhum. Chaves RSA geradas em tempo de teste; domínios `*.example`; e-mails sintéticos; `.env.example` só com placeholders |

## 4. Falhas de teste já existentes (comparação com `origin/main` em worktree temporário, removido depois)

**Conclusão: as falhas já existiam antes desta branch. Nenhuma regressão.**

| Suíte | `origin/main` (`3610369`) | `feat/hub-por-cargo` (`e6cef55`) |
|---|---|---|
| pytest | 1632 passed, 10 failed, 2 errors | 1674 passed (+42 novos), 10 failed, 2 errors |
| Karma | 576 SUCCESS, 6 FAILED (582) | 583 SUCCESS, 6 FAILED (589, +7 novos) |

- **pytest:** as 10 falhas e os 2 erros têm os mesmos nomes nas duas árvores: `test_api.py` (5), `test_database.py` (3), `test_dynamic_sku_pricing.py` (2) e `test_meta_tuner.py` (2 erros). Todos dependem de banco ou `.env`, que não existem localmente. Na primeira rodada, a branch teve uma 11ª falha, `tests/sales_trend/test_performance.py::test_performance_2500_skus_and_150_suppliers`, por concorrência de CPU (as duas suítes rodavam em paralelo). Rodando sozinho na branch, o teste passou 2 de 2 vezes (cerca de 3,1 s). É instabilidade do ambiente, não regressão.
- **Karma:** as 6 specs que falham têm os mesmos nomes nas duas árvores: 5 de `ChurnPageComponent` e 1 de `NewProductPageComponent` (NEW-001). Nenhuma toca autenticação. As 7 specs novas do interceptor passam.

---

**Encaminhamento:** devolver ao Desenvolvedor para corrigir B1 e B2 (com teste). Depois disso, o Reviewer reavalia só esses dois pontos.
