# Privacy by Design — Dashboard de Vendas

> **Regras:** `P-174..P-193` · **Contrato:** `api_contracts/dashboard-vendas.md` · **Data:** 2026-12-09 · **Parecer:** favorável com condições (revisão formal do `privacy_officer` na Etapa 4)

## 1. Dados tratados
| Dado | Titular | Onde aparece | Base legal | Minimização |
| :--- | :--- | :--- | :--- | :--- |
| Nome do cliente (PJ e PF) | Cliente | Curva ABC de clientes | Art. 7º, IX — legítimo interesse (gestão comercial interna) | Só nome + faturamento agregado; sem CNPJ/CPF, endereço, contato |
| `Cod Cliente` | Cliente | Nenhum lugar da resposta | — | Usado só no SQL; no ABC sai como pseudônimo HMAC |
| Nome do vendedor | Colaborador | Ranking e desconto por vendedor | Art. 7º, V e IX | Só nome curto do ERP e valores agregados |
| Cidade/UF | — | Mapa | — | Agregado por município |

## 2. Condições
- **C-1:** nenhuma rota devolve CPF/CNPJ, endereço, telefone, e-mail ou código de cliente do ERP (teste de contrato varre as chaves da resposta).
- **C-2:** logs só com rota, período, duração e contagens — nunca nomes ou corpos de resposta.
- **C-3:** `Cache-Control: no-store` em `/abc/customers` e `/today`; a busca `q` do ABC não vai para logs.
- **C-4:** acesso restrito ao HTTP Basic existente (uso interno da diretoria). Se o sistema ganhar perfis, ABC de clientes e desconto por vendedor ficam só para gestor.
- **C-5:** metas gravadas em GCS não contêm dados pessoais (só mês, valor, usuário que alterou).

## 3. RIPD
Não exigido: sem dados sensíveis (Art. 11) nem decisão automatizada sobre titulares.

## 4. Auditoria de Código — Etapa 4
> **Data:** 2026-12-10 · **Auditor:** `privacy_officer` · **Escopo:** `src/modules/dashboard/`, `tests/dashboard/`, `frontend/src/app/features/dashboard/` (somente leitura; nenhum código alterado)

### Veredito: APROVADO COM CONDIÇÕES
Sem infração que exija veto imediato: nenhuma resposta traz CPF/CNPJ, endereço, telefone, e-mail ou código de cliente do ERP; a pseudonimização está correta; os logs da aplicação não têm nomes, corpos de resposta nem `q`. Há uma lacuna de C-3 fora do código do módulo (a busca `q` chega ao access log do uvicorn e ao log de requisições do Cloud Run) e a chave de pseudônimo ainda não está provisionada em produção. As condições CD-1 e CD-2 devem ser fechadas **antes do release em produção**.

### Verificação das condições do parecer
| Condição | Resultado | Evidência |
| :--- | :--- | :--- |
| C-1 sem identificadores diretos / código do ERP | OK | `api/schemas.py:260-267` (ABC: só rank, code, name, revenue, share, cls); `repository/dashboard_repository.py:84-94,164` (`Cod Cliente` só em SQL agregado); `service/dashboard_service.py:376` (`pseudonymize` aplicado em `customers`); teste `tests/dashboard/test_api_contract.py:212-220` (16 hex, `900001` ausente, varredura de chaves PII) |
| C-2 logs sem nomes/corpos | OK | Todas as chamadas de log do módulo registram só rota, código DSH, nome da query, contagem de linhas, duração, `type(exc).__name__`, sqlstate e HTTP status: `api/error_handlers.py:47`, `repository/dashboard_repository.py:298,303,305`, `service/goals_store.py:115-205`, `service/dashboard_service.py:219`. Sem `print`, sem `str(exc)`. Erros nunca devolvem `str(e)`/stacktrace (`error_handlers.py:19-22`; teste `test_api_contract.py:136-139,323-327`) |
| C-3 `no-store` | OK | `/today`: `api/router.py:68-70`; `/abc/customers`: `router.py:132-133`; testes `test_api_contract.py:45,214` |
| C-3 `q` fora dos logs | **PARCIAL** (CD-1) | O código do módulo não loga `q` e o cache não usa `q` na chave (`dashboard_service.py:375`). Mas `q` trafega em query string GET (`router.py:126`; `frontend/.../dashboard-api.service.ts:75`; `dashboard.store.ts:207`) |
| C-4 acesso restrito | OK | Rotas atrás do `HTTPBasicAuthASGIMiddleware` (`src/api.py:97`, `src/core/auth.py:71-127`); teste `tests/dashboard/test_auth_integration.py` |
| C-5 metas sem dados pessoais | OK | `service/goals_store.py:61-68`: só mês, valor, `updatedAt`, `updatedBy`; `api/identity.py:13-23` extrai só o usuário (nunca a senha, truncado em 60 caracteres); teste `test_api_contract.py:236`. O usuário é a conta compartilhada do HTTP Basic (`AUTH_USERNAME`), não uma pessoa nominal |

### Achados

**CD-1 — ALTA — `q` (busca por nome de cliente, inclusive PF) chega a logs de infraestrutura (C-3)**
- `Dockerfile:52` sobe `uvicorn src.api:app` sem `--no-access-log`. O access log padrão grava a URL completa, com `?q=<nome>`, em `GET /api/v1/dashboard/abc/customers?...`.
- O log de requisições do Cloud Run (`requestUrl`) também guarda a query string, e a aplicação não consegue suprimi-la.
- Origem do `q`: `router.py:126`, `dashboard-api.service.ts:75`.
- Correção, em ordem de robustez:
  1. Para `kind=customers`, enviar a busca fora da URL: `POST /abc/customers/search` com `q` no corpo, ou filtrar no cliente. É mudança de contrato, então passa pelo `architect`. Se mantiver GET, `q` fica restrito a `products`, com `422/DSH-001` para `q` em `customers`.
  2. Adicionar `--no-access-log` no `CMD` do Dockerfile (cobre o uvicorn, não o Cloud Run).
  3. Provisório, até o item 1: documentar o risco aceito e restringir acesso e retenção do Cloud Logging do projeto.
- Teste exigido: `caplog` e captura do logger `uvicorn.access` provando que um `q` de busca de cliente não aparece em nenhum log.

**CD-2 — MÉDIA — `DASHBOARD_PSEUDONYM_KEY` não provisionada; fallback fixo "fail-open"**
- Não há a variável em `.github/workflows/deploy-cloud-run.yml:126` (`--set-env-vars`) nem em `.env.example`; só em `.agents/docs/STATE_Dashboard_Backend.md:13`. Em produção hoje vale a chave efêmera (aceitável como fail-safe, mas os pseudônimos mudam a cada reinício e divergem entre instâncias do Cloud Run).
- `service/pseudonym.py:15,28-31`: a chave fixa pública `DEV_FALLBACK_KEY` vale sempre que `ENVIRONMENT != "production"`. Um deploy com `ENVIRONMENT` ausente ou digitado errado passaria a usar uma chave conhecida no repositório (HMAC reversível por dicionário sobre o espaço pequeno de códigos de cliente). O padrão é aberto, não fechado.
- `pseudonym.py:29` emite `logger.warning` a cada item pseudonimizado (`_resolve_key` roda por linha): até 200 avisos por requisição. Sem PII, mas gera ruído.
- Correção: (a) injetar a chave via Secret Manager (`--set-secrets DASHBOARD_PSEUDONYM_KEY=...`) e listar `DASHBOARD_PSEUDONYM_KEY=` vazio em `.env.example`; (b) usar a chave fixa só quando `ENVIRONMENT` estiver explicitamente em `{development, dev, test, local}` e, nos demais casos, a efêmera; (c) resolver a chave uma vez, com cache e aviso único.
- Teste (`tests/dashboard/test_service_support.py:110-115`): o caso "production" só verifica `pseudonymize(1) == pseudonymize(1)`. Deve afirmar que o valor difere do HMAC com `DEV_FALLBACK_KEY`, e o caso sem `ENVIRONMENT` deve exigir a chave efêmera.

**OBS-1 — BAIXA — fixtures com valores aparentemente reais**
- `tests/dashboard/conftest.py:72,115` e `frontend/.../testing/dashboard-fixtures.ts:82-83` usam os nomes `ABEL`, `BIA`, `CARLA`. Os valores de `ABEL` (38.963,71 / 18.879,82) coincidem com a conciliação real de 09/12/2026 (`business_rules/dashboard-vendas.md` §3.1). Se corresponderem a colaboradores reais, são dados pessoais de colaborador em fixtures versionadas.
- Clientes estão corretos: `conftest.py:92` usa `Cliente {i} LTDA` e códigos `900001+`, sintéticos. Não encontrei CPF, CNPJ, e-mail ou telefone nos testes.
- Recomendação: trocar por `VENDEDOR 1..3` (o frontend já usa isso em `makeRanking`) e valores arredondados.

**OBS-2 — BAIXA — `RankingItem.key` do ranking de vendedores é o `Cod Vendedor` do ERP**
- `api/schemas.py:204-205` e `repository/dashboard_repository.py:132` devolvem o código interno do colaborador. A C-1 cobre só o código de cliente, e a base legal V/IX cobre a gestão de vendedores. Mesmo assim, se o frontend não usar o código para nada além de chave de lista, pseudonimizar ou omitir reduz a exposição (minimização).

**OBS-3 — BAIXA — lacunas de teste de privacidade**
- Não há teste `caplog` no módulo que prove C-2 (sem nome, sem corpo de resposta, sem `q`).
- Não há teste de `Cache-Control: no-store` nas respostas de erro de `/today` e `/abc/customers`. As respostas de erro não carregam PII, então o risco é residual.

### Frontend
- Sem PII em URL: a rota só sincroniza `?p=<período>&d=<data>` (`utils/dashboard-url.ts:28-30`; `store/dashboard.store.ts:289-292`). Termo de busca, nomes e códigos não vão para o `router`.
- `localStorage`: só o limite numérico de alerta de desconto (`services/discount-limit-storage.service.ts:21,35`; `utils/dashboard-constants.ts:35`). Sem token, credencial ou PII. Cumpre `security-anti-patterns.md` §1.
- `console.*`: nenhum uso no código de produção da feature (busca em `frontend/src/app/features/dashboard`). Os `catch` tratam erros sem registrar (`discount-limit-storage.service.ts:27,36`, `city-map.component.ts:267`) e as mensagens de erro são fixas (`utils/dashboard-error.ts:9-19`).
- Fixtures do frontend: sintéticas (`PRODUTO n`, `VENDEDOR n`); ver OBS-1 sobre `ABEL` e `BIA`.

### Condições para liberar a produção
1. **CD-1** fechada (busca de clientes fora da URL, ou risco aceito e documentado) com teste de log.
2. **CD-2** fechada: segredo provisionado, fallback "fail-closed" e teste ajustado.
3. OBS-1 a OBS-3 recomendadas, sem bloquear.
Reauditoria pontual do `privacy_officer` ao fechar CD-1 e CD-2. Parecer não vinculante sobre a Etapa 5 (devops): a chave deve ser rotacionável e nunca versionada.
