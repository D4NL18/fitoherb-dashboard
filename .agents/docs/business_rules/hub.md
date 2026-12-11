# Regras de Negócio: Acesso ao Dashboard pelo Hub Fitoherb

> **Localização Mandatória:** `.agents/docs/business_rules/hub.md`
> **Responsável:** Desenvolvedor (Fase 4a do plano `hub-fitoherb`), regras derivadas da decisão do usuário de 2026-12-10
> **Referências:** `adr/ADR-012-sessao-do-hub-fitoherb.md`, contrato `auth-hub.md` v1 (repositório do hub)
> **Faixa:** `P-200..P-209` (P-174..P-199 reservados para o Dashboard de Vendas)

---

## 1. Contexto e Objetivo
- **Objetivo:** o dashboard (`dashboard.fitoherb.com.br`) deixa de ter login próprio e passa a aceitar só a sessão do Hub Fitoherb, restrita ao cargo ADMIN.
- **Atores:** ADMIN, USER e SELLER do site; Cloud Scheduler (rota interna OIDC).

---

## 2. Catálogo de Regras de Negócio (P-XXX)

### `P-200`: Só tokens RS256 válidos do hub
- **Declaração Mandatória:** O sistema DEVE aceitar só JWT `RS256` assinado por uma chave do JWKS de `AUTH_JWKS_URL`, com `iss = AUTH_ISSUER`, `aud = fitoherb`, `exp`, `iat` e `sub` presentes e `exp` no futuro (tolerância de 30 s). `alg` `none`, `HS256` ou qualquer outro é recusado.
- **Condições de Ativação:** toda requisição não isenta, com autenticação ativa (`ENVIRONMENT=production` ou `AUTH_REQUIRED=true`) e `AUTH_MODE=hub`.
- **Resultado Esperado:** o token vem do cookie `AUTH_COOKIE_NAME` (padrão `fh_access`) ou de `Authorization: Bearer`.
- **Exceção:** token ausente/inválido segue a P-202.

### `P-201`: Só o cargo ADMIN acessa o dashboard
- **Declaração Mandatória:** O sistema DEVE liberar a API e o SPA só quando a claim `role` for exatamente `ADMIN`.
- **Resultado Esperado:** USER, SELLER ou cargo ausente recebem `403` sem nenhum dado de negócio.
- **Exceção:** API: `403 {"error": "Sem acesso a este serviço. O Dashboard é exclusivo do cargo ADMIN.", "code": "AUT-002", "hubUrl"}`. Navegação: página "Sem acesso a este serviço" com link para `AUTH_HUB_URL` (padrão `https://fitoherb.com.br/admin`).

### `P-202`: Sem sessão válida, volta ao login do hub
- **Declaração Mandatória:** Sem token válido, navegação HTML (`GET`/`HEAD` com `Accept: text/html`, fora de `/api/` e `/internal/`) DEVE receber `302` para `{AUTH_LOGIN_URL}?voltar=<encodeURIComponent(URL completa pedida)>`; chamadas de API DEVEM receber `401 {"error": "Sessão ausente ou expirada. Entre pelo hub Fitoherb.", "code": "AUT-001", "loginUrl"}`.
- **Resultado Esperado:** o SPA, ao receber `401`, faz `window.location.assign(loginUrl + '?voltar=' + encodeURIComponent(location.href))` na mesma aba, uma vez só.

### `P-203`: Origem do `voltar` só de fonte confiável
- **Declaração Mandatória:** O sistema DEVE montar a origem pública do `voltar` a partir de `PUBLIC_BASE_URL`; só sem ela usa `X-Forwarded-Proto/Host`, e apenas quando o par direto estiver em `PROXIES_CONFIAVEIS` (IPs, CIDR ou `*`) e os valores forem válidos. Sem nenhuma das duas, redireciona ao login sem `voltar`. URL acima de 2.048 caracteres volta só para a raiz.

### `P-204`: `updatedBy` é a identidade validada
- **Declaração Mandatória:** O `updatedBy` das metas DEVE ser o `sub` (e-mail) do token validado (modo hub) ou o usuário do Basic (modo basic); sem autenticação ativa, `local`. Cabeçalhos da requisição não são relidos.

### `P-205`: Isenções mantidas
- **Declaração Mandatória:** `OPTIONS` (CORS), `GET /api/v1/pricing/health` e `POST /internal/v1/affinity-index/sync` (OIDC do Cloud Scheduler, método e caminho exatos) NÃO passam pela sessão do hub. Qualquer outro `/internal/*` exige sessão ADMIN.

### `P-206`: Basic só por flag
- **Declaração Mandatória:** O HTTP Basic (P-033) DEVE funcionar só com `AUTH_MODE=basic`. No app, padrão e qualquer valor desconhecido = `hub`. Em produção, `basic` gera log de aviso. Até o corte (`tasks/hub-corte-basic.md`), o deploy usa `basic` por padrão e não liga o `hub` sem o JWKS respondendo 200. O lockout do Basic usa o par direto ou, atrás de proxy confiável, o último IP do `X-Forwarded-For`.

### `P-207`: Nada de token, e-mail ou URL pedida em log
- **Declaração Mandatória:** Os logs da autenticação DEVEM registrar só o motivo técnico (`token_ausente`, `expirado`, `alg_recusado`…), nunca o token, o e-mail, o cargo do usuário ou a URL pedida com query.

### `P-208`: SPA sem token em JavaScript
- **Declaração Mandatória:** O SPA NÃO DEVE ler, gravar ou guardar o token; envia o cookie com `withCredentials: true` e `X-Requested-With: XMLHttpRequest`. `403 AUT-002` troca a tela inteira por "Sem acesso a este serviço" com link para o hub.
- **CSRF e CORS:** com token do cookie, `POST/PUT/PATCH/DELETE` sem `X-Requested-With: XMLHttpRequest` recebem `403 {"error": "Requisição recusada: cabeçalho X-Requested-With ausente.", "code": "AUT-004"}` (Bearer isento). CORS só para a allowlist `CORS_ORIGINS` (sem curinga, só https; localhost só em desenvolvimento).

### `P-209`: JWKS em cache e falha segura
- **Declaração Mandatória:** As chaves públicas DEVEM ficar em cache por 5 min, com no máximo 1 tentativa de fetch a cada 30 s (com sucesso ou falha) e validade máxima de 24 h sem atualização. `AUTH_JWKS_URL` e `AUTH_ISSUER` só `https://` (`http://` só em localhost). JWK malformado é ignorado; documento sem chaves válidas mantém as anteriores. Sem nenhuma chave válida, `503 {"code": "AUT-003"}` (sem redirecionar, para não criar loop).

---

## 3. Enquadramento LGPD & Privacidade

| Dado / Atributo | Classificação LGPD | Base Legal Aplicada | Finalidade Específica e Proporcional |
| :--- | :--- | :--- | :--- |
| `sub` (e-mail corporativo do ADMIN) em `updatedBy` das metas | Dado pessoal de colaborador | Legítimo interesse (Art. 7º, IX) | Auditoria de quem alterou a meta; visível só para ADMIN; não vai para log |
| `role` | Dado de cadastro funcional | Legítimo interesse (Art. 7º, IX) | Autorização de acesso; não é persistido |

---

## 4. Matriz de Cenários e Edge Cases

| ID | Cenário / Entrada | Comportamento Esperado | Código HTTP |
| :--- | :--- | :--- | :--- |
| C-01 | ADMIN com cookie `fh_access` válido | Acesso liberado | 200 |
| C-02 | USER ou SELLER com token válido | API: JSON AUT-002; navegação: página "Sem acesso" | 403 |
| C-03 | Sem cookie, chamada de API | JSON AUT-001 com `loginUrl` | 401 |
| C-04 | Sem cookie, navegação HTML para `/financeiro?mes=2026-11` | Redirect para o login com `voltar` da URL completa | 302 |
| C-05 | Assinatura forjada, `alg` none/HS256, expirado, `iss` de QA, `aud` errada, `kid` desconhecido | JSON AUT-001 / redirect | 401 / 302 |
| C-06 | `POST /internal/v1/affinity-index/sync` com OIDC | Isento; a rota valida o próprio OIDC | conforme a rota |
| C-07 | `AUTH_MODE=basic` | Basic com usuário/senha do ambiente | 200 / 401 / 429 |
| C-08 | JWKS fora do ar sem chave em cache | JSON AUT-003 / página simples | 503 |
| C-09 | `X-Forwarded-Host` de cliente não confiável | Ignorado; usa `PUBLIC_BASE_URL` | 302 |
| C-10 | `PUT` com cookie de ADMIN sem `X-Requested-With` | JSON AUT-004 | 403 |
| C-11 | Header do JWT muito aninhado / erro inesperado no parse | JSON AUT-001 | 401 |
| C-12 | JWKS fora do ar por mais de 24 h | JSON AUT-003 | 503 |
| C-13 | `Origin` fora de `CORS_ORIGINS` | Sem `Access-Control-Allow-Origin` | — |
