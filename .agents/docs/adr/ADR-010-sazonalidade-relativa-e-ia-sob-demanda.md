# ADR-010: Sazonalidade Relativa à Empresa, Multi-Ano Dinâmico e Investigação por IA Sob Demanda

> **Status:** Aceito  
> **Data:** 2026-12-08  
> **Autor:** Arquiteto (`architect`) + Especialista de IA (`ai_specialist`)  
> **Localização Mandatória:** `.agents/docs/adr/ADR-010-sazonalidade-relativa-e-ia-sob-demanda.md`

| Campo | Valor |
| :--- | :--- |
| **Feature** | Evolução F1 — Sazonalidade v2 (`analytics-sazonalidade-v2`) |
| **Regras de Negócio** | `.agents/docs/business_rules/analytics-sazonalidade.md` (`P-166` a `P-173`, estendendo `P-106` a `P-117`) |
| **Contrato de API** | `.agents/docs/api_contracts/analytics-sazonalidade.md` (versão `2.0.0`) |
| **ADR Relacionada** | `ADR-005-sazonalidade-produto.md` (evolui sem quebrar) |
| **Enquadramento LGPD** | Zero PII (somente metadados de SKU/Produto e índices normalizados; allowlist rígida no payload LLM) |

---

## 1. Contexto do Problema

1. **Viés do Efeito Calendário Geral da Distribuidora:** O cálculo isolado por produto classificava como `FORTE` produtos cujas altas e baixas apenas refletiam a oscilação comercial geral da Fitoherb. Além disso, um pico isolado em um único ano podia inflar a amplitude média e gerar falsos positivos.
2. **Acoplamento a 2025/2026:** O motor v1 fixava `2025` e `2026` no cálculo de `correlacao_yoy` e na exposição de `razao_2025`/`razao_2026`.
3. **Demanda por Explicação Qualitativa de Causas Externas com Controle FinOps e Segurança:** Compradores desejam investigar *por que* um produto sobe ou cai (perfil do produto, clima, eventos, política/economia, mercado) usando IA, mas sem chamadas automáticas (`P-170`), sem novas dependências pesadas no container Cloud Run (teto 2Gi RAM), sem banco de escrita auxiliar e sem quebrar `get_seasonality_index(...)` usada por F6 e F2.

---

## 2. Decisões Arquiteturais

### DA-01 — Baseline Sazonal Relativo da Empresa e Multi-Ano Dinâmico no Domínio Puro
- `compute_company_baseline(monthly_sales_df)` (`P-166`) agrega `net_revenue` de todos os SKUs ativos por `(sale_year, sale_month)`, aplica detrending linear (`P-108`) e calcula $R^{\text{empresa}}_{a, m}$ e $I^{\text{empresa}}_m$ (média = `1.00`).
- Para todos os anos $a$ disponíveis (sem hardcode 2025/2026), $R^{\text{rel}}_{a, m} = R^{\text{prod}}_{a, m} / \max(R^{\text{empresa}}_{a, m}, 0.10)$ (`P-167`), normalizado para $\frac{1}{12}\sum I^{\text{rel}}_m = 1.00$.
- `FORTE` (`P-168`) exige amplitude relativa $\ge 0.40$, correlação multi-ano relativa $r^{\text{rel}}_{\text{YoY}} \ge 0.60$, e repetição direcional confirmada em $\ge 2$ anos no pico ($R^{\text{rel}}_{a, m^*} > 1.0$) e no vale ($R^{\text{rel}}_{a, m_*} < 1.0$).
- Benchmark (`P-169`) calcula `correlacao_com_empresa`, `percentil_sazonalidade` e `benchmark_pares` (`CATEGORIA >= 5` → `FORNECEDOR >= 5` → `EMPRESA`).

### DA-02 — Enriquecimento Retrocompatível do Catálogo com `Tipo`
- `_CATALOG_SQL` em `sales_repository.py` inclui `p.[Tipo]` e `CatalogEntry` recebe `category: str = ""` (default vazio garante compatibilidade total).

### DA-03 — Preservação de `get_seasonality_index` (F6 e F2)
- Assinatura retrocompatível com `company_baseline: Optional[CompanyBaseline] = None` e `peer_context: Optional[PeerBenchmarkContext] = None`.
- Quando `company_baseline is None` e `monthly_sales_df` tem apenas 1 SKU (ex.: testes isolados da v1), aplica baseline neutro `1.0`. Campos legados `razao_2025` e `razao_2026` permanecem populados.

### DA-04 — Isolamento da Camada LLM em Adapter Assíncrono via `httpx.AsyncClient`
- Usa `httpx>=0.27.0` já presente em `requirements.txt` (zero novas dependências pesadas, menor cold start e mockabilidade trivial com `httpx.MockTransport`).
- Padrão aprovado no Checkpoint: **Google Gemini (`gemini-4-hydrogen`) com Google Search Grounding** (`tools: [{"google_search": {}}]`, header `x-goog-api-key` nunca na URL) + suporte opcional a **OpenAI** via `LLM_PROVIDER`.
- Variáveis de ambiente padronizadas: `LLM_PROVIDER` (`gemini`), `GEMINI_API_KEY`, `GEMINI_MODEL` (`gemini-4-hydrogen`), `GEMINI_ENABLE_SEARCH` (`true`), `OPENAI_API_KEY`, `OPENAI_MODEL`, `LLM_REQUEST_TIMEOUT_SECONDS`, `LLM_CACHE_TTL_HOURS`, `LLM_REANALYZE_COOLDOWN_SECONDS`.
- Regra de elegibilidade aprovada no Checkpoint: Investigação por IA habilitada **apenas para produtos com força `MODERADA` ou `FORTE`** (backend valida e retorna `400 SEA-002` para `FRACA`/`INSUFICIENTE`; frontend exibe estado informativo/desabilitado).
- `temperature = 0.1`, validação estrita Pydantic v2, fontes extraídas de `groundingMetadata.groundingChunks[].web`, erros traduzidos para `SEA-004` (503) e `SEA-005` (429).

### DA-05 — Governança Zero PII, Anti-Injection, Cache LRU e Cooldown (`P-172`)
- Allowlist estrita no payload LLM: apenas descrição sanitizada, fornecedor, categoria e métricas normalizadas (zero clientes, custos, margens, estoque ou faturamento absoluto).
- System prompt imutável com encapsulamento `<erp_product_data>` e instrução anti-injection.
- Cache em memória `OrderedDict` LRU (máx. 500 itens, TTL 24h) por `(sku, data_referencia)`, lock single-flight por SKU (`asyncio.Lock`) e cooldown de 60s para `forceRefresh=true`.

---

## 3. Consequências e Trade-offs
- **Prós:** Elimina falsos positivos de sazonalidade, suporta 2027+ nativamente, mantém custo de LLM previsível (~US$ 3,30/mês para 50 cliques únicos/dia) e zero bloqueio do event loop FastAPI.
- **Trade-off aceito:** Cache em memória é volátil em reciclagens de instância Cloud Run (scale-to-zero), aceito por FinOps diante do acionamento estritamente manual.
