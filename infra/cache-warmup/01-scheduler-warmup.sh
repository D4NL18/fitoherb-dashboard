#!/usr/bin/env bash
# Onda 3 (Performance): jobs idempotentes do Cloud Scheduler (OIDC) para pre-aquecimento
# dos snapshots L2 no GCS via POST /internal/v1/cache/warm-snapshots.
#
# Jobs gerenciados (regiao southamerica-east1, fuso America/Sao_Paulo ou America/Bahia):
#   1. fitoherb-cache-warmup-morning : 30 7 * * 1-6  (07:30 Seg-Sab)
#   2. fitoherb-cache-warmup-midday  : 0 13 * * 1-5  (13:00 Seg-Sex)
#
# Opcoes:
#   --dry-run   Mostra o plano e os comandos sem alterar recursos na GCP.
#   --run-now   Dispara o job matinal imediatamente apos criar/atualizar (teste de carga).
#
# Variaveis sobrescreviveis:
#   PROJECT_ID, REGION, SERVICE, SCHEDULER_SA_NAME, SCHEDULER_TZ,
#   JOB_MORNING, CRON_MORNING, JOB_MIDDAY, CRON_MIDDAY,
#   WARMUP_PATH, ATTEMPT_DEADLINE, FREE_SCHEDULER_JOBS,
#   ACCEPT_SCHEDULER_COST (yes|no), CACHE_WARMUP_TOKEN (opcional).
set -euo pipefail

: "${PROJECT_ID:=$(gcloud config get-value project 2>/dev/null || true)}"
: "${REGION:=southamerica-east1}"
: "${SERVICE:=fitoherb-dashboard}"
: "${SCHEDULER_SA_NAME:=sa-cache-warmup-scheduler}"
: "${SCHEDULER_TZ:=America/Sao_Paulo}"
: "${JOB_MORNING:=fitoherb-cache-warmup-morning}"
: "${CRON_MORNING:=30 7 * * 1-6}"
: "${JOB_MIDDAY:=fitoherb-cache-warmup-midday}"
: "${CRON_MIDDAY:=0 13 * * 1-5}"
: "${WARMUP_PATH:=/internal/v1/cache/warm-snapshots}"
: "${ATTEMPT_DEADLINE:=300s}"
: "${FREE_SCHEDULER_JOBS:=3}"
: "${ACCEPT_SCHEDULER_COST:=no}"
: "${CACHE_WARMUP_TOKEN:=}"

DRY_RUN=false
RUN_NOW=false
for arg in "$@"; do
  case "${arg}" in
    --dry-run) DRY_RUN=true ;;
    --run-now) RUN_NOW=true ;;
    -h|--help)
      sed -n '2,18p' "$0"
      exit 0
      ;;
    *)
      printf 'FALHA: argumento desconhecido: %s (use --dry-run ou --run-now)\n' "${arg}" >&2
      exit 1
      ;;
  esac
done

log()  { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
fail() { printf 'FALHA: %s\n' "$*" >&2; exit 1; }

[[ -n "${PROJECT_ID}" ]] || fail "Defina PROJECT_ID (export PROJECT_ID=fitoherb) ou rode 'gcloud config set project'."

SCHEDULER_SA="${SCHEDULER_SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

run_cmd() {
  if [[ "${DRY_RUN}" == true ]]; then
    printf '[DRY-RUN] %s\n' "$*"
  else
    "$@"
  fi
}

log "Projeto: ${PROJECT_ID} | Regiao: ${REGION} | Servico: ${SERVICE} | Fuso: ${SCHEDULER_TZ}"
if [[ "${DRY_RUN}" == true ]]; then
  log "Modo --dry-run ativo: nenhuma alteracao sera aplicada na GCP."
fi

# 1. Garantir APIs necessarias
run_cmd gcloud services enable cloudscheduler.googleapis.com iam.googleapis.com --project="${PROJECT_ID}"

# 2. Garantir Service Account dedicada com principio de menor privilegio (somente roles/run.invoker)
if gcloud iam service-accounts describe "${SCHEDULER_SA}" --project="${PROJECT_ID}" >/dev/null 2>&1; then
  log "Service Account ${SCHEDULER_SA} ja existe."
else
  log "Criando Service Account ${SCHEDULER_SA}..."
  run_cmd gcloud iam service-accounts create "${SCHEDULER_SA_NAME}" \
    --project="${PROJECT_ID}" \
    --display-name="Cloud Scheduler - Pre-warming de snapshots L2 (${SERVICE})"
fi

# 3. Resolver URL do servico Cloud Run alvo
SERVICE_URL="$(gcloud run services describe "${SERVICE}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --format='value(status.url)' 2>/dev/null || true)"

if [[ -z "${SERVICE_URL}" ]]; then
  if [[ "${DRY_RUN}" == true ]]; then
    SERVICE_URL="https://${SERVICE}-<hash>.a.run.app"
    log "AVISO (dry-run): servico ${SERVICE} nao encontrado em ${REGION}; usando URL ilustrativa ${SERVICE_URL}."
  else
    fail "Servico Cloud Run '${SERVICE}' nao encontrado em '${REGION}'. Faca o deploy primeiro ou rode 02-migrate-region-check.sh."
  fi
fi

log "Concedendo roles/run.invoker para ${SCHEDULER_SA} em ${SERVICE} (${REGION})..."
run_cmd gcloud run services add-iam-policy-binding "${SERVICE}" \
  --project="${PROJECT_ID}" \
  --region="${REGION}" \
  --member="serviceAccount:${SCHEDULER_SA}" \
  --role="roles/run.invoker" >/dev/null

# 4. Contagem FinOps de jobs do Cloud Scheduler na conta de faturamento (3 gratis; US$ 0,10/job excedente/mes)
count_jobs_in_project() {
  local p="$1" total=0 loc n
  for loc in $(gcloud scheduler locations list --project="${p}" --format='value(locationId)' 2>/dev/null || true); do
    n=$(gcloud scheduler jobs list --project="${p}" --location="${loc}" --format='value(name)' 2>/dev/null | wc -l)
    total=$((total + n))
  done
  echo "${total}"
}

BILLING_ACCOUNT="${BILLING_ACCOUNT:-$(gcloud billing projects describe "${PROJECT_ID}" --format='value(billingAccountName)' 2>/dev/null | sed 's#billingAccounts/##' || true)}"
TOTAL_JOBS=0
if [[ -n "${BILLING_ACCOUNT}" ]]; then
  for p in $(gcloud billing projects list --billing-account="${BILLING_ACCOUNT}" --format='value(projectId)' 2>/dev/null || true); do
    c=$(count_jobs_in_project "${p}")
    log "Projeto ${p}: ${c} job(s) do Scheduler."
    TOTAL_JOBS=$((TOTAL_JOBS + c))
  done
else
  log "AVISO: conta de faturamento nao identificada; contando apenas ${PROJECT_ID}."
  TOTAL_JOBS=$(count_jobs_in_project "${PROJECT_ID}")
fi

job_exists() {
  gcloud scheduler jobs describe "$1" --project="${PROJECT_ID}" --location="${REGION}" >/dev/null 2>&1
}

NEW_JOBS=0
job_exists "${JOB_MORNING}" || NEW_JOBS=$((NEW_JOBS + 1))
job_exists "${JOB_MIDDAY}"  || NEW_JOBS=$((NEW_JOBS + 1))
AFTER_JOBS=$((TOTAL_JOBS + NEW_JOBS))

if (( AFTER_JOBS > FREE_SCHEDULER_JOBS )); then
  EXCESS=$((AFTER_JOBS - FREE_SCHEDULER_JOBS))
  log "ATENCAO FINOPS: a conta ficara com ${AFTER_JOBS} job(s) (> ${FREE_SCHEDULER_JOBS} gratis). Custo estimado: ~US\$ 0,10 x ${EXCESS}/mes."
  if [[ "${DRY_RUN}" == false && "${ACCEPT_SCHEDULER_COST}" != "yes" ]]; then
    fail "Defina ACCEPT_SCHEDULER_COST=yes para confirmar o custo minimo de US\$ 0,10/job excedente e repita."
  fi
else
  log "FinOps OK: ${AFTER_JOBS} job(s) na conta (<= ${FREE_SCHEDULER_JOBS} gratis): US\$ 0,00."
fi

# 5. Criar ou atualizar cada job de forma idempotente (OIDC + backoff exponencial limitado)
TARGET_URI="${SERVICE_URL%/}${WARMUP_PATH}"

upsert_job() {
  local name="$1"
  local schedule="$2"
  local description="$3"

  local args=(
    --project="${PROJECT_ID}"
    --location="${REGION}"
    --schedule="${schedule}"
    --time-zone="${SCHEDULER_TZ}"
    --uri="${TARGET_URI}"
    --http-method=POST
    --attempt-deadline="${ATTEMPT_DEADLINE}"
    --max-retry-attempts=2
    --min-backoff=30s
    --max-backoff=120s
    --oidc-service-account-email="${SCHEDULER_SA}"
    --oidc-token-audience="${SERVICE_URL}"
  )

  if [[ -n "${CACHE_WARMUP_TOKEN}" ]]; then
    args+=(--update-headers="X-Internal-Token=${CACHE_WARMUP_TOKEN}")
  fi

  if job_exists "${name}"; then
    log "Atualizando job ${name} (${schedule} ${SCHEDULER_TZ} -> ${TARGET_URI})..."
    run_cmd gcloud scheduler jobs update http "${name}" "${args[@]}"
  else
    log "Criando job ${name} (${schedule} ${SCHEDULER_TZ} -> ${TARGET_URI})..."
    # Em create, a flag de headers e --headers (nao --update-headers)
    local create_args=()
    for a in "${args[@]}"; do
      if [[ "${a}" == --update-headers=* ]]; then
        create_args+=("--headers=${a#--update-headers=}")
      else
        create_args+=("${a}")
      fi
    done
    run_cmd gcloud scheduler jobs create http "${name}" "${create_args[@]}" --description="${description}"
  fi
}

upsert_job "${JOB_MORNING}" "${CRON_MORNING}" \
  "Onda 3: pre-warming matinal dos snapshots L2 no GCS (07:30 Seg-Sab)"

upsert_job "${JOB_MIDDAY}" "${CRON_MIDDAY}" \
  "Onda 3: pre-warming pos-almoco dos snapshots L2 no GCS (13:00 Seg-Sex)"

if [[ "${RUN_NOW}" == true ]]; then
  log "Disparando execucao manual imediata de ${JOB_MORNING}..."
  run_cmd gcloud scheduler jobs run "${JOB_MORNING}" --project="${PROJECT_ID}" --location="${REGION}"
fi

log "Concluido. Jobs configurados para POST ${TARGET_URI}."
