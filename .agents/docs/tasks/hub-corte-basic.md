# Entidade / Feature: Corte do HTTP Basic do dashboard (sessão do Hub Fitoherb)

Planejamento da virada definitiva do dashboard para a sessão do hub (ADR-012, P-206) e da remoção do modo Basic. Origem: parecer de segurança S-07 da Fase 4a (`.agents/docs/reviews/hub-security.md`).

## 1. Dúvidas Resolvidas (Especificação)
- **Dúvida:** O deploy pode ligar o modo `hub` agora?
  - **Decisão:** Não. O workflow usa `AUTH_MODE=basic` por padrão até o JWKS de produção existir (Fases 0 e 1 do hub). O passo "Verificar JWKS do hub" cancela o deploy se o modo for `hub` sem JWKS respondendo 200 (B1).
- **Dúvida:** Quem troca o padrão para `hub`?
  - **Decisão:** Um commit separado, só depois de cumpridos os pré-requisitos da Tarefa 1.

---

## 2. Tarefas e Etapas de Desenvolvimento

### Tarefa 1: Virar o dashboard para `AUTH_MODE=hub` em produção

**Descritivo Detalhado:**
Com `api.fitoherb.com.br` publicando o JWKS e o login do site emitindo `fh_access` no domínio-pai e tratando `?voltar=`, trocar o padrão do workflow para `hub`.

**Critérios de Aceite:**
- [ ] `curl -fsS https://api.fitoherb.com.br/.well-known/jwks.json` retorna 200 com `keys` RS256 (Fase 0/1 do hub).
- [ ] Login em `https://fitoherb.com.br/login?voltar=https%3A%2F%2Fdashboard.fitoherb.com.br%2F` volta ao dashboard com `fh_access` válido (Fase 2 do hub).
- [ ] ADMIN entra; USER e SELLER veem "Sem acesso a este serviço".

**Etapas de Execução (Checklist Técnico):**
- [ ] **Etapa 1:** Commit próprio `feat(ci)!:` trocando `${{ vars.AUTH_MODE || 'basic' }}` por `${{ vars.AUTH_MODE || 'hub' }}` em `.github/workflows/deploy-cloud-run.yml` e ajustando `tests/test_deploy_workflow_auth.py`.
  - *Descritivo:* O passo de verificação do JWKS continua antes do build.
- [ ] **Etapa 2:** Remover a variável de repositório `AUTH_MODE` (GitHub → Settings → Variables), se tiver sido criada como `basic`.
  - *Descritivo:* Se ficar `basic`, o Basic continua em produção depois do corte (risco S-07).
- [ ] **Etapa 3:** Confirmar em produção (Cloud Run → Revisions → Variables) `AUTH_MODE=hub`.

### Restrições até o corte (lockout do Basic, S-08b)
- `PROXIES_CONFIAVEIS=*` é **proibido fora de desenvolvimento**. Não há faixa padrão no código nem no workflow; o workflow só repassa `vars.PROXIES_CONFIAVEIS` quando ela existir.
- No Cloud Run (`K_SERVICE`), a chave do lockout é o último IP do `X-Forwarded-For`. **Se um load balancer for colocado na frente do serviço, essa regra muda** (o último salto vira o do LB): antes de ligar o LB, listar o LB em `PROXIES_CONFIAVEIS` e revisar `_lockout_key` em `src/core/auth.py`.

### Tarefa 2: Remover o modo Basic (release seguinte ao corte)

**Descritivo Detalhado:**
Depois de pelo menos um release estável em `hub`, apagar o rollback.

**Etapas de Execução (Checklist Técnico):**
- [ ] **Etapa 1:** Remover `HTTPBasicAuthASGIMiddleware`, `AUTH_MODE`, `AUTH_USERNAME`/`AUTH_PASSWORD` do código, do `.env.example` e dos testes (`tests/test_auth.py` vira teste do hub ou é removido).
- [ ] **Etapa 2:** Remover do workflow `--set-secrets` de `fitoherb-auth-username`/`fitoherb-auth-password` e o passo condicional do modo; apagar os segredos no Secret Manager.
- [ ] **Etapa 3:** ADR novo marcando o fim da transição (ADR-012 passa a "Substituído" na parte do rollback).

**Audit (Testes e Validação):**
- [ ] **Cenário 1:** `AUTH_MODE=basic` não tem mais efeito (só `hub`).
- [ ] **Cenário 2:** `Authorization: Basic` com a senha antiga recebe 401.
