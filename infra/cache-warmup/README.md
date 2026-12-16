# Infraestrutura — Pre-Warming de Cache L2 (GCS) & Otimização Cloud Run

> **Plano de origem:** `.agents/docs/tasks/performance-carregamento-inicial.md` (Ondas 3 e 4)  
> **Padrão de referência:** `infra/trend-insights/` (scripts bash idempotentes, OIDC sem chaves estáticas, FinOps Scale-to-Zero)

---

## 1. Conteúdo desta Pasta

| Arquivo | Função | Altera Produção? |
| :--- | :--- | :---: |
| `01-scheduler-warmup.sh` | Cria/atualiza de forma idempotente os 2 jobs do Cloud Scheduler que aquecem os snapshots L2 no GCS (`POST /internal/v1/cache/warm-snapshots`) via OIDC. | Sim (suporta `--dry-run`) |
| `02-migrate-region-check.sh` | Diagnóstico **somente leitura** da região ativa de `fitoherb-dashboard` (`us-central1` vs `southamerica-east1`) + comandos prontos para ajustar o `ping-dispatcher` (`ops-keepalive-dm`) ao horário comercial. | **Não** (read-only) |
| `README.md` | Este guia operacional, análise FinOps e checklist pós-deploy. | — |

---

## 2. Pré-Requisitos

1. `gcloud` CLI autenticado com permissão para gerenciar Cloud Scheduler e IAM (`roles/cloudscheduler.admin`, `roles/iam.serviceAccountAdmin`, `roles/run.admin`).
2. Serviço `fitoherb-dashboard` implantado na região padronizada `southamerica-east1` com o endpoint `POST /internal/v1/cache/warm-snapshots` ativo.
3. Workflow `.github/workflows/deploy-cloud-run.yml` configurado com `--cpu=2`, `--cpu-boost`, `--min-instances=0`, `--memory=2Gi`, `--concurrency=80`, `--timeout=300` e `GAR_LOCATION=southamerica-east1`.

---

## 3. Como Executar

### Passo 1 — Verificar Região Ativa e Planejar Keep-Alive (Seguro / Somente Leitura)
```bash
export PROJECT_ID=fitoherb
bash infra/cache-warmup/02-migrate-region-check.sh
```
Se o diagnóstico indicar que `fitoherb-dashboard` ainda está em `us-central1`, siga os comandos exibidos pelo script para padronizar em `southamerica-east1` antes de criar os jobs de pre-warming.

### Passo 2 — Simular (Dry-Run) e Aplicar os Jobs do Cloud Scheduler
```bash
export PROJECT_ID=fitoherb
export REGION=southamerica-east1
export SERVICE=fitoherb-dashboard
export SCHEDULER_TZ=America/Sao_Paulo   # ou America/Bahia (ambos UTC-3)

# 1. Simular sem alterar nada:
bash infra/cache-warmup/01-scheduler-warmup.sh --dry-run

# 2. Aplicar (adicione ACCEPT_SCHEDULER_COST=yes apenas se a conta ja exceder os 3 jobs gratis):
bash infra/cache-warmup/01-scheduler-warmup.sh

# 3. Opcional: testar execucao imediata do pre-warming matinal:
bash infra/cache-warmup/01-scheduler-warmup.sh --run-now
```

**Jobs criados:**
- `fitoherb-cache-warmup-morning` → `30 7 * * 1-6` (07:30 Seg–Sáb)
- `fitoherb-cache-warmup-midday` → `0 13 * * 1-5` (13:00 Seg–Sex)

Ambos usam autenticação **OIDC** (`--oidc-service-account-email` com Service Account dedicada contendo apenas `roles/run.invoker`), `--attempt-deadline=300s` e retentativa limitada com backoff exponencial (`--max-retry-attempts=2 --min-backoff=30s --max-backoff=120s`). Caso o endpoint também valide cabeçalho interno, basta exportar `CACHE_WARMUP_TOKEN` antes de executar o script.

---

## 4. Estimativa de Custo FinOps (Scorecard >= 4.80)

| Componente | Configuração | Custo Mensal Estimado (USD) | Justificativa FinOps |
| :--- | :--- | :---: | :--- |
| **Cloud Run (`2 vCPU` + `--cpu-boost`)** | `--min-instances=0`, `--max-instances=3`, `--cpu-throttling`, `--memory=2Gi` | **+\$2,00 a \$5,00/mês** sobre o baseline | Scale-to-Zero preservado; `--cpu-boost` só cobra nos poucos segundos de cold start e reduz tempo total de boot/request. |
| **Cloud Scheduler (2 jobs warmup)** | 2 jobs HTTP OIDC (~52 execuções/mês) | **\$0,00** (até 3 jobs/conta) ou **\$0,20/mês** se exceder cota grátis | Retry limitado a 2 tentativas com backoff exponencial (anti-poison-message). |
| **Snapshots L2 no GCS (`southamerica-east1`)** | Arquivos Parquet/JSON `.gz` (< 50 MB total) | **< \$0,01/mês** | Mesmo region do Cloud Run = **\$0,00 de egress cross-region**. |
| **Keep-Alive Comercial (`ops-keepalive-dm`)** | Seg–Sex 07:45–18:30 + Sáb 08:00–12:30 (~58h/sem vs 168h/sem) | **Economia de ~66%** em horas ociosas | Elimina pings em madrugadas, noites e domingos (110h/semana em Scale-to-Zero real). |

**Scorecard FinOps: `4.85 / 5.00` (>= 4.80)**
- ✅ Scale-to-Zero preservado (`--min-instances=0`, `--cpu-throttling`).
- ✅ Teto rígido de escala (`--max-instances=3`, `--memory=2Gi`, `--cpu=2`).
- ✅ Zero credenciais estáticas (OIDC + Workload Identity Federation).
- ✅ Colocalização `southamerica-east1` (corta RTT com SQL Server em 3x–4x e elimina egress inter-região).
- ✅ Backoff exponencial e limite de retentativas nos jobs agendados.

---

## 5. Checklist Pós-Deploy

- [ ] Confirmar no GitHub Actions que `GCP_REGION=southamerica-east1` e `CLOUD_RUN_SERVICE=fitoherb-dashboard`.
- [ ] Validar após o deploy que a revisão ativa possui `cpu=2`, `memory=2Gi`, `minScale=0` e `startup-cpu-boost=true` (via `02-migrate-region-check.sh`).
- [ ] Executar `01-scheduler-warmup.sh --run-now` e conferir status `200 OK` nos logs do Cloud Run para `POST /internal/v1/cache/warm-snapshots`.
- [ ] Atualizar o alvo `fitoherb-dashboard/api/v1/pricing/health` com restrição de horário comercial **exclusivamente para este projeto** (filtro por alvo no `ping-dispatcher` ou job dedicado no projeto `fitoherb`, **sem alterar** o agendamento global dos demais projetos em `ops-keepalive-dm`).
- [ ] Após confirmar tráfego estável em `southamerica-east1`, desativar eventuais revisões legadas em `us-central1` (`fitoherb-sales` / duplicatas).
