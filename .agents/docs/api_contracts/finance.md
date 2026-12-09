# Contrato de API REST — Módulo Financeiro (`finance`)

> **Versão:** `1.0.0` · **Data:** `2026-12-09` · **Base URL:** `/api/v1/finance`
> **Regras:** `.agents/docs/business_rules/financeiro.md` (`P-150..P-165`) · **ADR:** `ADR-009`
> **Envelope obrigatório:** `{ "data": ..., "meta": { "version": "1.0.0", "gerencial": true, "aviso": "Gerencial — não contábil", "generatedAt": "<ISO-8601>", "company": 1 } }`

---

## 1. Códigos de Erro Semânticos (`FIN-XXX`)

| Código | HTTP | Quando ocorre |
| :--- | :-: | :--- |
| `FIN-001` | `400` | Parâmetros de período inválidos (`from > to`, janela > 24 meses ou formato de data inválido). |
| `FIN-002` | `400` | Cenário ou regime tributário inválido (`nominal`/`conservador`; `presumido`/`real`/`simples`). |
| `FIN-003` | `400` | Payload de aprovação de classificação inválido (linha destino fora do plano gerencial permitido). |
| `FIN-004` | `503` | Provedor LLM (`gemini-4-hydrogen`) indisponível ou timeout ao sugerir classificações. |
| `FIN-005` | `503` | Banco de dados SQL Server do ERP indisponível. |
| `FIN-006` | `500` | Erro interno inesperado (sem exposição de stacktrace). |

---

## 2. Endpoints

### 2.1 `GET /api/v1/finance/cash-flow`
Retorna DFC direta mensal realizada (`P-159`), controle de saldos bancários e resumo de classificação.

- **Query params:**
  - `from` (`YYYY-MM`, opcional; padrão últimos 6 meses)
  - `to` (`YYYY-MM`, opcional; padrão mês atual)
  - `company` (`int`, opcional; padrão `1`)
- **Resposta `200 OK`:**
  ```json
  {
    "data": {
      "periodo": { "from": "2026-06", "to": "2026-12" },
      "saldoAtualContas": 500000.00,
      "contas": [
        { "id": 1, "descricao": "CONTA EXEMPLO", "saldo": 500000.00, "ultimaMovimentacao": "2026-12-09" }
      ],
      "meses": [
        {
          "mes": "2026-11",
          "saldoInicial": 459500.00,
          "fco": 50000.00,
          "fci": -10000.00,
          "fcf": 0.00,
          "naoClassificado": 500.00,
          "variacaoLiquida": 40500.00,
          "saldoFinal": 500000.00,
          "percentualNaoClassificado": 0.35,
          "alertaNaoClassificado": false,
          "linhas": [
            { "grupo": "FCO", "linha": "Recebimentos de Clientes", "valor": 200000.00, "origem": "YAML" }
          ]
        }
      ],
      "controleReconciliacao": {
        "saldoCalculado": 500000.00,
        "saldoBancario": 500000.00,
        "diferenca": 0.00,
        "tolerancia": 1.00,
        "fechou": true
      }
    },
    "meta": { "version": "1.0.0", "gerencial": true, "aviso": "Gerencial — não contábil" }
  }
  ```

### 2.2 `GET /api/v1/finance/cash-flow/projection`
Retorna projeção de caixa por vencimento de títulos abertos (`P-160`).

- **Query params:**
  - `weeks` (`int`, `4..26`, padrão `13`)
  - `scenario` (`nominal` | `conservador`, padrão `nominal`)
  - `company` (`int`, padrão `1`)
- **Resposta `200 OK`:**
  ```json
  {
    "data": {
      "cenario": "nominal",
      "saldoInicial": 500000.00,
      "saldoMinimoProjetado": 350000.00,
      "semanaSaldoMinimo": "2027-W04",
      "semanasNegativas": [],
      "parametrosConservador": { "atrasoMedioDias": 7, "haircutInadimplenciaPct": 4.5 },
      "semanas": [
        {
          "semana": "2026-W50",
          "inicio": "2026-12-07",
          "fim": "2026-12-13",
          "entradasPrevistas": 150000.00,
          "saidasPrevistas": -120000.00,
          "saldoLiquidoSemana": 30000.00,
          "saldoAcumulado": 530000.00,
          "alertaNegativo": false
        }
      ]
    },
    "meta": { "version": "1.0.0", "gerencial": true }
  }
  ```

### 2.3 `GET /api/v1/finance/income-statement`
Retorna DRE gerencial mensal (`P-154..P-158`) com comparativos MoM e YoY.

- **Query params:**
  - `from` (`YYYY-MM`, opcional; padrão últimos 6 meses)
  - `to` (`YYYY-MM`, opcional; padrão mês atual)
  - `regime` (`presumido` | `real` | `simples`, padrão `presumido`)
  - `company` (`int`, padrão `1`)
- **Resposta `200 OK`:**
  ```json
  {
    "data": {
      "regimeTributario": "presumido",
      "metodoCmv": "CustoPro_Mov (custo histórico na movimentação de venda)",
      "premissas": [
        "D&A = 0,00 (imobilizado não disponível no MVP — ADR-009 D4).",
        "IRPJ/CSLL estimados pelo regime tributário selecionado."
      ],
      "meses": [
        {
          "mes": "2026-11",
          "receitaBruta": 1000000.00,
          "devolucoes": -10000.00,
          "impostosSobreVendas": -150000.00,
          "receitaLiquida": 840000.00,
          "cmv": -500000.00,
          "lucroBruto": 340000.00,
          "margemBrutaPct": 40.48,
          "despesasOperacionais": {
            "comerciais": -40000.00,
            "logisticas": -50000.00,
            "administrativas": -60000.00,
            "pessoal": -80000.00,
            "naoClassificadas": -5000.00,
            "total": -235000.00
          },
          "ebitda": 105000.00,
          "margemEbitdaPct": 12.50,
          "depreciacaoAmortizacao": 0.00,
          "ebit": 105000.00,
          "resultadoFinanceiro": -5000.00,
          "lair": 100000.00,
          "irpjCsllEstimado": -33900.00,
          "lucroLiquido": 66100.00,
          "margemLiquidaPct": 7.87,
          "variacaoMomReceitaPct": 3.50,
          "variacaoYoyReceitaPct": 11.20,
          "percentualNaoClassificado": 0.60,
          "alertaNaoClassificado": false
        }
      ]
    },
    "meta": { "version": "1.0.0", "gerencial": true }
  }
  ```

### 2.4 `GET /api/v1/finance/balance-sheet`
Retorna Balanço Patrimonial gerencial (`P-162`, `P-163`), aging de recebíveis, PDD e PL como resíduo.

- **Query params:**
  - `date` (`YYYY-MM-DD`, opcional; padrão data atual)
  - `company` (`int`, padrão `1`)
- **Resposta `200 OK`:**
  ```json
  {
    "data": {
      "dataReferencia": "2026-12-09",
      "origemHistorico": "POSICAO_ATUAL",
      "ativo": {
        "circulante": {
          "caixaEBancos": 500000.00,
          "contasAReceberBruto": 800000.00,
          "pddEstimada": -40000.00,
          "contasAReceberLiquido": 760000.00,
          "estoques": 600000.00,
          "tributosARecuperar": 0.00,
          "total": 1860000.00
        },
        "naoCirculante": {
          "imobilizado": null,
          "nota": "Não disponível no MVP (ADR-009 D4)"
        },
        "totalAtivo": 1860000.00
      },
      "passivo": {
        "circulante": {
          "fornecedores": 900000.00,
          "obrigacoesFiscais": 0.00,
          "total": 900000.00
        },
        "naoCirculante": {
          "emprestimosFinanciamentos": null,
          "nota": "Não disponível no MVP (ADR-009 D4)"
        },
        "totalPassivo": 900000.00
      },
      "patrimonioLiquidoGerencial": {
        "valorResiduo": 960000.00,
        "rotulo": "PL Gerencial (Resíduo: Ativo − Passivo)",
        "capitalSocial": null
      },
      "equacaoFechada": true,
      "agingRecebiveis": [
        { "faixa": "A vencer", "valorBruto": 700000.00, "percentualPdd": 0.0, "valorPdd": 0.0 }
      ]
    },
    "meta": { "version": "1.0.0", "gerencial": true }
  }
  ```

### 2.5 `GET /api/v1/finance/working-capital`
Retorna indicadores de Capital de Giro em janela de 90 dias (`P-164`).

- **Query params:** `date` (`YYYY-MM-DD`, opcional), `company` (`int`, padrão `1`).
- **Resposta `200 OK`:** `pmrDias`, `pmpDias`, `pmeDias`, `cicloOperacionalDias`, `cicloFinanceiroDias`, `ncg`, `ativoCirculanteOperacional`, `passivoCirculanteOperacional`.

### 2.6 `GET /api/v1/finance/reconciliation`
Retorna controles de reconciliação (`P-159`, `P-161`, `P-153`) e lista de chaves do ERP sem classificação (candidatas ao classificador `gemini-4-hydrogen`).

- **Query params:** `from` (`YYYY-MM`), `to` (`YYYY-MM`), `company` (`int`, padrão `1`).
- **Resposta `200 OK`:**
  - `controleSaldoBancario` (`fechou`, `diferenca`, `tolerancia`)
  - `reconciliacaoDfcDre` (lista mensal: `mes`, `fcoDireto`, `ebitda`, `deltaNcg`, `diferencaReconciliacao`)
  - `percentualNaoClassificado`, `alertaNaoClassificado`
  - `chavesPendentes`: lista de chaves distintas sem mapeamento (`chave`, `fonte`: `HISTORICO`|`CCUSTO`, `codigo`, `descricaoSanitizada`, `tipoMovimento`, `ocorrencias`, `valorTotalAbsoluto`).

### 2.7 `POST /api/v1/finance/classifications/suggest`
Aciona **sob demanda** o classificador **`gemini-4-hydrogen`** (`ADR-009 D9`, `P-153`, `P-165`) em batch para chaves sem classificação.

- **Body:**
  ```json
  {
    "chaves": [
      { "fonte": "HISTORICO", "codigo": 20112, "descricao": "DIVERSOS", "tipoMovimento": "SAIDA" }
    ]
  }
  ```
- **Resposta `200 OK`:**
  ```json
  {
    "data": {
      "modelo": "gemini-4-hydrogen",
      "sugestoes": [
        {
          "chave": "HISTORICO:20112",
          "fonte": "HISTORICO",
          "codigo": 20112,
          "descricaoSanitizada": "DIVERSOS",
          "demonstracao": "DRE",
          "grupoDfc": "FCO",
          "linhaDre": "administrativas",
          "grupoBalanco": "passivo_circulante_outros",
          "confianca": "MEDIA",
          "justificativa": "Despesa operacional genérica recorrente sem vínculo direto com mercadoria.",
          "status": "PENDENTE_APROVACAO"
        }
      ]
    },
    "meta": { "version": "1.0.0", "gerencial": true }
  }
  ```

### 2.8 `POST /api/v1/finance/classifications/approve`
Persiste no overlay **GCS** (com fallback local em dev) as classificações revisadas e aprovadas pelo usuário (`ADR-009 D2`).

- **Body:**
  ```json
  {
    "aprovacoes": [
      {
        "fonte": "HISTORICO",
        "codigo": 20112,
        "grupoDfc": "FCO",
        "linhaDre": "administrativas",
        "grupoBalanco": "passivo_circulante_outros"
      }
    ]
  }
  ```
- **Resposta `200 OK`:** `{ "data": { "salvas": 1, "destino": "gcs" | "local" }, "meta": { ... } }`
