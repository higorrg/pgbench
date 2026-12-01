#!/usr/bin/env bash
# Executa um experimento completo contra um banco:
#   ./experiment.sh pgrust  |  ./experiment.sh postgres  |  ./experiment.sh iris
#
# 1. sobe o monitoramento (prometheus, grafana, renderer, cadvisor) se ainda não estiver de pé
# 2. para o banco/backend de qualquer outro experimento
# 3. sobe o banco escolhido, recria o dataset (pgbench -i; no IRIS o backend carrega o mesmo dataset),
#    sobe backend e simulador
# 4. espera o simulador terminar (TOTAL_MINUTES, padrão 120) e para banco/backend
#
# O Prometheus guarda os dados em volume, então todos os experimentos ficam
# disponíveis no mesmo dashboard para comparação.
#
# Variáveis úteis: TOTAL_MINUTES, BASE_RPS, PEAK_RPS, DB_POOL_SIZE, RUN_DIR (pasta dos logs; padrão results)
set -euo pipefail
cd "$(dirname "$0")"

TARGET="${1:-}"
case "$TARGET" in
  pgrust|postgres) SERVICES=("db-$TARGET" "init-$TARGET" "exporter-$TARGET" backend simulator)
                   STOP=(backend "exporter-$TARGET" "db-$TARGET") ;;
  iris)            SERVICES=(iris-volume-init db-iris backend-iris simulator)
                   STOP=(backend-iris db-iris) ;;
  *) echo "uso: $0 pgrust|postgres|iris" >&2; exit 1 ;;
esac

POOL="${DB_POOL_SIZE:-$(grep -E '^DB_POOL_SIZE=' .env | cut -d= -f2 | awk '{print $1}')}"
RUN_DIR="${RUN_DIR:-results}"

GRAFANA=http://localhost:3000
annotate() {
  curl -fsS -u admin:admin -H 'Content-Type: application/json' -X POST "$GRAFANA/api/annotations" \
    -d "{\"tags\":[\"experimento\",\"$TARGET\"],\"text\":\"$1\"}" >/dev/null 2>&1 || true
}

log() { echo "[$(date '+%F %T')] $*"; }

log "subindo monitoramento"
docker compose up -d prometheus grafana renderer cadvisor

log "parando qualquer experimento anterior"
docker compose --profile pgrust --profile postgres --profile iris stop \
  simulator backend backend-iris exporter-pgrust exporter-postgres db-pgrust db-postgres db-iris 2>/dev/null || true
docker compose --profile pgrust --profile postgres --profile iris rm -f \
  simulator backend backend-iris init-pgrust init-postgres iris-volume-init exporter-pgrust exporter-postgres 2>/dev/null || true

log "subindo $TARGET (pool=$POOL) + carga do dataset + backend + simulador"
docker compose --profile "$TARGET" up -d --build --force-recreate "${SERVICES[@]}"

for _ in $(seq 1 60); do curl -fs "$GRAFANA/api/health" >/dev/null && break; sleep 2; done
START_TS=$(date +%s)
annotate "início: $TARGET (pool $POOL)"
log "simulação em andamento — acompanhe em $GRAFANA (logs: docker logs -f pgbench-simulator)"

code=$(docker wait pgbench-simulator)
END_TS=$(date +%s)
annotate "fim: $TARGET (pool $POOL)"
log "simulador terminou (exit=$code). Resumo do k6:"
docker logs --tail 60 pgbench-simulator 2>&1

mkdir -p "$RUN_DIR"
docker logs pgbench-simulator > "$RUN_DIR/k6-$TARGET-pool$POOL-$(date +%Y%m%d-%H%M).log" 2>&1
printf '%s\t%s\t%s\t%s\t%s\n' "$TARGET" "$POOL" "$START_TS" "$END_TS" "$code" >> "$RUN_DIR/runs.tsv"

log "parando banco e backend de $TARGET (monitoramento continua de pé)"
docker compose --profile "$TARGET" stop "${STOP[@]}"
log "pronto"
exit "$code"
