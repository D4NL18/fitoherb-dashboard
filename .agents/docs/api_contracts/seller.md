# Contrato de API REST — Área do Vendedor (`/api/v1/seller/*`)

## 1. Visão Geral e Envelope Padrão
Todos os endpoints do módulo Área do Vendedor residem sob `/api/v1/seller/*`, exigem sessão válida do Hub Fitoherb (JWT RS256 via cookie `HttpOnly` ou `Authorization: Bearer`) e retornam o envelope padronizado:

```json
{
  "data": { ... },
  "meta": {
    "seller_code": "V100",
    "data_source": "ERP | SIMULATED",
    "generated_at": "2026-12-11T14:00:00+00:00"
  }
}
```

## 2. Controle de Acesso e Isolamento Anti-IDOR
- **`/api/v1/seller/*`**: aceita exclusivamente `role in ("ADMIN", "SELLER")`. Qualquer outro cargo (ex.: `USER`) recebe `403 AUT-002`.
- **`SELLER` sem `cod_vendedor`**: recebe `403 AUT-002` já no middleware de sessão.
- **Anti-IDOR de vendedor**: quando `role == "SELLER"`, informar `seller_code` diferente de `principal.cod_vendedor` (case-insensitive) resulta em `403 SLR-003`.
- **Anti-IDOR de cliente**: tentar consultar `/customers/{customer_code}/suggested-sale` de um cliente pertencente a outro vendedor resulta em `403 SLR-003` (se inexistente, `404 SLR-005`).
- **`GET /api/v1/seller/list`**: exclusivo de `ADMIN` (`SELLER` recebe `403 SLR-004`).
- **Demais rotas do app** (`/api/v1/dashboard/*`, `/api/v1/analytics/*`, `/api/v1/pricing/*`, `/api/v1/inventory/*`, `/api/v1/finance/*`, SPA `/`): permanecem **100% restritas a `ADMIN`**.

## 3. Endpoints

### 3.1 `GET /api/v1/seller/list` *(Exclusivo `ADMIN`)*
Lista vendedores ativos para seleção no cabeçalho administrativo.
- **200 OK**:
```json
{
  "data": {
    "sellers": [{ "code": "V100", "name": "Carlos Almeida" }]
  },
  "meta": { "seller_code": "", "data_source": "ERP", "generated_at": "..." }
}
```

### 3.2 `GET /api/v1/seller/dashboard?month=YYYY-MM&seller_code=...`
Retorna progresso de meta mensal, dias úteis, positivação por fornecedor e produto, e contadores de destaque (churn e cross-sell).
- **Query Params**: `month` (opcional, `YYYY-MM`; padrão mês corrente), `seller_code` (opcional para `ADMIN`; validado contra JWT para `SELLER`).
- **Erros**: `400 SLR-001` (mês inválido), `403 SLR-003` (anti-IDOR), `404 SLR-004` (vendedor não encontrado), `503 SLR-503` (ERP indisponível em produção).

### 3.3 `GET /api/v1/seller/customers?q=&seller_code=&limit=30`
Lista clientes da carteira do vendedor com filtro textual (`code`, `name`, `city`, `uf`) e limite (`1..200`, padrão `30`).

### 3.4 `GET /api/v1/seller/customers/{customer_code}/suggested-sale?seller_code=...`
Executa o Motor de Venda Sugerida com Previsão de Estoque do Cliente (`replenishment_items`) e oportunidades de afinidade (`cross_sell_items`).
- **Erros**: `403 SLR-003` (cliente de outro vendedor), `404 SLR-005` (cliente inexistente na carteira).

### 3.5 `GET /api/v1/seller/churn?seller_code=&status=ALL&q=`
Lista clientes em risco (`AT_RISK`) ou inativos (`INACTIVE`) na carteira do vendedor com resumo agregado (`at_risk`, `inactive`, `total`).
- **Query Params**: `status` (`ALL` | `AT_RISK` | `INACTIVE`), `q` (busca textual opcional).

### 3.6 `GET /api/v1/seller/cross-sell?seller_code=&q=&limit=40`
Lista oportunidades consolidadas de cross-sell para a carteira do vendedor (`limit` de `1..200`, padrão `40`).

## 4. Fallback em Desenvolvimento vs Produção
- **Produção (`ENVIRONMENT=production`)**: fail-closed `503 SLR-503` se o SQL Server (ERP Atrio) estiver indisponível.
- **Desenvolvimento (`ENVIRONMENT!=production`)**: fallback determinístico (`SimulatedSellerProvider`) sinalizado em `meta.data_source = "SIMULATED"`.
