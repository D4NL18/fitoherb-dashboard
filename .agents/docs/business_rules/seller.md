# Regras de Negócio — Área do Vendedor (`/api/v1/seller/*`)

## `P-210`: Isolamento de Acesso por Cargo e Anti-IDOR
- O cargo `SELLER` é autorizado **exclusivamente** nas rotas sob `/api/v1/seller/*`. Todas as demais rotas da aplicação permanecem restritas a `ADMIN`.
- A sessão de `SELLER` exige a claim `cod_vendedor` não vazia no JWT (normalizada com `.strip().upper()`). Ausência ou valor vazio resulta em `403 AUT-002`.
- Um `SELLER` jamais pode consultar dados de outro `seller_code` ou de clientes pertencentes à carteira de outro vendedor (`403 SLR-003`).
- A listagem de vendedores (`GET /api/v1/seller/list`) é exclusiva de `ADMIN` (`SELLER` recebe `403 SLR-004`).
- `ADMIN` pode informar qualquer `seller_code` ou omiti-lo (seleciona automaticamente o primeiro vendedor ativo disponível).

## `P-211`: Motor de Venda Sugerida com Previsão de Estoque do Cliente
Para cada SKU comprado pelo cliente no histórico de 12–18 meses:
1. **Cadência típica (`avg_cadence_days`)**: mediana dos intervalos em dias entre datas distintas de compra do SKU, com piso mínimo de **7 dias**. Para SKU comprado apenas 1 vez, usa-se a cadência média geral do cliente (mediana dos intervalos entre pedidos) ou **30 dias** como padrão.
2. **Quantidade média ponderada (`avg_qty`)**: média ponderada das quantidades históricas por data, aplicando pesos maiores às 3 compras mais recentes (`3.0`, `2.5`, `2.0` vs `1.0` nas anteriores).
3. **Consumo diário estimado (`daily_consumption`)**: `last_qty / avg_cadence_days`.
4. **Estoque estimado no cliente (`estimated_stock`)**: `max(0.0, last_qty - daily_consumption * days_since_last_purchase)`.
5. **Cobertura percentual (`stock_coverage_pct`)**: `round(clamp(0..100, (estimated_stock / last_qty) * 100), 1)`.
6. **Dias até ruptura (`days_to_stockout`)**: `round((last_qty - daily_consumption * days_since_last_purchase) / daily_consumption)`. Quando `days_since_last_purchase > avg_cadence_days`, assume valor negativo indicando dias em provável ruptura/atraso.
7. **Classificação de urgência (`urgency`)**:
   - `CRITICO`: `stock_coverage_pct <= 15%` ou `days_to_stockout <= 3`.
   - `REPOR_EM_BREVE`: `stock_coverage_pct <= 40%` ou `days_to_stockout <= 10`.
   - `REGULAR`: `orders_count >= 2` (e fora dos limiares críticos/breves).
   - `OCASIONAL`: demais casos (compra única recente).
8. **Quantidade sugerida (`suggested_qty`)**: `max(1, round(avg_qty))` para `CRITICO`, `REPOR_EM_BREVE` e `REGULAR`; `0` para `OCASIONAL`.
9. **Ordenação**: prioridade de urgência (`CRITICO`, `REPOR_EM_BREVE`, `REGULAR`, `OCASIONAL`), seguida de `days_to_stockout` ascendente e `orders_count` descendente.
10. **Resumo (`estimated_order_total`)**: soma de `estimated_total` dos itens `CRITICO` e `REPOR_EM_BREVE`.

## `P-212`: Cross-sell por Afinidade na Carteira do Vendedor
- Candidatos elegíveis: SKUs que o cliente **não comprou nos últimos 180 dias**, com `estoque > 0` e preço válido no catálogo ativo.
- Ranqueamento por `score` de co-ocorrência/afinidade decrescente, mantendo a melhor regra por SKU candidato com referência ao item já comprado (`related_to_sku`, `related_to_name`).

## `P-213`: Churn da Carteira do Vendedor
- Alinhado ao domínio de churn (`CHURN_BASE_DAYS = 60`, `GAP_MULTIPLIER = 1.5`, `DIAS_INATIVO_ANTIGO = 180`).
- Classifica clientes em `INACTIVE` (> 180 dias ou >= 90 dias com recência >= 2x cadência) e `AT_RISK` (`time_factor >= 0.75` ou >= 35 dias com recência >= 1.35x cadência), com `risk_score` de `0` a `100`.

## `P-214`: Segurança de Consultas SQL e Fail-Closed em Produção
- Todas as consultas ao ERP Atrio (`Externo01.Vendas`, `dbo.MetaMes`, `dbo.Vendedores`, `dbo.Clientes`, `dbo.Fornecedor`, `Externo01.Produto`) são estritamente `SELECT`, validadas por `is_readonly_query` e parametrizadas com `?` (proibida concatenação de entradas).
- Em produção (`ENVIRONMENT=production`), falha no ERP retorna `503 SLR-503` (fail-closed). Fora de produção, ativa fallback determinístico (`data_source = "SIMULATED"`).
