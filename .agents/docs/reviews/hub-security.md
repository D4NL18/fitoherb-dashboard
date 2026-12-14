# Parecer de Segurança — Hub por cargo, Fase 4a (fitoherb-sales-predictor)

> **Etapa:** 4, Auditoria de Segurança (Red Team), com reauditoria das correções
> **Branch:** `feat/hub-por-cargo`
> **Correções reauditadas:** `b9b30d7` (S-01), `ee24612` (S-02), `17b80e2` (S-03), `548e05c` (S-04), `e1dc897` (S-05), `9d1d78d` (S-06), `4550259` (S-08), `72f9a98` (B1), `590afdf` (S-07), `2430643` (docs), `6000223` (B3/S-08b)
> **Referências:** contrato `auth-hub.md` v1, `business_rules/hub.md` (P-200..P-209), ADR-012, `rules/security-anti-patterns.md`, parecer do repo irmão `fitoherb-ai/.agents/docs/reviews/hub-security.md`
> **Datas:** 1ª rodada 2026-12-10 (BLOQUEADO); 2ª rodada 2026-12-11 (BLOQUEADO por S-08b); 3ª rodada 2026-12-11 (**APROVADO**)

## Veredito (rodada 3): APROVADO

Na 3ª rodada, o bloqueante **S-08b** foi completamente resolvido no commit `6000223` sem reabrir spoofing de `X-Forwarded-For` (S-08a). No Cloud Run (`K_SERVICE`), `_lockout_key` utiliza exclusivamente o **último** IP válido de `X-Forwarded-For` (anexado pelo GFE e não forjável pelo atacante), isolando o lockout por cliente e impedindo DoS global no modo Basic. Quando não há chave segura de cliente (Cloud Run sem XFF válido ou fora do Cloud Run sem `PROXIES_CONFIAVEIS`), o middleware nunca retorna 429 global e aplica atraso progressivo (0,25 s a partir da 3ª falha até 2,0 s). O workflow `.github/workflows/deploy-cloud-run.yml` repassa `PROXIES_CONFIAVEIS` apenas quando a variável existe (`--update-env-vars` com delimitador `^;;^`), sem CIDR padrão nem `*`. Todos os achados bloqueantes (S-01..S-08b) estão fechados.

Histórico:
- 1ª rodada (2026-12-10): BLOQUEADO por S-01 (PyJWT 2.13.0 e header aninhado com 500), S-05 (CORS `*` com credenciais) e S-06 (sem CSRF).
- 2ª rodada (2026-12-11): BLOQUEADO por S-08b (lockout global no Basic no Cloud Run).

---

## 1. Achados e status

| ID | Severidade | Local | Correção aplicada / exigida | Verificação | Status |
|---|---|---|---|---|---|
| S-01 | Alta (era bloqueante) | `requirements.txt:20`; `src/core/hub_session.py:47`, `:199-222` | `PyJWT[crypto]==2.15.1`. `TOKEN_PARSE_ERRORS` (`PyJWTError`, `ValueError`, `TypeError`, `RecursionError`, `OverflowError`) vira 401 no header e no `decode`, e um header que não é dict também é recusado. | Header aninhado de 3.000 níveis: 401. `RecursionError`, `ValueError`, `TypeError` e `OverflowError` injetados no header e no `decode`: 401. A versão instalada passa no teste ≥ 2.15.1. | Corrigido |
| S-02 | Média | `hub_session.py:117-170` | `_last_attempt` limita a uma tentativa a cada 30 s, com sucesso ou falha. Chaves sem atualização há 24 h viram 503. | Uma semana com o JWKS fora do ar: 503. 50 requisições durante a queda geram no máximo 3 fetches, tanto com cache quanto em cold start. 200 `kid` aleatórios: no máximo 2 fetches. | Corrigido |
| S-03 | Média | `hub_session.py:161-192` | Um JWK com erro é ignorado sozinho (`except Exception`). `keys` que não é lista gera `InvalidJwksDocumentError`, tratado como falha de fetch. Um set vazio mantém as chaves anteriores. | `n` inválido, `n` numérico, `e` nulo: a chave boa continua aceita. `{"keys":5}`, `null`, dict, lista e string: 401/503, nunca 500. `keys: []` não derruba as sessões. | Corrigido |
| S-04 | Baixa | `hub_session.py:85-88`, `:234-243` | `is_secure_auth_url` aceita só `https`, com `http` liberado para localhost, e rejeita userinfo. JWKS ou issuer inseguro: 503, sem fetch. | `http://api...`, `http://169.254.169.254`, `file:///`: nenhum fetch. | Corrigido |
| S-05 | Alta (era bloqueante) | `src/api.py:80-88`; `src/core/cors.py` | Allowlist em `CORS_ORIGINS`, vazia por padrão (mesma origem). Configuração inválida derruba a inicialização. | `evil.example` não é refletido (simples e preflight). Rejeitados: `*`, `https://*.fitoherb.com.br`, `http://` remoto, `null`, userinfo, path, `*` misturado com origens válidas e `localhost` em produção. | Corrigido |
| S-06 | Alta (era bloqueante) | `src/core/auth.py` (`_violates_csrf_header`, `HubSessionASGIMiddleware`); `auth.interceptor.ts:34` | Com token vindo do cookie, métodos fora de `GET/HEAD/OPTIONS` exigem `X-Requested-With: XMLHttpRequest` exato; sem ele, 403 AUT-004. O SPA envia o header. | POST, PUT e DELETE com cookie sem o header: 403. Valores `xmlhttprequest`, `fetch`, vazio e `XMLHttpRequest ` (com espaço): 403. O valor correto passa. Bearer puro passa. Cookie + Bearer continua exigindo o header, porque o cookie tem precedência. | Corrigido |
| S-07 | Baixa | `deploy-cloud-run.yml:64-94`; `tasks/hub-corte-basic.md` | O padrão do deploy é `basic` até o corte, documentado em task própria. Com `hub`, o deploy só segue se o JWKS de produção responder 200 com chaves (`--proto '=https'`). | Valores desconhecidos de `AUTH_MODE` continuam caindo em hub, o que é falha fechada. | Corrigido (acompanhar a task) |
| S-08a | Baixa | `auth.py:92-104` | Sem par confiável, a chave do lockout é `scope["client"]`. Com par em `PROXIES_CONFIAVEIS`, é o **último** IP do XFF. | Trocar o primeiro IP do XFF não contorna mais o lockout (429 na 11ª tentativa). Um XFF forjado vindo de par não confiável é ignorado. | Corrigido |
| **S-08b** | Média (era bloqueante) | `src/core/auth.py:97-141`; `.github/workflows/deploy-cloud-run.yml:160-170`; `ADR-012` §2.13; `.env.example`; `tasks/hub-corte-basic.md` | `_lockout_key` usa `_last_forwarded_ip(headers)` (validado por `ipaddress.ip_address`) quando `K_SERVICE` está presente ou o par está em `PROXIES_CONFIAVEIS`; sem chave segura, retorna `None` e aplica apenas atraso progressivo (0,25 s..2,0 s), sem 429 global. Workflow repassa `PROXIES_CONFIAVEIS` apenas se definida (`--update-env-vars="^;;^..."`), sem CIDR hardcoded nem `*`. Docs proíbem `*` fora de dev e registram revisão obrigatória caso um HTTPS LB seja colocado na frente. | Testes em `tests/test_auth.py` (6 novos casos de lockout/atraso) + `tests/test_deploy_workflow_auth.py` + validação de edge cases (XFF vazio, vírgulas soltas, último hop malformado, IPv6, múltiplos hops, ausência de XFF no Cloud Run, `K_SERVICE` + `PROXIES_CONFIAVEIS`): atacante bloqueado por IP (429), ADMIN legítimo de outro IP recebe 200, XFF forjado no início não escapa do 429, sem XFF não há 429 global. | **Corrigido** |
| S-09 | Informativa | modo hub | Não há rate limit no modo hub. Com o S-02 corrigido, o risco é baixo. | 200 `kid` aleatórios: no máximo 2 fetches. | Aceito |

### Avaliação do desvio do S-08 (CIDR + prioridade do `PUBLIC_BASE_URL`)

- **Prioridade do `PUBLIC_BASE_URL` no `voltar`:** está correta e é mais segura que a versão anterior. Mesmo com `PROXIES_CONFIAVEIS` em `*`, `0.0.0.0/0` ou `10.0.0.0/8`, `X-Forwarded-Host: evil.example` é ignorado quando há `PUBLIC_BASE_URL`, que o deploy sempre define. Confiar no proxy para obter o IP do lockout não reabre o `voltar`.
- **CIDR:** `is_trusted_proxy` usa `ipaddress`. Entradas inválidas são ignoradas (falha fechada), um IP exato não casa por prefixo de string (`10.0.0.1` ≠ `10.0.0.10`), IPv6 funciona e um peer com espaço não casa. Ressalva: `*` ou `0.0.0.0/0` em `PROXIES_CONFIAVEIS` faria qualquer peer ser confiável. No Cloud Run o peer é sempre o proxy interno, então isso só seria explorável fora dele. Recomendação não bloqueante: documentar no `.env.example` que `*` é proibido fora de dev.
- **Último IP do XFF:** está correto para domain mapping, em que o GFE acrescenta o IP real no fim. Se um dia houver HTTPS LB na frente, o último IP passa a ser o do LB, e é preciso descontar um salto. Registrar isso na task de corte.

## 2. Verificações que continuam aprovadas

- Algoritmo: só RS256. `none`, `HS256`, `RS384`, `PS256` e `rs256` são recusados. Assinatura do atacante, `jku` e `jwk` embutidos: 401. Token acima de 8 KB: 401.
- Cargo: só `ADMIN` exato. `admin`, `ADMIN `, `USER`, `SELLER`, vazio, `null` e `["ADMIN"]` recebem 403 sem dados.
- `voltar`: `//evil`, `/%2F%2Fevil`, `/\evil` e `%0d%0a` sempre resultam em host `PUBLIC_BASE_URL`, todo percent-encoded.
- Isenção OIDC exata. `POST .../sync/`, `GET .../sync`, `.../sync2`, `/INTERNAL/...`, `PUT/POST /pricing/health`: 401. A ordem é isenção → token → cargo → CSRF, então o Scheduler não é afetado pelo S-06.
- Logs `src.*` sem token, assinatura, e-mail nem query. O log de JWK inválido traz só o `kid` truncado em 16 caracteres. O uvicorn roda com `--no-access-log`.
- SPA sem token em `localStorage`/`sessionStorage`.

## 3. Evidências

- Testes ofensivos (scratchpad, fora do repo, sem commit): `C:\Users\danie\AppData\Local\Temp\claude\s\649076314409\scratchpad\redteam-dashboard\test_redteam_dashboard_hub.py`.
  - 1ª rodada: com PyJWT 2.13.0, 26 failed e 40 passed.
  - Reauditoria (PyJWT 2.15.1): **88 passed e 1 failed** em 89 casos. Os 66 originais passam todos, confirmando o 66/66 do developer. O único que falha é o novo `test_basic_lockout_is_not_global_behind_shared_peer` (S-08b).
- Suítes de autenticação do repositório (`test_auth`, `test_hub_session`, `test_cors`, `test_deploy_workflow_auth`, `dashboard/test_auth_integration`): **137 passed** na Rodada 3 (em venv com `fastapi 0.167.0` e `PyJWT 2.15.1`).
- Validação SecOps de edge cases na Rodada 3 (`_last_forwarded_ip` e `_lockout_key`): XFF ausente, vazio, apenas vírgulas, último hop não-IP (`"198.51.100.7, lixo"` → `None`), primeiro hop lixo + último IP válido, IPv6 com normalização (`2001:0db8::0001` → `2001:db8::1`), vírgula final, `K_SERVICE` sem XFF (`None`), `K_SERVICE` com `PROXIES_CONFIAVEIS` não coincidente (usa último IP do XFF), fora do Cloud Run sem `PROXIES_CONFIAVEIS` (`None`).
- Observação informativa (não bloqueante): quando `PROXIES_CONFIAVEIS` é configurado explicitamente e casa com o par direto, `_lockout_key` faz fallback `or peer` se `X-Forwarded-For` estiver ausente. Aceito porque o GFE sempre anexa `X-Forwarded-For` em chamadas externas e `PROXIES_CONFIAVEIS` não tem valor padrão no deploy.
