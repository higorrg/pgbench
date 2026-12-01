#!/bin/sh
# Recria o dataset do pgbench do zero a cada experimento, para que pgrust e
# postgres partam exatamente do mesmo estado. Usa sempre o mesmo cliente
# (pgbench da imagem postgres oficial) para os dois bancos.
set -eu

export PGHOST="${DB_HOST:-db}" PGPORT="${DB_PORT:-5432}" PGUSER="${DB_USER:-postgres}" PGPASSWORD="${DB_PASSWORD:-secret}"
DB="${DB_NAME:-pgbench}"
SCALE="${PGBENCH_SCALE:-10}"

until pg_isready -q; do echo "aguardando banco em $PGHOST:$PGPORT..."; sleep 1; done

psql -d postgres -tAc "SELECT version()"

if [ "$(psql -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname = '$DB'")" != "1" ]; then
  createdb "$DB"
fi

pgbench -i -s "$SCALE" "$DB"

# Índice para a consulta de histórico por conta (o pgbench não cria nenhum em pgbench_history)
psql -d "$DB" -v ON_ERROR_STOP=1 -c "CREATE INDEX IF NOT EXISTS pgbench_history_aid_idx ON pgbench_history (aid)"
psql -d "$DB" -v ON_ERROR_STOP=1 -c "ANALYZE"

psql -d "$DB" -c "SELECT 'accounts' t, count(*) FROM pgbench_accounts UNION ALL SELECT 'branches', count(*) FROM pgbench_branches UNION ALL SELECT 'tellers', count(*) FROM pgbench_tellers"
echo "dataset pronto (scale=$SCALE)"
