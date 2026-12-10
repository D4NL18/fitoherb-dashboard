# Contrato de API: Analytics Comercial — Sazonalidade por Produto (v2.0)

> **Localização Mandatória:** `.agents/docs/api_contracts/analytics-sazonalidade.md`  
> **Responsável:** Arquiteto (`api-contract-expert`)  
> **Referências de Regras:** `.agents/rules/backend-api-contract-rules.md`, `architecture-error-handling-rules.md`, `security-anti-patterns.md`, `ai-llm-integration-rules.md`

| Campo | Valor |
| :--- | :--- |
| **Módulo backend** | `src/modules/analytics/` (FastAPI + Pydantic v2) |
| **Consumidor** | `frontend/src/app/features/analytics/` (Angular 18) |
| **Versão do contrato** | **2.0.0** (`meta.version`, retrocompatível com `1.0.0`) |
| **Regras** | P-106 a P-117 e P-166 a P-173 (`business_rules/analytics-sazonalidade.md`) |
| **Decisões** | `adr/ADR-005-sazonalidade-produto.md`, `adr/ADR-010-sazonalidade-relativa-e-ia-sob-demanda.md` |
| **Privacidade** | Bypass para cálculos determinísticos (somente SKU/Produto); Governança Zero PII (`P-172`) na rota `/ai-insights` |
| **Autenticação** | HTTP Basic global em produção |

---

## 1. Visão Geral

- **Prefixo Base:** `/api/v1/analytics`
- **Formato:** `application/json; charset=utf-8`
- **Nomenclatura:** `camelCase` nas propriedades JSON; datas (`AAAA-MM-DD`) e timestamps em ISO-8601 UTC.
- **Envelope Padronizado:**
  - Sucesso: `{ "data": ..., "meta": { ... } }`
  - Erro: `{ "error": { "code": "...", "message": "...", "fields": [...] }, "meta": { ... } }`

| Método | Rota | Descrição | Regras |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/analytics/products/search?q=` | Busca rápida de produtos ativos no catálogo | P-115 |
| `GET` | `/api/v1/analytics/seasonality/{sku}` | Detalhes da sazonalidade relativa à empresa, curva mensal multi-ano e benchmark de pares | P-106 a P-113, P-166 a P-169 |
| `POST` | `/api/v1/analytics/seasonality/{sku}/ai-insights` | Investigação qualitativa de causas externas da sazonalidade via LLM (estritamente sob demanda) | P-170 a P-172 |
| `GET` | `/api/v1/analytics/seasonality/ranking?order=most\|least` | Rankings paginados de mais sazonais (relativos à empresa) ou pouco mensuráveis | P-114, P-166 a P-168 |

---

## 2. Padrão de Envelope

### 2.1 Metadados Base (`AnalyticsMeta`)
```json
{
  "timestamp": "2026-12-08T14:00:00.000Z",
  "version": "2.0.0",
  "dataReferencia": "2026-11-30"
}
```

### 2.2 Metadados Paginados (`PagedMeta`)
```json
{
  "timestamp": "2026-12-08T14:00:00.000Z",
  "version": "2.0.0",
  "dataReferencia": "2026-11-30",
  "page": 1,
  "limit": 50,
  "offset": 0,
  "totalItems": 142,
  "totalPages": 3
}
```

---

## 3. Especificação dos Endpoints

### 3.1 `GET /api/v1/analytics/seasonality/{sku}`

Retorna o diagnóstico completo de sazonalidade de um produto, utilizando o **Índice Sazonal Relativo à Empresa** como métrica principal (`indice`), além da curva bruta do produto (`indiceBrutoProduto`), curva geral da empresa (`indiceEmpresa`), razões dinâmicas por ano (`razoesPorAno`), correlação com a empresa (`correlacaoComEmpresa`), percentil no catálogo (`percentilSazonalidade`) e benchmark de pares (`benchmarkPares`).

> **Retrocompatibilidade (v1.0.0 → v2.0.0):** Todos os campos existentes na v1 (`indice`, `razao2025`, `razao2026`, `correlacaoYoY`, `amplitude`, `pico`, `vale`, `serieMensal`) são mantidos com os mesmos nomes e tipos. `indice`, `amplitude`, `correlacaoYoY`, `pico` e `vale` passam a refletir a série **relativa à empresa** (`P-167`, `P-168`).

- **Path Parameters:**
  - `sku` (integer, obrigatório): Código numérico do produto (`1 <= sku <= 2147483647`).
- **Respostas de Sucesso:** `200 OK`

```json
{
  "data": {
    "produto": {
      "codigo": 1042,
      "descricao": "EXTRATO DE PROPOLIS 30ML",
      "fornecedor": "APIS FLORA",
      "tipo": "FITOTERAPICOS",
      "estoque": 120.0,
      "precoVenda": 28.50
    },
    "elegivel": true,
    "forca": "FORTE",
    "motivoInsuficiencia": null,
    "amplitude": 0.62,
    "correlacaoYoY": 0.81,
    "correlacaoComEmpresa": 0.24,
    "percentilSazonalidade": 91.4,
    "anosObservados": [2025, 2026],
    "benchmarkPares": {
      "escopo": "CATEGORIA",
      "nomeGrupo": "FITOTERAPICOS",
      "totalPares": 48,
      "amplitudeMediana": 0.28,
      "curvaMensal": [0.92, 0.94, 0.98, 1.02, 1.12, 1.16, 1.10, 1.04, 0.96, 0.94, 0.91, 0.91]
    },
    "pico": {
      "mesInicio": 5,
      "mesFim": 7,
      "nomePeriodo": "Mai–Jul",
      "indice": 1.44,
      "confianca": "ALTA"
    },
    "vale": {
      "mesInicio": 11,
      "mesFim": 1,
      "nomePeriodo": "Nov–Jan",
      "indice": 0.82,
      "confianca": "MEDIA"
    },
    "serieMensal": [
      {
        "mes": 1,
        "nomeMes": "Janeiro",
        "indice": 0.84,
        "indiceBrutoProduto": 0.80,
        "indiceEmpresa": 0.95,
        "confianca": "ALTA",
        "observacoesDisponiveis": 2,
        "razao2025": 0.82,
        "razao2026": 0.86,
        "razoesPorAno": {
          "2025": {
            "razaoProduto": 0.78,
            "razaoEmpresa": 0.95,
            "razaoRelativa": 0.8211
          },
          "2026": {
            "razaoProduto": 0.82,
            "razaoEmpresa": 0.95,
            "razaoRelativa": 0.8632
          }
        },
        "volumeLiquidoHistorico": 450,
        "receitaLiquidaHistorica": 12825.00
      }
    ]
  },
  "meta": {
    "timestamp": "2026-12-08T14:00:00.000Z",
    "version": "2.0.0",
    "dataReferencia": "2026-11-30"
  }
}
```

- **Respostas de Erro:**
  - `400 Bad Request` (`SEA-002`): Parâmetro `sku` inválido (`sku <= 0` ou não numérico).
  - `404 Not Found` (`SEA-001`): Produto inexistente no catálogo ou sem qualquer venda registrada.
  - `422 Unprocessable Entity` (`SEA-003`): Base agregada da empresa vazia ou insuficiente para cálculo do baseline.
  - `503 Service Unavailable` (`ANL-001`): Base de dados inacessível.

---

### 3.2 `POST /api/v1/analytics/seasonality/{sku}/ai-insights`

Dispara investigação qualitativa de sazonalidade por IA (LLM) **estritamente sob demanda** (`P-170`, `P-171`, `P-172`). Pesquisa o perfil do produto e cruza sua curva sazonal relativa à empresa com fatores externos (clima, eventos de calendário, política/economia e mercado).

- **Path Parameters:**
  - `sku` (integer, obrigatório): Código numérico do produto (`1 <= sku <= 2147483647`).
- **Request Body (`SeasonalityAiInsightsRequest` — opcional; padrão `{ "forceRefresh": false }`):**
```json
{
  "forceRefresh": false
}
```
- **Respostas de Sucesso:** `200 OK`
```json
{
  "data": {
    "sku": 1042,
    "perfilProduto": {
      "resumo": "Extrato fluido de própolis verde em frasco conta-gotas de 30ml, linha fitoterápica/apícola.",
      "principioAtivoOuComposicao": "Extrato de própolis (compostos fenólicos e flavonoides)",
      "finalidade": "Auxílio à imunidade, alívio de irritações na garganta e cuidados em sintomas gripais.",
      "perfilConsumo": "Compra recorrente no varejo farmacêutico e lojas de produtos naturais, fortemente impulsionada por mudanças bruscas de temperatura."
    },
    "resumoSazonal": "O produto apresenta sazonalidade FORTE (amplitude relativa de 0,62 e correlação multi-ano de 0,81), com pico consistente entre Maio e Julho (índice relativo 1,44x acima da curva da empresa) e vale entre Novembro e Janeiro (0,82x).",
    "fatoresExplicativos": [
      {
        "categoria": "CLIMA",
        "titulo": "Queda de temperatura e baixa umidade no outono/inverno",
        "descricao": "Entre maio e julho há aumento de infecções respiratórias, elevando a procura por extratos de própolis no varejo.",
        "mesesImpactados": [5, 6, 7],
        "confiancaHipoteses": "ALTA"
      }
    ],
    "recomendacoes": [
      "Antecipar reforço de estoque e negociação com a APIS FLORA entre março e abril para cobrir o pico de maio a julho."
    ],
    "fontes": [
      {
        "titulo": "Boletim InfoGripe / Fiocruz — Sazonalidade de síndromes respiratórias no Brasil",
        "url": "https://info.gripe.fiocruz.br/"
      }
    ],
    "avisoMetodologico": "Os índices sazonais são medidos diretamente na base histórica interna da Fitoherb (descontada a curva geral da empresa). As explicações externas são hipóteses geradas por IA para apoio à decisão.",
    "modelo": "gemini-2.5-flash",
    "cached": false,
    "geradoEm": "2026-12-08T14:00:02.410Z"
  },
  "meta": {
    "timestamp": "2026-12-08T14:00:02.415Z",
    "version": "2.0.0",
    "dataReferencia": "2026-11-30"
  }
}
```

- **Respostas de Erro:**
  - `400 Bad Request` (`SEA-002`): `sku` inválido ou payload JSON fora do schema.
  - `404 Not Found` (`SEA-001`): Produto inexistente no catálogo ou sem histórico de vendas.
  - `422 Unprocessable Entity` (`SEA-003`): Base de vendas insuficiente para cálculo do baseline.
  - `429 Too Many Requests` (`SEA-005`): Reanálise forçada (`forceRefresh=true`) solicitada antes do cooldown de 60s para o SKU.
  - `503 Service Unavailable` (`SEA-004`): Serviço de investigação por IA indisponível, não configurado (API key ausente), timeout (30s) ou resposta inválida do provedor.
  - `503 Service Unavailable` (`ANL-001`): Base de dados do ERP inacessível.

---

### 3.3 `GET /api/v1/analytics/seasonality/ranking`
Mantém contrato 100% retrocompatível com v1.0.0, com `amplitude` e `forca` refletindo a métrica relativa à empresa (`P-166` a `P-168`).

### 3.4 `GET /api/v1/analytics/products/search?q=`
Mantido integralmente conforme `P-115` e v1.0.0.

---

## 4. Tratamento de Erros e Códigos Internos (`SEA-001` a `SEA-005`)

| Código | Status HTTP | Significado | Exemplo de Cenário |
| :--- | :---: | :--- | :--- |
| `SEA-001` | `404` | Produto não encontrado | SKU não existe no catálogo ativo ou não possui vendas |
| `SEA-002` | `400` | Parâmetros inválidos | `order=abc`, `sku=-1` ou `forceRefresh` não booleano |
| `SEA-003` | `422` | Base de vendas insuficiente | Base agregada da empresa vazia ou insuficiente |
| `SEA-004` | `503` | Serviço de IA indisponível | API key ausente, timeout (30s), erro HTTP ou JSON inválido do LLM |
| `SEA-005` | `429` | Limite de requisições de IA atingido | `forceRefresh=true` acionado antes do cooldown de 60s do SKU |
| `ANL-001` | `503` | Falha na base de dados | Erro de conexão ODBC com SQL Server |
