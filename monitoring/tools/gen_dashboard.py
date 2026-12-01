import json, sys

DS = {"type": "prometheus", "uid": "prometheus"}
panels = []
y = 0
pid = 0


def nid():
    global pid
    pid += 1
    return pid


def row(title):
    global y
    panels.append({"type": "row", "title": title, "id": nid(), "collapsed": False,
                   "gridPos": {"h": 1, "w": 24, "x": 0, "y": y}, "panels": []})
    y += 1


def tgt(expr, legend="", instant=False, fmt="time_series", ref="A"):
    t = {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": ref, "format": fmt}
    if instant:
        t["instant"] = True
        t["range"] = False
    else:
        t["range"] = True
    return t


def panel(ptype, title, targets, x, w, h, unit=None, desc="", options=None, field=None, overrides=None):
    fc = {"defaults": {"unit": unit} if unit else {}, "overrides": overrides or []}
    if field:
        fc["defaults"].update(field)
    p = {"type": ptype, "title": title, "description": desc, "id": nid(), "datasource": DS,
         "gridPos": {"h": h, "w": w, "x": x, "y": y},
         "targets": [dict(t, refId=chr(65 + i)) for i, t in enumerate(targets)],
         "fieldConfig": fc, "options": options or {}}
    panels.append(p)
    return p


def advance(h):
    global y
    y += h


DB_COLORS = [
    {"matcher": {"id": "byRegexp", "options": ".*pgrust.*"},
     "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "orange"}}]},
    {"matcher": {"id": "byRegexp", "options": ".*postgres.*"},
     "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "blue"}}]},
    {"matcher": {"id": "byRegexp", "options": ".*iris.*"},
     "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "green"}}]},
]
DB_FIXED = {"pgrust": "orange", "postgres": "blue", "iris": "green"}
DBS = ["pgrust", "postgres", "iris"]
TS = {"legend": {"displayMode": "table", "placement": "bottom", "calcs": ["mean", "max"]},
      "tooltip": {"mode": "multi", "sort": "desc"}}
HTTP = 'http_server_requests_seconds_bucket{uri!~"/q.*"}'
DBCPU = 'sum by (db_target) (rate(container_cpu_usage_seconds_total{db_target!=""}[1m]))'
DBMEM = 'sum by (db_target) (container_memory_working_set_bytes{db_target!=""})'

# ---------------------------------------------------------------- executiva
def lr(expr, label, value):
    return f'label_replace({expr}, "{label}", "{value}", "", "")'


def exec_bar(title, expr, category, unit, x, w, h, desc="", numeric_x=False, decimals=None, x_unit=None,
             group_width=0.75, soft_max=None, hard_max=None):
    """Barras verticais agrupadas: uma categoria por grupo, uma barra por banco."""
    xname = f"{category}\\db_target"
    transformations = [
        {"id": "groupingToMatrix", "options": {"columnField": "db_target", "rowField": category,
                                               "valueField": "Value", "emptyValue": "null"}},
    ]
    if numeric_x:
        transformations.append({"id": "convertFieldType", "options": {
            "conversions": [{"targetField": xname, "destinationType": "number"}], "fields": {}}})
    transformations.append({"id": "sortBy", "options": {"sort": [{"field": xname, "desc": False}]}})
    transformations.append({"id": "organize", "options": {"indexByName": {xname: 0, "pgrust": 1, "postgres": 2, "iris": 3}}})
    overrides = list(DB_COLORS)
    if x_unit:
        overrides.append({"matcher": {"id": "byName", "options": xname},
                          "properties": [{"id": "unit", "value": x_unit}]})
    field = {"color": {"mode": "palette-classic"}, "min": 0,
             "custom": {"fillOpacity": 90, "lineWidth": 0, "axisSoftMin": 0}}
    if soft_max is not None:
        field["custom"]["axisSoftMax"] = soft_max
    if hard_max is not None:
        field["max"] = hard_max
    if decimals is not None:
        field["decimals"] = decimals
    p = panel("barchart", title, [tgt(expr, "", instant=True, fmt="table")], x=x, w=w, h=h, unit=unit,
              desc=desc + " Agregado sobre o intervalo selecionado: escolha um intervalo que cubra os experimentos a comparar.",
              overrides=overrides, field=field,
              options={"orientation": "vertical", "xField": xname, "showValue": "always",
                       "groupWidth": group_width, "barWidth": 0.9, "barRadius": 0, "stacking": "none",
                       "xTickLabelRotation": 0, "xTickLabelSpacing": 0,
                       "legend": {"showLegend": True, "displayMode": "list", "placement": "bottom"},
                       "tooltip": {"mode": "multi", "sort": "none"}, "text": {"valueSize": 14}})
    p["transformations"] = transformations
    return p


HTTP_COUNT = 'http_server_requests_seconds_count{uri!~"/q.*"}'
row("Comparação executiva — pgrust × postgres × IRIS lado a lado (selecione um intervalo que cubra os experimentos)")
exec_bar("Latência HTTP por percentil",
         " or ".join(lr(f'histogram_quantile({q}, sum by (le, db_target) (increase({HTTP}[$__range])))', "quantil", n)
                     for q, n in [(0.5, "p50"), (0.95, "p95"), (0.99, "p99"), (0.999, "p99.9")]),
         "quantil", "s", x=0, w=12, h=10, desc="Tempo de resposta do backend. Menor é melhor.")
exec_bar("CPU do banco (cores)",
         " or ".join([lr(f'avg_over_time({DBCPU}[$__range:15s])', "estat", "Média"),
                      lr(f'quantile_over_time(0.95, {DBCPU}[$__range:15s])', "estat", "P95"),
                      lr(f'max_over_time({DBCPU}[$__range:15s])', "estat", "Pico")]),
         "estat", "short", x=12, w=6, h=10, decimals=2, desc="Limite do container: 2 cores. Menor é melhor.")
exec_bar("Memória do banco (working set)",
         " or ".join([lr(f'avg_over_time({DBMEM}[$__range:15s])', "estat", "Média"),
                      lr(f'max_over_time({DBMEM}[$__range:15s])', "estat", "Pico")]),
         "estat", "bytes", x=18, w=6, h=10, desc="Limite do container: 2 GB.")
advance(10)
exec_bar("% das requisições respondidas em até…",
         f'sum by (le, db_target) (increase(http_server_requests_seconds_bucket{{uri!~"/q.*",le=~"0.001|0.002|0.005|0.01|0.02|0.05|0.1|0.25|0.5|1.0|2.5"}}[$__range])) '
         f'/ ignoring(le) group_left sum by (db_target) (increase({HTTP_COUNT}[$__range]))',
         "le", "percentunit", x=0, w=12, h=10, numeric_x=True, x_unit="s", decimals=1, hard_max=1,
         desc="Distribuição acumulada da latência (histograma). Maior é melhor.")
exec_bar("Latência SQL p99 por operação",
         'histogram_quantile(0.99, sum by (le, db_target, operation) (increase(pgbench_db_operation_seconds_bucket[$__range])))',
         "operation", "s", x=12, w=12, h=10, desc="Tempo de cada operação no banco (inclui espera por conexão do pool). Menor é melhor.")
advance(10)
exec_bar("CPU total consumida (core·hora)",
         lr('sum by (db_target) (increase(container_cpu_usage_seconds_total{db_target!=""}[$__range])) / 3600', "estat", "Experimento"),
         "estat", "short", x=0, w=8, h=8, decimals=2, group_width=0.4,
         desc="Custo computacional total do banco no experimento. Menor é melhor.")
exec_bar("Vazão média atendida (req/s)",
         lr(f'avg_over_time(sum by (db_target) (rate({HTTP_COUNT}[1m]))[$__range:15s])', "estat", "Experimento"),
         "estat", "reqps", x=8, w=8, h=8, decimals=0, group_width=0.4,
         desc="A carga oferecida é idêntica; valores iguais indicam que os dois bancos receberam a mesma demanda.")
exec_bar("Taxa de erro HTTP (5xx)",
         lr(f'(sum by (db_target) (increase(http_server_requests_seconds_count{{uri!~"/q.*",status=~"5.."}}[$__range])) '
            f'or 0 * sum by (db_target) (increase({HTTP_COUNT}[$__range]))) '
            f'/ sum by (db_target) (increase({HTTP_COUNT}[$__range]))', "estat", "Experimento"),
         "estat", "percentunit", x=16, w=8, h=8, decimals=2, group_width=0.4, soft_max=0.01,
         desc="Menor é melhor.")
advance(8)

# ---------------------------------------------------------------- comparação
row("Detalhe por banco (agregado sobre TODO o intervalo selecionado)")
for i, db in enumerate(DBS):
    panel("bargauge", f"Histograma de latência HTTP — {db}",
          [tgt(f'sum by (le) (increase(http_server_requests_seconds_bucket{{uri!~"/q.*",db_target="{db}"}}[$__range]))',
               "{{le}}", instant=True, fmt="heatmap")],
          x=i * 8, w=8, h=10, unit="short",
          desc="Quantidade de requisições por faixa de latência (bucket 'le' em segundos), somada no intervalo.",
          options={"orientation": "vertical", "displayMode": "gradient", "showUnfilled": True,
                   "reduceOptions": {"calcs": ["lastNotNull"], "values": False}},
          field={"color": {"mode": "fixed", "fixedColor": DB_FIXED[db]}})
advance(10)
for i, db in enumerate(DBS):
    panel("bargauge", f"Histograma de latência SQL (operações do backend) — {db}",
          [tgt(f'sum by (le) (increase(pgbench_db_operation_seconds_bucket{{db_target="{db}"}}[$__range]))',
               "{{le}}", instant=True, fmt="heatmap")],
          x=i * 8, w=8, h=9, unit="short",
          options={"orientation": "vertical", "displayMode": "gradient", "showUnfilled": True,
                   "reduceOptions": {"calcs": ["lastNotNull"], "values": False}},
          field={"color": {"mode": "fixed", "fixedColor": DB_FIXED[db]}})
advance(9)

quant = [tgt(f'histogram_quantile({q}, sum by (le, db_target) (increase({HTTP}[$__range])))',
             f"{{{{db_target}}}} p{int(q * 100) if q < 0.999 else 99.9}", instant=True)
         for q in (0.5, 0.9, 0.95, 0.99, 0.999)]
panel("bargauge", "Quantis de latência HTTP por banco", quant, x=0, w=8, h=10, unit="s",
      options={"orientation": "horizontal", "displayMode": "basic",
               "reduceOptions": {"calcs": ["lastNotNull"], "values": False}},
      overrides=DB_COLORS)
panel("bargauge", "Recursos do banco no intervalo",
      [tgt(f'avg_over_time({DBCPU}[$__range:15s])', "{{db_target}} CPU média (cores)", instant=True),
       tgt(f'max_over_time({DBCPU}[$__range:15s])', "{{db_target}} CPU máx (cores)", instant=True)],
      x=8, w=8, h=10, unit="short", overrides=DB_COLORS,
      options={"orientation": "horizontal", "displayMode": "basic",
               "reduceOptions": {"calcs": ["lastNotNull"], "values": False}})
panel("bargauge", "Memória do banco no intervalo",
      [tgt(f'avg_over_time({DBMEM}[$__range:15s])', "{{db_target}} média", instant=True),
       tgt(f'max_over_time({DBMEM}[$__range:15s])', "{{db_target}} máx", instant=True)],
      x=16, w=8, h=10, unit="bytes", overrides=DB_COLORS,
      options={"orientation": "horizontal", "displayMode": "basic",
               "reduceOptions": {"calcs": ["lastNotNull"], "values": False}})
advance(10)
panel("histogram", "Histograma do uso de CPU do banco (amostras de 15s)",
      [tgt(DBCPU, "{{db_target}}")], x=0, w=12, h=9, unit="short", overrides=DB_COLORS,
      desc="Distribuição das amostras de uso de CPU (cores) ao longo do intervalo.",
      options={"bucketCount": 40, "combine": False, "legend": {"showLegend": True, "displayMode": "list", "placement": "bottom"}},
      field={"custom": {"fillOpacity": 50}})
panel("histogram", "Histograma da memória (working set) do banco",
      [tgt(DBMEM, "{{db_target}}")], x=12, w=12, h=9, unit="bytes", overrides=DB_COLORS,
      options={"bucketCount": 40, "combine": False, "legend": {"showLegend": True, "displayMode": "list", "placement": "bottom"}},
      field={"custom": {"fillOpacity": 50}})
advance(9)
panel("table", "Latência SQL por operação (p50 / p99) no intervalo",
      [tgt('histogram_quantile(0.5, sum by (le, db_target, operation) (increase(pgbench_db_operation_seconds_bucket[$__range])))', "", instant=True, fmt="table"),
       tgt('histogram_quantile(0.99, sum by (le, db_target, operation) (increase(pgbench_db_operation_seconds_bucket[$__range])))', "", instant=True, fmt="table"),
       tgt('sum by (db_target, operation) (increase(pgbench_db_operation_seconds_count[$__range]))', "", instant=True, fmt="table")],
      x=0, w=24, h=9, unit="s",
      options={"showHeader": True, "sortBy": [{"displayName": "operation"}]},
      overrides=[{"matcher": {"id": "byName", "options": "execuções"}, "properties": [{"id": "unit", "value": "short"}]}])
panels[-1]["transformations"] = [
    {"id": "merge", "options": {}},
    {"id": "organize", "options": {"excludeByName": {"Time": True},
                                   "renameByName": {"Value #A": "p50", "Value #B": "p99", "Value #C": "execuções"}}},
]
advance(9)

# ---------------------------------------------------------------- tempo
row("Ao longo do tempo — latência e throughput")
panel("timeseries", "Throughput (req/s) por banco",
      [tgt(f'sum by (db_target) (rate(http_server_requests_seconds_count{{uri!~"/q.*"}}[30s]))', "{{db_target}}"),
       tgt(f'sum by (db_target) (rate(http_server_requests_seconds_count{{uri!~"/q.*",status=~"5.."}}[30s]))', "{{db_target}} erros 5xx")],
      x=0, w=12, h=8, unit="reqps", options=TS, overrides=DB_COLORS)
panel("timeseries", "Latência HTTP p50 / p95 / p99",
      [tgt(f'histogram_quantile({q}, sum by (le, db_target) (rate({HTTP}[1m])))', f"{{{{db_target}}}} p{int(q * 100)}")
       for q in (0.5, 0.95, 0.99)],
      x=12, w=12, h=8, unit="s", options=TS, overrides=DB_COLORS)
advance(8)
panel("heatmap", "Heatmap de latência HTTP (todos os endpoints)",
      [tgt(f'sum by (le) (increase({HTTP}[$__rate_interval]))', "{{le}}", fmt="heatmap")],
      x=0, w=12, h=9,
      options={"calculate": False, "yAxis": {"unit": "s"}, "cellGap": 1,
               "color": {"mode": "scheme", "scheme": "Oranges", "scale": "exponential", "exponent": 0.5},
               "tooltip": {"mode": "single", "yHistogram": True}})
panel("timeseries", "Latência p99 por endpoint",
      [tgt(f'histogram_quantile(0.99, sum by (le, db_target, method, uri) (rate({HTTP}[1m])))', "{{db_target}} {{method}} {{uri}}")],
      x=12, w=12, h=9, unit="s", options=TS)
advance(9)
panel("timeseries", "Latência SQL p99 por operação",
      [tgt('histogram_quantile(0.99, sum by (le, db_target, operation) (rate(pgbench_db_operation_seconds_bucket[1m])))', "{{db_target}} {{operation}}")],
      x=0, w=12, h=8, unit="s", options=TS)
panel("timeseries", "Latência vista pelo cliente k6 (p95 / p99)",
      [tgt('max by (db_target) (k6_http_req_duration_p95)', "{{db_target}} p95"),
       tgt('max by (db_target) (k6_http_req_duration_p99)', "{{db_target}} p99")],
      x=12, w=12, h=8, unit="s", options=TS, overrides=DB_COLORS)
advance(8)

# ---------------------------------------------------------------- recursos
row("Ao longo do tempo — recursos computacionais do banco (cAdvisor)")
panel("timeseries", "CPU do banco (cores)", [tgt(DBCPU, "{{db_target}}")],
      x=0, w=12, h=8, unit="short", options=TS, overrides=DB_COLORS)
panel("timeseries", "Memória do banco",
      [tgt(DBMEM, "{{db_target}} working set"),
       tgt('sum by (db_target) (container_memory_rss{db_target!=""})', "{{db_target}} RSS"),
       tgt('sum by (db_target) (container_memory_cache{db_target!=""})', "{{db_target}} page cache")],
      x=12, w=12, h=8, unit="bytes", options=TS)
advance(8)
panel("timeseries", "IO de disco do banco",
      [tgt('sum by (db_target) (rate(container_fs_reads_bytes_total{db_target!=""}[1m]))', "{{db_target}} leitura"),
       tgt('sum by (db_target) (rate(container_fs_writes_bytes_total{db_target!=""}[1m]))', "{{db_target}} escrita")],
      x=0, w=8, h=8, unit="Bps", options=TS)
panel("timeseries", "Rede do banco",
      [tgt('sum by (db_target) (rate(container_network_receive_bytes_total{db_target!=""}[1m]))', "{{db_target}} rx"),
       tgt('sum by (db_target) (rate(container_network_transmit_bytes_total{db_target!=""}[1m]))', "{{db_target}} tx")],
      x=8, w=8, h=8, unit="Bps", options=TS)
panel("timeseries", "Threads / processos do banco",
      [tgt('sum by (db_target) (container_threads{db_target!=""})', "{{db_target}} threads"),
       tgt('sum by (db_target) (container_processes{db_target!=""})', "{{db_target}} processos")],
      x=16, w=8, h=8, unit="short", options=TS)
advance(8)
panel("timeseries", "CPU throttling do banco (limite de cpus)",
      [tgt('sum by (db_target) (rate(container_cpu_cfs_throttled_seconds_total{db_target!=""}[1m]))', "{{db_target}}")],
      x=0, w=12, h=7, unit="s", options=TS, overrides=DB_COLORS,
      desc="Segundos por segundo em que o banco ficou estrangulado pelo limite de CPU do container.")
panel("timeseries", "CPU dos demais containers (backend, k6...)",
      [tgt('sum by (name) (rate(container_cpu_usage_seconds_total{name=~"pgbench-.*",db_target=""}[1m]))', "{{name}}")],
      x=12, w=12, h=7, unit="short", options=TS)
advance(7)

# ---------------------------------------------------------------- interno
row("Banco por dentro — pgrust / postgres (postgres-exporter) e pool do backend")
panel("timeseries", "Commits / rollbacks por segundo",
      [tgt('sum by (db_target) (rate(pg_stat_database_xact_commit{datname="pgbench"}[1m]))', "{{db_target}} commit"),
       tgt('sum by (db_target) (rate(pg_stat_database_xact_rollback{datname="pgbench"}[1m]))', "{{db_target}} rollback")],
      x=0, w=8, h=8, unit="ops", options=TS)
panel("timeseries", "Cache hit ratio",
      [tgt('sum by (db_target) (rate(pg_stat_database_blks_hit{datname="pgbench"}[1m])) / (sum by (db_target) (rate(pg_stat_database_blks_hit{datname="pgbench"}[1m])) + sum by (db_target) (rate(pg_stat_database_blks_read{datname="pgbench"}[1m])))', "{{db_target}}")],
      x=8, w=8, h=8, unit="percentunit", options=TS, overrides=DB_COLORS)
panel("timeseries", "Pool JDBC (Agroal)",
      [tgt('sum by (db_target) (agroal_active_count)', "{{db_target}} ativas"),
       tgt('sum by (db_target) (agroal_awaiting_count)', "{{db_target}} aguardando conexão")],
      x=16, w=8, h=8, unit="short", options=TS)
advance(8)
panel("timeseries", "Tamanho do banco",
      [tgt('sum by (db_target) (pg_database_size_bytes{datname="pgbench"})', "{{db_target}}")],
      x=0, w=8, h=7, unit="bytes", options=TS, overrides=DB_COLORS)
panel("timeseries", "Deadlocks / conflitos",
      [tgt('sum by (db_target) (increase(pg_stat_database_deadlocks{datname="pgbench"}[5m]))', "{{db_target}} deadlocks")],
      x=8, w=8, h=7, unit="short", options=TS)
panel("timeseries", "k6: VUs ativos e requisições",
      [tgt('max by (db_target) (k6_vus)', "{{db_target}} VUs"),
       tgt('sum by (db_target) (rate(k6_http_reqs_total[1m]))', "{{db_target}} req/s")],
      x=16, w=8, h=7, unit="short", options=TS)
advance(7)

# ---------------------------------------------------------------- IRIS
row("Banco por dentro — InterSystems IRIS (/api/monitor/metrics)")
panel("timeseries", "Global references / updates por segundo",
      [tgt('iris_glo_ref_per_sec', "referências"), tgt('iris_glo_update_per_sec', "updates")],
      x=0, w=8, h=8, unit="ops", options=TS)
panel("timeseries", "IO físico e journal",
      [tgt('iris_phys_reads_per_sec', "leituras físicas/s"), tgt('iris_phys_writes_per_sec', "escritas físicas/s"),
       tgt('iris_jrn_block_per_sec', "blocos de journal/s")],
      x=8, w=8, h=8, unit="ops", options=TS)
panel("timeseries", "Eficiência do cache e transações abertas",
      [tgt('iris_cache_efficiency', "cache efficiency"), tgt('iris_trans_open_count', "transações abertas")],
      x=16, w=8, h=8, unit="short", options=TS)
advance(8)
panel("timeseries", "Licença (unidades em uso / disponíveis)",
      [tgt('iris_license_consumed', "consumidas"), tgt('iris_license_available', "disponíveis")],
      x=0, w=8, h=7, unit="short", options=TS)
panel("timeseries", "Processos IRIS",
      [tgt('iris_process_count', "processos")], x=8, w=8, h=7, unit="short", options=TS)
panel("timeseries", "Write daemon: tempo de ciclo",
      [tgt('iris_wd_cycle_time', "ciclo (ms)")], x=16, w=8, h=7, unit="ms", options=TS)
advance(7)

dash = {
    "uid": "pgbench-lab", "title": "pgbench lab — pgrust × postgres × IRIS",
    "tags": ["pgbench", "pgrust", "iris"], "timezone": "browser", "schemaVersion": 39,
    "refresh": "10s", "time": {"from": "now-3h", "to": "now"},
    "editable": True, "graphTooltip": 1, "panels": panels, "templating": {"list": []},
    "annotations": {"list": [
        {"builtIn": 1, "datasource": {"type": "grafana", "uid": "-- Grafana --"}, "enable": True, "hide": True,
         "iconColor": "rgba(0, 211, 255, 1)", "name": "Annotations & Alerts", "type": "dashboard"},
        {"datasource": {"type": "grafana", "uid": "-- Grafana --"}, "enable": True, "iconColor": "purple",
         "name": "Experimentos", "target": {"type": "tags", "tags": ["experimento"], "matchAny": True, "limit": 100}},
    ]},
}
json.dump(dash, open(sys.argv[1], "w"), indent=2, ensure_ascii=False)
print(f"{len(panels)} painéis")
