#!/usr/bin/env python3
"""Resumo numérico de cada rodada do benchmark, a partir do Prometheus.

    python3 monitoring/tools/summary.py results/<run-id>/runs.tsv [http://localhost:9090]

Lê runs.tsv (target, pool, início epoch, fim epoch, exit) gravado pelo experiment.sh e,
para a janela de cada rodada, calcula as mesmas estatísticas da "Comparação executiva"
do dashboard. Grava summary.csv e summary.md ao lado do runs.tsv.

O summary.md traz três blocos:
  1. valores absolutos por banco;
  2. comparação relativa: cada banco como múltiplo da referência (postgres, se presente);
  3. melhor banco por métrica e quanto ele é melhor que o segundo colocado.
"""
import csv
import json
import os
import sys
import urllib.parse
import urllib.request

HTTP = 'http_server_requests_seconds_bucket{uri!~"/q.*",db_target="%(t)s"}'
HTTP_COUNT = 'http_server_requests_seconds_count{uri!~"/q.*",db_target="%(t)s"}'
DBCPU = 'sum(rate(container_cpu_usage_seconds_total{db_target="%(t)s"}[1m]))'
DBMEM = 'sum(container_memory_working_set_bytes{db_target="%(t)s"})'

METRICS = [
    ("http_p50_ms", f"histogram_quantile(0.50, sum by (le) (increase({HTTP}[%(r)s]))) * 1000"),
    ("http_p95_ms", f"histogram_quantile(0.95, sum by (le) (increase({HTTP}[%(r)s]))) * 1000"),
    ("http_p99_ms", f"histogram_quantile(0.99, sum by (le) (increase({HTTP}[%(r)s]))) * 1000"),
    ("http_p999_ms", f"histogram_quantile(0.999, sum by (le) (increase({HTTP}[%(r)s]))) * 1000"),
    ("requests", f"sum(increase({HTTP_COUNT}[%(r)s]))"),
    ("rps_avg", f"sum(increase({HTTP_COUNT}[%(r)s])) / %(secs)s"),
    ("error_pct", 'sum(increase(http_server_requests_seconds_count{uri!~"/q.*",status=~"5..",db_target="%(t)s"}[%(r)s]) or vector(0))'
                  f" / sum(increase({HTTP_COUNT}[%(r)s])) * 100"),
    ("db_cpu_avg_cores", f"avg_over_time({DBCPU}[%(r)s:15s])"),
    ("db_cpu_p95_cores", f"quantile_over_time(0.95, {DBCPU}[%(r)s:15s])"),
    ("db_cpu_max_cores", f"max_over_time({DBCPU}[%(r)s:15s])"),
    ("db_cpu_core_hours", 'sum(increase(container_cpu_usage_seconds_total{db_target="%(t)s"}[%(r)s])) / 3600'),
    ("db_mem_avg_mb", f"avg_over_time({DBMEM}[%(r)s:15s]) / 1e6"),
    ("db_mem_max_mb", f"max_over_time({DBMEM}[%(r)s:15s]) / 1e6"),
    ("db_mem_first10m_mb", f"avg_over_time({DBMEM}[10m:15s] offset %(off)s) / 1e6"),
    ("db_mem_last10m_mb", f"avg_over_time({DBMEM}[10m:15s]) / 1e6"),
]


# Direção de cada métrica: -1 = menor é melhor, +1 = maior é melhor, 0 = informativa (não ranqueia)
DIRECTION = {
    "http_p50_ms": -1, "http_p95_ms": -1, "http_p99_ms": -1, "http_p999_ms": -1,
    "requests": +1, "rps_avg": +1, "error_pct": -1,
    "db_cpu_avg_cores": -1, "db_cpu_p95_cores": -1, "db_cpu_max_cores": -1, "db_cpu_core_hours": -1,
    "cpu_ms_per_req": -1,
    "db_mem_avg_mb": -1, "db_mem_max_mb": -1, "db_mem_first10m_mb": 0, "db_mem_last10m_mb": -1,
    "db_mem_growth_mb": -1,
}
LABELS = {
    "http_p50_ms": "Latência p50 (ms)", "http_p95_ms": "Latência p95 (ms)", "http_p99_ms": "Latência p99 (ms)",
    "http_p999_ms": "Latência p99,9 (ms)", "requests": "Requisições atendidas", "rps_avg": "Vazão média (req/s)",
    "error_pct": "Taxa de erro (%)", "db_cpu_avg_cores": "CPU média (cores)", "db_cpu_p95_cores": "CPU p95 (cores)",
    "db_cpu_max_cores": "CPU pico (cores)", "db_cpu_core_hours": "CPU total (core·h)",
    "cpu_ms_per_req": "CPU por requisição (ms de core)", "db_mem_avg_mb": "Memória média (MB)",
    "db_mem_max_mb": "Memória pico (MB)", "db_mem_first10m_mb": "Memória 10 min iniciais (MB)",
    "db_mem_last10m_mb": "Memória 10 min finais (MB)", "db_mem_growth_mb": "Crescimento de memória (MB)",
}


TIE = 0.02  # diferenças menores que 2% são tratadas como empate (ruído de medição)


def br(text):
    """1,234.5 -> 1.234,5 (formato brasileiro)."""
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def fmt(v):
    if v != v:  # NaN
        return "—"
    if abs(v) >= 1000:
        return br(f"{v:,.0f}")
    if abs(v) >= 10:
        return br(f"{v:,.1f}")
    if v == 0:
        return "0"
    return br(f"{v:.3g}")


def ratio_text(v, ref):
    """v como múltiplo de ref, em linguagem direta."""
    if v != v or ref != ref:
        return "—"
    if ref == 0:
        return "=" if v == 0 else "—"
    r = v / ref
    if abs(r - 1) < 0.005:
        return "1,00×"
    return br(f"{r:,.2f}×")


def better_by(best, second, direction):
    """Quanto o melhor é melhor que o segundo, em texto."""
    if best != best or second != second:
        return "—"
    if best == second:
        return "empate"
    if direction < 0:
        if best <= 0:
            return "—" if second <= 0 else "zero vs " + fmt(second)
        return br(f"{second / best:,.1f}× menor")
    if second <= 0:
        return "—"
    return br(f"{best / second:,.2f}× maior")


def query(prom, expr, at):
    url = f"{prom}/api/v1/query?" + urllib.parse.urlencode({"query": expr, "time": at})
    with urllib.request.urlopen(url, timeout=60) as r:
        res = json.load(r)["data"]["result"]
    return float(res[0]["value"][1]) if res else float("nan")


def main():
    runs = sys.argv[1]
    prom = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:9090"
    out_dir = os.path.dirname(runs)
    rows = []
    with open(runs) as f:
        for target, pool, start, end, code in csv.reader(f, delimiter="\t"):
            secs = int(end) - int(start)
            ctx = {"t": target, "r": f"{secs}s", "secs": secs, "off": f"{max(secs - 600, 0)}s"}
            row = {"target": target, "pool": pool, "start": start, "end": end, "minutes": round(secs / 60, 1), "k6_exit": code}
            for name, expr in METRICS:
                row[name] = round(query(prom, expr % ctx, end), 3)
            # métricas derivadas
            reqs = row["requests"]
            row["cpu_ms_per_req"] = round(row["db_cpu_core_hours"] * 3600 * 1000 / reqs, 4) if reqs else float("nan")
            row["db_mem_growth_mb"] = round(row["db_mem_last10m_mb"] - row["db_mem_first10m_mb"], 1)
            rows.append(row)

    with open(os.path.join(out_dir, "summary.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    metrics = [m for m in DIRECTION if m in rows[0]]
    names = [r["target"] for r in rows]
    ref = "postgres" if "postgres" in names else names[0]
    refrow = next(r for r in rows if r["target"] == ref)
    md = []
    md.append("## 1. Valores absolutos\n")
    md.append(f"Pool {rows[0]['pool']} · " + " · ".join(f"{r['target']}: {r['minutes']} min (k6 exit {r['k6_exit']})" for r in rows) + "\n")
    md.append("| métrica | " + " | ".join(names) + " |")
    md.append("|---|" + "---:|" * len(rows))
    for m in metrics:
        md.append(f"| {LABELS[m]} | " + " | ".join(fmt(r[m]) for r in rows) + " |")

    md.append(f"\n## 2. Relativo ao {ref} ({ref} = 1,00×)\n")
    md.append("Abaixo de 1,00× é menor que o " + ref + "; para latência, erro, CPU e memória, menor é melhor.\n")
    others = [r for r in rows if r["target"] != ref]
    md.append("| métrica | " + " | ".join(r["target"] for r in others) + " |")
    md.append("|---|" + "---:|" * len(others))
    for m in metrics:
        if DIRECTION[m] == 0 or m == "db_mem_growth_mb":
            continue
        md.append(f"| {LABELS[m]} | " + " | ".join(ratio_text(r[m], refrow[m]) for r in others) + " |")

    md.append("\n## 3. Melhor por métrica\n")
    md.append("| métrica | melhor | vantagem sobre o seguinte | ordem |")
    md.append("|---|---|---|---|")
    for m in metrics:
        d = DIRECTION[m]
        valid = [r for r in rows if r[m] == r[m]]
        if d == 0 or len(valid) < 2:
            continue
        ranked = sorted(valid, key=lambda r: r[m] * (-d))
        # agrupa bancos empatados (diferença < TIE) em sequência
        groups = [[ranked[0]]]
        for r in ranked[1:]:
            prev = groups[-1][-1][m]
            hi, lo = max(abs(prev), abs(r[m])), min(abs(prev), abs(r[m]))
            if prev == r[m] or (lo > 0 and hi / lo < 1 + TIE):
                groups[-1].append(r)
            else:
                groups.append([r])
        order = " > ".join(" ≈ ".join(r["target"] for r in g) for g in groups)
        if len(groups) == 1:
            md.append(f"| {LABELS[m]} | empate (< {TIE:.0%}) | — | {order} |")
            continue
        leaders = groups[0]
        lead = " ≈ ".join(f"**{r['target']}**" for r in leaders)
        if len(leaders) > 1:
            lead += f" (empate < {TIE:.0%})"
        md.append(f"| {LABELS[m]} | {lead} | {better_by(leaders[-1][m], groups[1][0][m], d)} | {order} |")
    md.append("\n*Números brutos; a interpretação (contexto, ressalvas e conclusão) fica fora deste arquivo.*")
    with open(os.path.join(out_dir, "summary.md"), "w") as f:
        f.write("\n".join(md) + "\n")
    print(open(os.path.join(out_dir, "summary.md")).read())


if __name__ == "__main__":
    main()
