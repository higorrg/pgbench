#!/usr/bin/env bash
# Exporta os gráficos da "Comparação executiva" como PNG para uso em apresentações.
#
#   ./export-panels.sh "2026-11-29 08:55" "2026-11-29 13:10"          # intervalo (horário local)
#   THEME=dark WIDTH=1920 HEIGHT=1080 ./export-panels.sh "<de>" "<até>"
#
# Os PNGs vão para results/png/<de>_<até>/. O intervalo precisa cobrir os experimentos a comparar.
set -euo pipefail
cd "$(dirname "$0")"

FROM="${1:?uso: $0 \"AAAA-MM-DD HH:MM\" \"AAAA-MM-DD HH:MM\"}"
TO="${2:?uso: $0 \"AAAA-MM-DD HH:MM\" \"AAAA-MM-DD HH:MM\"}"
THEME="${THEME:-light}" WIDTH="${WIDTH:-1600}" HEIGHT="${HEIGHT:-800}"
GRAFANA=http://localhost:3000
# aceita "AAAA-MM-DD HH:MM" ou epoch com @ (ex.: @1795913030)
from_ms=$(( $(date -d "$FROM" +%s) * 1000 ))
to_ms=$(( $(date -d "$TO" +%s) * 1000 ))
out="${OUT_DIR:-results/png/$(date -d "$FROM" +%Y%m%d-%H%M)_$(date -d "$TO" +%Y%m%d-%H%M)}"
mkdir -p "$out"

curl -fsS "$GRAFANA/api/dashboards/uid/pgbench-lab" | python3 -c '
import sys, json, re, unicodedata
d = json.load(sys.stdin)["dashboard"]
for p in d["panels"]:
    if p["type"] == "barchart":
        slug = unicodedata.normalize("NFKD", p["title"]).encode("ascii", "ignore").decode()
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", slug).strip("-").lower()
        print(p["id"], slug)
' | while read -r id slug; do
  curl -fsS -o "$out/$slug.png" \
    "$GRAFANA/render/d-solo/pgbench-lab/x?orgId=1&panelId=$id&from=$from_ms&to=$to_ms&width=$WIDTH&height=$HEIGHT&theme=$THEME&tz=$(timedatectl show -p Timezone --value 2>/dev/null || echo UTC)"
  echo "  $out/$slug.png"
done
