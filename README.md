# pgbench lab: pgrust × PostgreSQL × InterSystems IRIS

Este projeto compara o consumo de recursos e a latência de três bancos rodando a mesma carga, gerada a partir do
dataset do `pgbench`:

* **pgrust** (`malisper/pgrust:v0.4-beta`)
* **PostgreSQL oficial** (`postgres:18.7`)
* **InterSystems IRIS 2026.1 Community** (`intersystems/iris-community:2026.1`)

```mermaid
flowchart LR
    k6["k6 - simulador, 2h por banco"]
    backend["backend Quarkus - Java 25"]
    db[("db - pgrust, postgres ou iris")]
    exp["postgres-exporter e IRIS /api/monitor"]
    cad["cAdvisor - CPU, memória, IO, rede"]
    prom["Prometheus"]
    graf["Grafana - dashboard pgbench lab"]

    k6 -->|"HTTP"| backend
    backend -->|"JDBC"| db
    k6 -->|"remote-write"| prom
    backend -->|"métricas /q/metrics"| prom
    exp -.->|"consulta"| db
    exp -->|"métricas"| prom
    cad -.->|"monitora"| db
    cad -->|"métricas"| prom
    prom --> graf
```

## Como rodar

Pré-requisitos: Linux com Docker e `docker compose` v2, `curl` e `python3`, idealmente com 8 CPUs ou mais.

```bash
./run-benchmark.sh --smoke   # ~30 min: valida o pipeline inteiro com 6 min por banco
./run-benchmark.sh           # rodada oficial: pgrust → postgres → IRIS, 120 min cada (~7h)
```

O `run-benchmark.sh` faz tudo, do zero:

1. Verifica os pré-requisitos, baixa as imagens (todas com versão fixa) e compila o backend.
2. **Clean slate:** remove containers e volumes do laboratório, incluindo Prometheus e Grafana. Use `--keep-data` para
   preservar os dados.
3. Sobe o monitoramento e roda **um banco por vez**, com 5 min de pausa entre eles (`COOLDOWN`). Nada mais concorre pela
   CPU durante uma rodada.
4. Grava em `results/<run-id>/`:
   * `environment.txt`: host, versões e digests das imagens, `.env`;
   * `runs.tsv`: janela de cada rodada;
   * logs do k6;
   * `summary.csv` e `summary.md`: estatísticas por banco tiradas do Prometheus;
   * `png/`: gráficos executivos.

Ele se destaca do terminal (acompanhe com `tail -f results/<run-id>/benchmark.log`). Outras opções:
`--targets "pgrust postgres"`, `--minutes 60` e `--foreground`.

Também dá para rodar um banco isolado com `./experiment.sh pgrust|postgres|iris`.

### Por que 120 minutos

Numa rodada anterior do pgrust, CPU e latência ficaram estáveis em ~10 min, mas a memória do banco subiu de 500 para
~650 MB e só estabilizou por volta dos 60 min. O disco cresce linearmente, ~30 MB/h, por causa da `pgbench_history`.
Com 2h há ~60 min de platô, o que mostra que o crescimento não é vazamento. Rodadas de 30 min mediriam bem a latência,
mas não a evolução do uso de recursos.

Os resultados ficam nestes endereços:

* Grafana: http://localhost:3000 (acesso anônimo; admin/admin). O dashboard padrão é o *pgbench lab*.
* Prometheus: http://localhost:9090
* Backend: http://localhost:8080/api/info, com métricas em http://localhost:8080/q/metrics
* Banco em execução: `psql -h localhost -p 55432 -U postgres pgbench` (senha `secret`)
* IRIS Management Portal, durante a rodada do IRIS: http://localhost:52773/csp/sys/UtilHome.csp (`_SYSTEM` / `secret`)

Os parâmetros ficam no `.env`: escala, duração, req/s, limites de CPU e memória do banco e tamanho do pool.

## Por que a comparação é justa

* Os três bancos rodam com **os mesmos limites de container** (`DB_CPUS=2`, `DB_MEMORY=2g`) e a configuração padrão.
* **O dataset é recriado do zero** (`pgbench -i -s 10` mais um índice em `pgbench_history(aid)`) antes de cada
  experimento. A carga usa sempre o mesmo cliente `pgbench`, o da imagem postgres 18.7.
* **A carga é aberta**: o k6 usa `ramping-arrival-rate`, então os dois bancos recebem exatamente as mesmas
  req/s, por mais lentos que sejam. Um banco lento aparece como latência maior, não como menos carga.
* **Os buckets dos histogramas são fixos e idênticos** (0,5 ms a 10 s). Todas as séries levam o rótulo
  `db_target=pgrust|postgres|iris`, detectado automaticamente via `SELECT version()`.

### Perfil da simulação (120 min)

| Fase | Duração | Carga |
|---|---|---|
| Aquecimento | 6 min | 0 → 300 req/s |
| Base | 24 min | 300 req/s |
| Pico 1 | 3 + 6 + 3 min | 500 req/s |
| Base | 30 min | 300 req/s |
| Pico 2 | 3 + 6 + 3 min | 500 req/s |
| Base | 30 min | 300 req/s |
| Desaceleração | 6 min | → 0 |

Mix de operações:

| Operação | Peso |
|---|---|
| `GET /api/accounts/{aid}` | 45% |
| `POST /api/transactions` (TPC-B, igual ao pgbench) | 30% |
| `POST /api/transfers` | 8% |
| `GET /api/branches/{bid}` | 8% |
| `GET /api/accounts/{aid}/history` | 5% |
| `GET /api/branches/{bid}/top-accounts` (range scan de 100 mil linhas mais sort) | 2% |
| `GET /api/branches/{bid}/stats` (agregação de 100 mil linhas) | 2% |

### Por que 300 req/s de base e 500 req/s de pico

Antes de escolher a carga, rodei um teste em degraus de cerca de 90 s por nível, com os mesmos limites (2 CPUs, 2 GB):

| req/s | postgres: CPU média / máx (cores) | postgres p99 | pgrust: CPU média / máx | pgrust p99 |
|---|---|---|---|---|
| 100 | 0,28 / 0,31 | 59 ms | 0,35 / 0,40 | 34 ms |
| 200 | 0,42 / 0,44 | 46 ms | 0,53 / 0,57 | 44 ms |
| 300 | 0,54 / 0,58 | 41 ms | 0,61 / 0,68 | 26 ms |
| 500 | 1,36 / **2,00 (saturado)** | **2,39 s** | 0,56 / 0,64 | 12 ms |
| 650 | 1,97 / 2,00 | 4,78 s | 0,73 / 0,95 | 165 ms |

Com 300 req/s de base, os dois bancos operam saudáveis e comparáveis. Os picos de 500 req/s ficam no "joelho" do
postgres e mostram como cada banco usa recursos sob estresse e se recupera depois.

Para referência, `pgbench` puro com 20 clientes por 30 s rendeu:

| Modo | postgres | pgrust |
|---|---|---|
| TPC-B | 2.224 TPS | 2.520 TPS |
| select-only | 4.950 TPS | 9.315 TPS |

As configurações de durabilidade são idênticas nos dois:

* `fsync=on`
* `synchronous_commit=on`
* `wal_sync_method=fdatasync`
* `full_page_writes=on`
* `shared_buffers=128MB`

A única diferença de padrão é `max_parallel_workers_per_gather`: 4 no pgrust e 2 no postgres. Os dois rodam com a
configuração de fábrica.

## InterSystems IRIS: o que muda e por quê

O backend é o mesmo e usa o driver JDBC oficial (`com.intersystems:intersystems-jdbc:3.11.1`). O SQL também é o mesmo,
exceto onde o dialeto exige:

* **`UPDATE ... RETURNING`:** o IRIS não tem `RETURNING`, então faz `UPDATE` seguido de `SELECT` na mesma transação.
  É exatamente o que o script tpcb-like do pgbench faz.
* **Conversão de tipo:** `::text` vira `CAST`.

**Dataset:** o `pgbench -i` não fala com o IRIS. Por isso o backend recria as mesmas quatro tabelas (mesmas colunas e
PKs), carrega o mesmo dataset (10 agências, 100 caixas e 1.000.000 de contas com saldo 0), cria o índice
`pgbench_history(aid)` e roda `TUNE TABLE`, o equivalente ao `ANALYZE`. Enquanto carrega, o readiness fica DOWN e o
simulador espera.

Configurações de paridade:

| Item | PostgreSQL / pgrust | IRIS | Por quê |
|---|---|---|---|
| Durabilidade do commit | `synchronous_commit=on` | `SynchCommit=1` (padrão do IRIS: 0) | O commit só retorna depois do log ir para o disco nos três |
| Isolamento | READ COMMITTED (padrão) | READ COMMITTED (padrão do IRIS: READ UNCOMMITTED) | Mesma semântica de leitura |
| Chave primária | heap + índice B-tree da PK | PK como IDKEY (`SET OPTION PKEY_IS_IDKEY = TRUE`) | Modelagem idiomática no IRIS. Com a PK como índice secundário, cada linha de um range scan é buscada à parte, o que custa ~4× mais nas consultas por agência e satura o banco a ~150 req/s |
| Cache | `shared_buffers=128MB` + page cache do SO | global buffers 512 MB, routines 64 MB | Sem fixar, o IRIS dimensiona pela RAM do host e estoura os 2 GB |
| Limites do container | 2 CPUs, 2 GB | 2 CPUs, 2 GB | Mesmo hardware |
| Pool de conexões | **8** | **8** | A licença Community limita a 8 conexões (a 9ª recebe `License Violation`). Por isso os três usam 8 |

A configuração do IRIS fica em `db-iris/merge.cpf`. O `%SYS` é durável em volume (`ISC_DATA_DIRECTORY`), assim como os
dados do PG.

## Exportar gráficos para apresentação

```bash
./export-panels.sh "2026-11-29 13:05" "2026-11-29 19:45"    # intervalo que cobre as rodadas a comparar
THEME=dark WIDTH=1920 HEIGHT=1080 ./export-panels.sh "<de>" "<até>"
```

O `run-benchmark.sh` já faz isso no fim. O script gera um PNG por gráfico da "Comparação executiva" em `results/png/`, por padrão em tema claro e 1600×800.
Também dá para exportar qualquer painel pela interface: menu do painel → *Share* → *Link* → *Render image*.

## Como comparar no Grafana

1. **Selecione um intervalo que cubra os três experimentos** (o `run-benchmark.sh` imprime o link no fim). A linha "Comparação" agrega sobre `$__range`.
   As anotações roxas marcam o início e o fim de cada execução.
2. A linha **"Comparação executiva"** tem gráficos de barras com uma barra por banco (pgrust laranja, postgres azul,
   IRIS verde): percentis de latência, CPU, memória, distribuição da latência, p99 por operação SQL, CPU total
   consumida, vazão e taxa de erro. É a linha feita para levar a um deck.
3. A linha "Detalhe por banco" mostra:
   * os histogramas de latência HTTP e SQL lado a lado;
   * os quantis p50 a p99,9;
   * a CPU média e máxima e a memória;
   * os histogramas de distribuição das amostras de CPU e memória;
   * uma tabela por operação SQL.
4. As demais linhas mostram tudo ao longo do tempo:
   * latência e heatmap;
   * CPU, memória (working set, RSS e page cache), IO de disco, rede, threads e throttling do banco;
   * commits/s, cache hit, tamanho do banco e pool JDBC (postgres-exporter);
   * global references, IO físico, journal, licença e processos do IRIS (`/api/monitor/metrics`).

## Estrutura

```
backend/      Quarkus 3.40 + Java 25 (REST, JDBC/Agroal, Micrometer/Prometheus, virtual threads; PG e IRIS)
simulator/    script k6 (simulation.js)
db-init/      init.sh: pgbench -i + índice + ANALYZE (pgrust e postgres)
db-iris/      merge.cpf: configuração de paridade do IRIS
monitoring/   prometheus.yml, provisionamento e dashboard do Grafana
results/      uma pasta por execução do run-benchmark.sh
monitoring/tools/gen_dashboard.py  gera o dashboard do Grafana
monitoring/tools/summary.py        resumo numérico por banco (summary.csv/.md)
run-benchmark.sh              setup completo + os três bancos em sequência
experiment.sh                 um experimento completo (pgrust | postgres | iris)
export-panels.sh              exporta os gráficos executivos em PNG
```
