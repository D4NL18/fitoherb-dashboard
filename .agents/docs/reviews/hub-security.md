# Parecer de Segurança — Hub por cargo, Fase 4a (fitoherb-sales-predictor)

> **Etapa:** 4, Auditoria de Segurança (Red Team), com reauditoria das correções
> **Branch:** `feat/hub-por-cargo`
> **Correções reauditadas:** `b9b30d7` (S-01), `ee24612` (S-02), `17b80e2` (S-03), `548e05c` (S-04), `e1dc897` (S-05), `9d1d78d` (S-06), `4550259` (S-08), `72f9a98` (B1), `590afdf` (S-07), `2430643` (docs)
> **Referências:** contrato `auth-hub.md` v1, `business_rules/hub.md` (P-200..P-209), ADR-012, `rules/security-anti-patterns.md`, parecer do repo irmão `fitoherb-ai/.agents/docs/reviews/hub-security.md`
> **Datas:** 1ª rodada 2026-12-10 (BLOQUEADO); reauditoria 2026-12-11

## Veredito: BLOQUEADO

Na reauditoria, de S-01 a S-07 estão corrigidos e verificados com testes ofensivos. Os 66 casos originais passam e os 23 novos também passam, exceto um. O que segura a release é o **S-08b**, uma regressão de disponibilidade que a própria correção do S-08 trouxe. O deploy publica `AUTH_MODE=basic`, que é o modo de produção até o corte, e não define `PROXIES_CONFIAVEIS`. Com isso, o lockout do Basic usa como chave o par direto do Cloud Run, compartilhado por todos os clientes. **Qualquer pessoa na internet bloqueia o login de todos** com 10 tentativas erradas a cada 5 minutos. O ADR-012 (linha 61) registra o efeito, mas deixa a correção "a confirmar pelo DevOps". A correção é pequena e precisa entrar antes do merge.

Histórico da 1ª rodada: BLOQUEADO por S-01 (PyJWT 2.13.0 e header aninhado com 500), S-05 (CORS `*` com credenciais) e S-06 (sem CSRF).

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
| **S-08b** | **Média (bloqueante, regressão)** | `.github/workflows/deploy-cloud-run.yml:158` (`PROXIES_CONFIAVEIS` ausente); `auth.py:92-104` | **Lockout global no modo basic.** No Cloud Run com domain mapping, sem LB (`devops/migracao-fitoherb-dashboard.md`), o uvicorn vê o proxy interno do Cloud Run como par direto. O uvicorn não está em `FORWARDED_ALLOW_IPS`, então `scope["client"]` não é reescrito. Sem `PROXIES_CONFIAVEIS`, todos compartilham a mesma chave. **Correção exigida:** publicar `PROXIES_CONFIAVEIS` no `--set-env-vars` do deploy com a faixa CIDR do par do Cloud Run, que deve ser confirmada antes registrando uma vez o par direto. A faixa esperada é link-local `169.254.0.0/16`, e um `/16` interno da Google não é alcançável pelo cliente. Acrescentar o caso a `tests/test_deploy_workflow_auth.py`. Se o DevOps não puder confirmar a faixa antes do merge, a alternativa aceitável é, no modo basic e sem `PROXIES_CONFIAVEIS`, não bloquear por IP e responder só com atraso progressivo, sem 429 global. | Teste `test_basic_lockout_is_not_global_behind_shared_peer`: 10 falhas vindas de um IP fazem o ADMIN legítimo, de outro IP, receber **429**. | **Aberto** |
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
- Suítes de autenticação do repositório (`test_auth`, `test_hub_session`, `test_cors`, `test_deploy_workflow_auth`, `dashboard/test_auth_integration`): **132 passed**.
- Para liberar: com `PROXIES_CONFIAVEIS` publicado no deploy (ou com a alternativa sem 429 global), rodar de novo o caso S-08b, que deve dar 200 para o ADMIN de outro IP.
