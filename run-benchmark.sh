#!/usr/bin/env bash
# Benchmark reproduzível: pgrust × postgres × InterSystems IRIS, um banco por vez.
#
#   ./run-benchmark.sh                      # rodada oficial (TOTAL_MINUTES do .env, padrão 120 min por banco)
#   ./run-benchmark.sh --smoke              # validação rápida do pipeline (6 min por banco)
#   ./run-benchmark.sh --minutes 60 --targets "pgrust postgres"
#   ./run-benchmark.sh --foreground         # não destaca do terminal
#
# O que faz:
#   1. verifica pré-requisitos (docker, compose v2, curl, python3, portas livres, CPUs)
#   2. baixa as imagens fixadas no compose (sequencialmente) e compila o backend
#   3. clean slate: remove containers e volumes do laboratório (Prometheus e Grafana inclusive)
#      — use --keep-data para preservar dados de rodadas anteriores
#   4. sobe o monitoramento e roda cada banco em sequência (experiment.sh), com pausa entre eles
#   5. grava em results/<run-id>/: benchmark.log, environment.txt, runs.tsv, logs do k6,
#      summary.csv / summary.md (Prometheus) e PNGs dos gráficos executivos
#
# Por padrão o script se destaca do terminal (sobrevive a logout); acompanhe com
#   tail -f results/<run-id>/benchmark.log
set -euo pipefail
cd "$(dirname "$0")"

TARGETS="pgrust postgres iris"
MINUTES=""
SMOKE=0
KEEP_DATA=0
FOREGROUND=0
COOLDOWN="${COOLDOWN:-300}"
while [ $# -gt 0 ]; do
  case "$1" in
    --smoke) SMOKE=1 ;;
    --targets) TARGETS="$2"; shift ;;
    --minutes) MINUTES="$2"; shift ;;
    --keep-data) KEEP_DATA=1 ;;
    --foreground) FOREGROUND=1 ;;
    -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
    *) echo "opção desconhecida: $1 (veja --help)" >&2; exit 1 ;;
  esac
  shift
done
if [ "$SMOKE" = 1 ]; then MINUTES="${MINUTES:-6}"; COOLDOWN="${COOLDOWN_SMOKE:-30}"; fi
for t in $TARGETS; do
  case "$t" in pgrust|postgres|iris) ;; *) echo "target inválido: $t" >&2; exit 1 ;; esac
done

SUFFIX=""; if [ "$SMOKE" = 1 ]; then SUFFIX=-smoke; fi
RUN_ID="${RUN_ID:-$(date +%Y%m%d-%H%M)$SUFFIX}"
RUN_DIR="results/$RUN_ID"
mkdir -p "$RUN_DIR"

# Destaca do terminal: re-executa a si mesmo com setsid/nohup e sai.
if [ "$FOREGROUND" = 0 ] && [ -z "${BENCH_CHILD:-}" ]; then
  args=(--foreground --targets "$TARGETS")
  if [ -n "$MINUTES" ]; then args+=(--minutes "$MINUTES"); fi
  if [ "$SMOKE" = 1 ]; then args+=(--smoke); fi
  if [ "$KEEP_DATA" = 1 ]; then args+=(--keep-data); fi
  BENCH_CHILD=1 RUN_ID="$RUN_ID" COOLDOWN="$COOLDOWN" setsid nohup "$0" "${args[@]}" > "$RUN_DIR/benchmark.log" 2>&1 < /dev/null &
  echo "benchmark iniciado em segundo plano (pid $!)"
  echo "  log:     tail -f $RUN_DIR/benchmark.log"
  echo "  grafana: http://localhost:3000/d/pgbench-lab"
  exit 0
fi
if [ -z "${BENCH_CHILD:-}" ]; then exec > >(tee -a "$RUN_DIR/benchmark.log") 2>&1; fi

log() { echo "[$(date '+%F %T')] $*"; }
die() { log "ERRO: $*"; exit 1; }
COMPOSE=(docker compose --profile pgrust --profile postgres --profile iris)
envval() { grep -E "^$1=" .env | cut -d= -f2 | awk '{print $1}'; }

# 1. pré-requisitos ---------------------------------------------------------------------------
log "verificando pré-requisitos"
for c in docker curl python3; do command -v "$c" >/dev/null || die "comando '$c' não encontrado"; done
docker compose version >/dev/null 2>&1 || die "docker compose v2 não encontrado"
docker info >/dev/null 2>&1 || die "o daemon do docker não está acessível para este usuário"
need=$(python3 -c "print(int(${DB_CPUS:-$(envval DB_CPUS)} + ${BACKEND_CPUS:-$(envval BACKEND_CPUS)} + ${SIMULATOR_CPUS:-$(envval SIMULATOR_CPUS)} + 1 + 0.999))")
if [ "$(nproc)" -lt "$need" ]; then
  log "AVISO: $(nproc) CPUs no host; recomendado >= $need para banco, backend e simulador não disputarem CPU"
fi

# 2. imagens --------------------------------------------------------------------------------------
log "baixando imagens (sequencialmente)"
for img in $("${COMPOSE[@]}" config --images | sort -u | grep -v '^pgbench-backend'); do
  docker image inspect "$img" >/dev/null 2>&1 || { log "  pull $img"; docker pull -q "$img" >/dev/null; }
done
log "compilando o backend"
"${COMPOSE[@]}" build backend

# 3. clean slate -----------------------------------------------------------------------------------
if [ "$KEEP_DATA" = 0 ]; then
  log "clean slate: removendo containers e volumes do laboratório"
  "${COMPOSE[@]}" down -v --remove-orphans
else
  "${COMPOSE[@]}" stop simulator backend backend-iris db-pgrust db-postgres db-iris 2>/dev/null || true
fi
if command -v ss >/dev/null; then
  for p in 3000 9090 8080 "${DB_HOST_PORT:-$(envval DB_HOST_PORT)}" 52773; do
    if ss -ltnH "sport = :$p" | grep -q . && ! docker ps --format '{{.Ports}}' | grep -q ":$p->"; then
      die "porta $p já está em uso por outro processo"
    fi
  done
fi

# ambiente (reprodutibilidade) ---------------------------------------------------------------------
{
  echo "run_id: $RUN_ID"; echo "data: $(date -Is)"; echo "targets: $TARGETS"
  echo "minutes_per_target: ${MINUTES:-$(envval TOTAL_MINUTES)}"; echo "cooldown_s: $COOLDOWN"
  echo; echo "## host"
  echo "kernel: $(uname -srm)"; echo "cpus: $(nproc)"
  grep -m1 'model name' /proc/cpuinfo 2>/dev/null || true
  free -h 2>/dev/null | sed -n 2p || true
  echo "docker: $(docker version --format '{{.Server.Version}}')"; echo "compose: $(docker compose version --short)"
  echo; echo "## .env"; cat .env
  echo; echo "## imagens"
  for img in $("${COMPOSE[@]}" config --images | sort -u); do
    echo "$img $(docker image inspect --format '{{index .RepoDigests 0}}' "$img" 2>/dev/null || docker image inspect --format '{{.Id}}' "$img")"
  done
} > "$RUN_DIR/environment.txt"

# 4. monitoramento + rodadas -----------------------------------------------------------------------
log "subindo monitoramento"
"${COMPOSE[@]}" up -d prometheus grafana renderer cadvisor
for url in http://localhost:9090/-/ready http://localhost:3000/api/health; do
  for _ in $(seq 1 90); do curl -fs "$url" >/dev/null && break; sleep 2; done
  curl -fs "$url" >/dev/null || die "$url não respondeu"
done

export RUN_DIR
if [ -n "$MINUTES" ]; then export TOTAL_MINUTES="$MINUTES"; fi
: > "$RUN_DIR/runs.tsv"
first=1
for t in $TARGETS; do
  if [ "$first" = 0 ]; then log "pausa de ${COOLDOWN}s entre rodadas"; sleep "$COOLDOWN"; fi
  first=0
  log "=== rodada: $t ==="
  rc=0; ./experiment.sh "$t" || rc=$?
  log "=== $t terminou (exit=$rc) ==="
done

# 5. resultados ------------------------------------------------------------------------------------
sleep 20   # último scrape
log "resumo numérico (Prometheus)"
python3 monitoring/tools/summary.py "$RUN_DIR/runs.tsv" || log "AVISO: falha ao gerar o resumo"
from=$(head -1 "$RUN_DIR/runs.tsv" | cut -f3); to=$(tail -1 "$RUN_DIR/runs.tsv" | cut -f4)
log "exportando gráficos executivos (PNG)"
OUT_DIR="$RUN_DIR/png" ./export-panels.sh "@$((from - 60))" "@$((to + 60))" || log "AVISO: falha ao exportar PNGs"
log "concluído: $RUN_DIR"
log "dashboard da rodada: http://localhost:3000/d/pgbench-lab?from=$(( (from - 60) * 1000 ))&to=$(( (to + 60) * 1000 ))"
