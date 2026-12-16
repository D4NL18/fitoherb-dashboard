#!/usr/bin/env bash
# Onda 4 (Infra & FinOps): verificacao SOMENTE LEITURA (dry-run por padrao) da regiao ativa
# do servico fitoherb-dashboard no projeto fitoherb (us-central1 vs southamerica-east1) e guia
# com comandos exatos para atualizar o ping-dispatcher (ops-keepalive-dm) para horario comercial.
#
# Este script NAO executa nenhuma alteracao destrutiva em producao.
#
# Variaveis sobrescreviveis:
#   PROJECT_ID         (padrao: fitoherb)
#   SERVICE            (padrao: fitoherb-dashboard)
#   LEGACY_SERVICE     (padrao: fitoherb-sales)
#   TARGET_REGION      (padrao: southamerica-east1)
#   ALT_REGION         (padrao: us-central1)
#   KEEPALIVE_PROJECT  (padrao: ops-keepalive-dm)
#   KEEPALIVE_TZ       (padrao: America/Sao_Paulo)
set -euo pipefail

: "${PROJECT_ID:=fitoherb}"
: "${SERVICE:=fitoherb-dashboard}"
: "${LEGACY_SERVICE:=fitoherb-sales}"
: "${TARGET_REGION:=southamerica-east1}"
: "${ALT_REGION:=us-central1}"
: "${KEEPALIVE_PROJECT:=ops-keepalive-dm}"
: "${KEEPALIVE_TZ:=America/Sao_Paulo}"

log()  { printf '[%s] %s\n' "$(date +%H:%M:%S)" "$*"; }
hr()   { printf '%s\n' "------------------------------------------------------------------------"; }

inspect_service() {
  local svc="$1"
  local reg="$2"
  local out
  if out="$(gcloud run services describe "${svc}" \
    --project="${PROJECT_ID}" \
    --region="${reg}" \
    --format="value(status.url,status.latestReadyRevisionName,spec.template.spec.containers[0].resources.limits.cpu,spec.template.spec.containers[0].resources.limits.memory,spec.template.metadata.annotations['autoscaling.knative.dev/minScale'],spec.template.metadata.annotations['run.googleapis.com/startup-cpu-boost'])" 2>/dev/null)"; then
    printf '%s' "${out}"
    return 0
  fi
  return 1
}

hr
log "Verificacao de regiao Cloud Run (SOMENTE LEITURA / DRY-RUN)"
log "Projeto: ${PROJECT_ID} | Servico: ${SERVICE} | Regiao alvo: ${TARGET_REGION}"
hr

SP_INFO=""
US_INFO=""
LEGACY_US_INFO=""

if SP_INFO="$(inspect_service "${SERVICE}" "${TARGET_REGION}")"; then
  IFS=$'\t' read -r SP_URL SP_REV SP_CPU SP_MEM SP_MIN SP_BOOST <<< "${SP_INFO}"
  log "[ATIVO] ${SERVICE} em ${TARGET_REGION}:"
  printf '        URL=%s | Rev=%s | CPU=%s | Mem=%s | minScale=%s | cpuBoost=%s\n' \
    "${SP_URL}" "${SP_REV}" "${SP_CPU:-1}" "${SP_MEM:-?}" "${SP_MIN:-0}" "${SP_BOOST:-false}"
else
  log "[AUSENTE] ${SERVICE} NAO encontrado em ${TARGET_REGION}."
fi

if US_INFO="$(inspect_service "${SERVICE}" "${ALT_REGION}")"; then
  IFS=$'\t' read -r US_URL US_REV US_CPU US_MEM US_MIN US_BOOST <<< "${US_INFO}"
  log "[ATIVO] ${SERVICE} em ${ALT_REGION}:"
  printf '        URL=%s | Rev=%s | CPU=%s | Mem=%s | minScale=%s | cpuBoost=%s\n' \
    "${US_URL}" "${US_REV}" "${US_CPU:-1}" "${US_MEM:-?}" "${US_MIN:-0}" "${US_BOOST:-false}"
else
  log "[AUSENTE] ${SERVICE} NAO encontrado em ${ALT_REGION}."
fi

if LEGACY_US_INFO="$(inspect_service "${LEGACY_SERVICE}" "${ALT_REGION}")"; then
  IFS=$'\t' read -r LEG_URL LEG_REV _ _ _ _ <<< "${LEGACY_US_INFO}"
  log "[LEGADO] ${LEGACY_SERVICE} ainda ativo em ${ALT_REGION}: ${LEG_URL} (Rev=${LEG_REV})"
fi

hr
log "Diagnostico de Regiao (Latencia SQL Server Brasil x Cloud Run)"
hr

ACTIVE_URL="${SP_URL:-${US_URL:-https://dashboard.fitoherb.com.br}}"

if [[ -n "${SP_INFO}" && -z "${US_INFO}" ]]; then
  log "OK: ${SERVICE} esta padronizado exclusivamente em ${TARGET_REGION} (Sao Paulo)."
  log "Proximo passo: validar que CPU=2 e cpuBoost=true apos o proximo deploy do workflow."
elif [[ -n "${SP_INFO}" && -n "${US_INFO}" ]]; then
  cat <<EOF
[ATENCAO] Servico '${SERVICE}' existe em DUAS regioes (${TARGET_REGION} e ${ALT_REGION}).
Verifique qual regiao recebe o dominio customizado antes de remover a duplicata:

  # 1. Conferir mapeamento de dominio customizado nas duas regioes:
  gcloud beta run domain-mappings list --project=${PROJECT_ID} --region=${TARGET_REGION}
  gcloud beta run domain-mappings list --project=${PROJECT_ID} --region=${ALT_REGION}

  # 2. Garantir no GitHub (Settings -> Variables -> Actions):
  #    GCP_REGION = ${TARGET_REGION}
  #    CLOUD_RUN_SERVICE = ${SERVICE}

  # 3. Somente apos confirmar que o dominio e o keep-alive apontam para ${TARGET_REGION}, remover ${ALT_REGION}:
  # gcloud run services delete ${SERVICE} --project=${PROJECT_ID} --region=${ALT_REGION}
EOF
elif [[ -z "${SP_INFO}" && -n "${US_INFO}" ]]; then
  cat <<EOF
[ALERTA DE LATENCIA] '${SERVICE}' esta ativo apenas em ${ALT_REGION} (EUA).
Como o SQL Server esta no Brasil, cada query paga ~130-180ms extras de RTT intercontinental.

Plano seguro de migracao para ${TARGET_REGION} (execute manualmente apos validar):

  # 1. Garantir repositorio Artifact Registry em ${TARGET_REGION} (se ainda nao existir):
  gcloud artifacts repositories describe fitoherb-repo \\
    --project=${PROJECT_ID} --location=${TARGET_REGION} || \\
  gcloud artifacts repositories create fitoherb-repo \\
    --project=${PROJECT_ID} --location=${TARGET_REGION} --repository-format=docker

  # 2. Definir/confirmar variaveis do repositorio GitHub (Settings -> Variables -> Actions):
  #    GCP_REGION = ${TARGET_REGION}
  #    CLOUD_RUN_SERVICE = ${SERVICE}

  # 3. Disparar workflow 'CI/CD Pipeline - Cloud Run Deploy' (workflow_dispatch na main)
  #    para criar a revisao em ${TARGET_REGION} com --cpu=2 e --cpu-boost.

  # 4. Validar healthcheck na nova URL de ${TARGET_REGION}:
  NEW_URL=\$(gcloud run services describe ${SERVICE} --project=${PROJECT_ID} --region=${TARGET_REGION} --format='value(status.url)')
  curl -fsS "\${NEW_URL}/api/v1/pricing/health"

  # 5. Migrar dominio customizado (ex.: dashboard.fitoherb.com.br) para ${TARGET_REGION}
  #    e atualizar o Cloud Scheduler (infra/cache-warmup/01-scheduler-warmup.sh).

  # 6. Somente apos validar trafego em ${TARGET_REGION}, desativar o servico antigo em ${ALT_REGION}:
  # gcloud run services delete ${SERVICE} --project=${PROJECT_ID} --region=${ALT_REGION}
EOF
else
  log "AVISO: '${SERVICE}' nao foi encontrado nem em ${TARGET_REGION} nem em ${ALT_REGION} (verifique PROJECT_ID e autenticacao gcloud)."
fi

hr
log "Guia de Atualizacao do Keep-Alive Centralizado (${KEEPALIVE_PROJECT} / ping-dispatcher)"
hr

cat <<EOF
Objetivo FinOps (ISOLADO EXCLUSIVAMENTE PARA '${SERVICE}' — SEM MEXER NOS OUTROS PROJETOS):
  - NAO alterar o cron global do 'ping-dispatcher' em '${KEEPALIVE_PROJECT}' (outros projetos permanecem intactos).
  - Apontar o alvo deste projeto para '${SERVICE}' (em vez do legado '${LEGACY_SERVICE}').
  - Aplicar restricao de horario comercial APENAS para '${SERVICE}' (Seg-Sex 07:45-18:30, Sab 08:00-12:30,
    fuso ${KEEPALIVE_TZ}), preservando Scale-to-Zero a noite, madrugada e domingos (~66% menos horas ativas).

URL de healthcheck alvo (isenta de auth por P-033):
  ${ACTIVE_URL%/}/api/v1/pricing/health

Opcao 1 (Recomendada — filtro por alvo no 'gcp-keepalive-dispatcher', sem alterar o cron global):
  1. No repositorio 'gcp-keepalive-dispatcher', atualize a entrada deste projeto trocando
     '${LEGACY_SERVICE}' por:
       ${ACTIVE_URL%/}/api/v1/pricing/health
  2. Adicione a restricao de janela horaria (Seg-Sex 07:45-18:30, Sab 08:00-12:30 em ${KEEPALIVE_TZ})
     EXCLUSIVAMENTE na configuracao do alvo '${SERVICE}'.
  3. Mantenha o Cloud Scheduler global de '${KEEPALIVE_PROJECT}' inalterado para os demais projetos.

Opcao 2 (Job dedicado apenas no projeto '${PROJECT_ID}', removendo este alvo do dispatcher global):
  1. Remova '${LEGACY_SERVICE}' / '${SERVICE}' da lista do 'ping-dispatcher' (sem alterar outros alvos).
  2. Crie um job dedicado neste projeto '${PROJECT_ID}' (so para '${SERVICE}'):
     gcloud scheduler jobs create http fitoherb-dashboard-keepalive \\
       --project=${PROJECT_ID} \\
       --location=${TARGET_REGION} \\
       --schedule="*/10 8-18 * * 1-5" \\
       --time-zone="${KEEPALIVE_TZ}" \\
       --http-method=GET \\
       --uri="${ACTIVE_URL%/}/api/v1/pricing/health"
EOF

hr
log "Verificacao concluida (nenhuma alteracao foi aplicada)."
