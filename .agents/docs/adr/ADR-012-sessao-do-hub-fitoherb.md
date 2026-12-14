# ADR-012: Sessão do Hub Fitoherb substitui o HTTP Basic do dashboard

> **Status:** Aceito
> **Data:** 2026-12-10
> **Autor:** Desenvolvedor (Fase 4a do plano `hub-fitoherb`), a partir da decisão do usuário de 2026-12-10
> **Localização Mandatória:** `.agents/docs/adr/ADR-012-sessao-do-hub-fitoherb.md`
> **Substitui:** a decisão de autenticação por HTTP Basic único (P-033; `src/core/auth.py`, citada nos ADR-002, ADR-003 e ADR-009 D8/DA-06). As demais decisões desses ADRs continuam valendo.
> **Contrato compartilhado:** `auth-hub.md` v1 (repositório do hub, `.agents/docs/api_contracts/auth-hub.md`). Regras: `business_rules/hub.md` (P-200..P-209).

---

## 1. Contexto do Problema
- O dashboard (`dashboard.fitoherb.com.br`) usava um único usuário/senha HTTP Basic compartilhado. Não havia identidade individual (o `updatedBy` das metas era o mesmo para todos), nem controle por cargo, nem saída do sistema.
- A Fitoherb passou a ter um hub de serviços em `fitoherb.com.br/admin`, com login único e cargos `ADMIN`, `USER` e `SELLER`. Decisão do usuário: o dashboard usa **somente** esse login e fica **restrito a ADMIN**.
- O backend do site (`api.fitoherb.com.br`) emite um JWT RS256 de 15 min no cookie `fh_access` (domínio-pai `fitoherb.com.br`, `HttpOnly`, `Secure`, `SameSite=Lax`) e publica a chave pública em `/.well-known/jwks.json`.

---

## 2. Decisão Arquitetural
1. **Middleware ASGI `AuthASGIMiddleware`** (`src/core/auth.py`) no lugar do `HTTPBasicAuthASGIMiddleware`. Seleciona o modo a cada requisição por `AUTH_MODE`:
   - `hub` (padrão; valor desconhecido também cai aqui, falha fechada): `HubSessionASGIMiddleware`.
   - `basic`: o middleware Basic anterior, intacto (desenvolvimento local e rollback temporário; log de aviso em produção).
   - Ambos só atuam com `ENVIRONMENT=production` ou `AUTH_REQUIRED=true`, como antes.
2. **Validação do token** (`src/core/hub_session.py`, PyJWT 2.15.1 com `cryptography`; qualquer erro de parse, inclusive `ValueError`/`TypeError`/`RecursionError`/`OverflowError`, vira 401): só `RS256` (o `alg` do header é conferido antes de buscar a chave; `none`/`HS256` recusados), `kid` obrigatório, `iss = AUTH_ISSUER`, `aud = fitoherb`, `exp`/`iat`/`sub` obrigatórios, tolerância de relógio de 30 s. O serviço só tem a chave pública: não consegue emitir tokens.
3. **JWKS** (`AUTH_JWKS_URL`, só `https://`; `http://` apenas em localhost; o mesmo vale para `AUTH_ISSUER`): cache em memória de 5 min por instância; `kid` desconhecido força atualização. **No máximo 1 tentativa de fetch a cada 30 s, com sucesso ou falha**, então nem `kid` aleatório nem a queda do JWKS viram um fetch por requisição. Falha, documento sem lista `keys` ou sem nenhuma chave válida mantêm as chaves anteriores; um JWK malformado é ignorado sem descartar os demais. As chaves valem no máximo **24 h** sem atualização. Sem chave válida: `503 AUT-003` (sem redirecionar, para não criar loop login ↔ serviço).
4. **Autorização** só pela claim `role == "ADMIN"` (nunca por authorities herdadas).
5. **Respostas** (sem nenhum dado de negócio):
   | Situação | Navegação HTML (`GET`/`HEAD` com `Accept: text/html`, fora de `/api/` e `/internal/`) | Chamada de API |
   |---|---|---|
   | Sem token / token inválido | `302` → `{AUTH_LOGIN_URL}?voltar=<encodeURIComponent(URL pedida)>` | `401 {"error","code":"AUT-001","loginUrl"}` + `WWW-Authenticate: Bearer` |
   | Token válido, cargo ≠ ADMIN | `403` página "Sem acesso a este serviço" com link para `AUTH_HUB_URL` | `403 {"error","code":"AUT-002","hubUrl"}` |
   | JWKS indisponível | `503` página simples | `503 {"error","code":"AUT-003"}` |
   | Escrita (`POST/PUT/PATCH/DELETE`) com token do cookie sem `X-Requested-With: XMLHttpRequest` | — | `403 {"error","code":"AUT-004"}` (Bearer isento) |
   Todas com `Cache-Control: no-store`.
6. **URL do `voltar`:** origem pública vem de `PUBLIC_BASE_URL`; só sem ela usa `X-Forwarded-Proto`/`X-Forwarded-Host`, e apenas quando o par direto está em `PROXIES_CONFIAVEIS` (IPs, redes CIDR ou `*`) e os valores passam na validação (esquema `http`/`https`, host `[A-Za-z0-9.-]` + porta). Sem nenhuma das duas, o redirect vai ao login sem `voltar` (o login segue para o hub). Caminho e query são os recebidos; acima de 2.048 caracteres volta só para a raiz.
7. **Isenções mantidas:** `OPTIONS` (CORS), `GET /api/v1/pricing/health` e `POST /internal/v1/affinity-index/sync` (OIDC do Cloud Scheduler, método e caminho exatos, ADR-009 DA-06).
8. **Identidade:** o middleware grava `request.state.auth_principal` (`user_id`, `role`, `method`). `dashboard/api/identity.py` usa só esse valor em `updatedBy` (o `sub`/e-mail no modo hub). Cabeçalhos não são relidos.
9. **SPA:** interceptor funcional com `withCredentials: true` e `X-Requested-With: XMLHttpRequest`; `401` → `window.location.assign(loginUrl + '?voltar=' + encodeURIComponent(location.href))` na mesma aba (uma vez); `403 AUT-002` → tela "Sem acesso a este serviço". O token nunca é lido nem guardado pelo JavaScript.
10. **Deploy:** o workflow passa `AUTH_MODE`, `AUTH_JWKS_URL`, `AUTH_ISSUER`, `AUTH_COOKIE_NAME`, `AUTH_LOGIN_URL`, `AUTH_HUB_URL` e `PUBLIC_BASE_URL` (públicos, sobrescrevíveis por variável do repositório). **`AUTH_MODE` tem padrão `basic` até o corte**; um passo antes do build cancela o deploy se o modo não for `basic` e o JWKS não responder 200 com chaves. A troca do padrão para `hub` é um commit separado (`tasks/hub-corte-basic.md`).
11. **CORS:** allowlist de `CORS_ORIGINS` (vazia por padrão: o SPA é servido na mesma origem e o `ng serve` usa proxy). Curinga, `http` remoto, caminho, query, fragmento e userinfo derrubam a inicialização; `localhost` só com `ENVIRONMENT` de desenvolvimento.
12. **CSRF (contrato §5):** com o token vindo do cookie, métodos que alteram estado exigem `X-Requested-With: XMLHttpRequest` (403 AUT-004). Bearer fica isento.
13. **Lockout do Basic (S-08/S-08b):** a chave identifica o cliente só quando isso é seguro, e nunca há 429 global:
    - par direto em `PROXIES_CONFIAVEIS`: último IP do `X-Forwarded-For` (o proxy acrescenta o IP real no fim; o início é do cliente);
    - Cloud Run (`K_SERVICE` presente) sem `PROXIES_CONFIAVEIS`: o par direto é o front-end do Google, compartilhado por todos; vale o **último** IP do `X-Forwarded-For`, que o Google acrescenta e o cliente não forja;
    - `PROXIES_CONFIAVEIS` configurada e par fora dela: conexão direta, vale o par;
    - sem chave segura (fora do Cloud Run sem `PROXIES_CONFIAVEIS`, ou Cloud Run sem `X-Forwarded-For`): sem lockout por chave; a partir da 3ª falha seguida, atraso progressivo de 0,25 s por falha, até 2 s. Um login correto zera a sequência.
    - **`*` em `PROXIES_CONFIAVEIS` é proibido fora de desenvolvimento** (faria `X-Forwarded-*` de qualquer cliente valer). O workflow não define faixa padrão: só repassa `vars.PROXIES_CONFIAVEIS` quando ela existir.
    - **Se um load balancer (ou outro proxy) for colocado na frente do Cloud Run, a regra do último IP muda:** o último salto passa a ser o do LB. Será preciso listar o LB em `PROXIES_CONFIAVEIS` e escolher o salto certo (o penúltimo, no caso do HTTPS LB do Google) antes de ligar o LB.

---

## 3. Alternativas Consideradas
1. **Manter o Basic e acrescentar o hub como link:** não resolve a identidade individual nem a restrição por cargo; mantém uma senha compartilhada.
2. **Validar o token chamando `GET /auth/me` do backend a cada requisição:** acopla a disponibilidade do dashboard à da API e adiciona latência em toda chamada; o JWKS em cache resolve com a chave pública.
3. **Segredo HS256 compartilhado:** quem valida também conseguiria emitir tokens de ADMIN. Descartado (contrato §1).
4. **Confiar sempre em `X-Forwarded-Host`:** permite montar `voltar` para outro host. O login já valida a allowlist, mas a origem segura evita depender só disso.

---

## 4. Consequências e Trade-offs
- **Pontos Positivos:**
  - Identidade individual (`updatedBy` com o e-mail do ADMIN) e acesso só por cargo ADMIN.
  - Nenhum segredo de login no dashboard; rotação de chave sem deploy (novo `kid` é buscado sozinho).
  - Navegação direta pela URL volta à mesma página depois do login (seção 3.1 do plano).
- **Pontos Negativos / Débito Técnico Aceito:**
  - **Dependência de deploy:** só funciona depois que `api.fitoherb.com.br` publicar o JWKS e emitir `fh_access` (Fases 0 e 1). Até lá o deploy usa `AUTH_MODE=basic` por padrão e o passo de verificação do JWKS impede ligar o hub antes da hora.
  - O lockout do Basic no Cloud Run depende do formato do `X-Forwarded-For` do Google (último salto = cliente). Sem `X-Forwarded-For` ou fora do Cloud Run sem proxy configurado, só há atraso progressivo, que desacelera mas não bloqueia força bruta distribuída. Aceito porque o Basic é só transitório (`tasks/hub-corte-basic.md`).
  - Sem lockout por IP no modo hub (força bruta em assinatura RS256 é inviável); o lockout continua no modo Basic.
  - Revogação não é imediata: um token já emitido vale até expirar (15 min).
  - `updatedBy` passa a guardar o e-mail corporativo do ADMIN (dado pessoal de colaborador) no objeto de metas do GCS e na resposta de `GET /goals`, visível só para ADMIN (ver `business_rules/hub.md` §3).
  - O limite de pedidos da F7 (`trend_insights/api/router.py::_caller_identifier`) ainda identifica pelo Basic ou IP; no modo hub cai no IP. Ajuste futuro: usar o `auth_principal`.
