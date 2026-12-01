## 1. Valores absolutos

Pool 8 · pgrust: 120.0 min (k6 exit 0) · postgres: 120.0 min (k6 exit 0) · iris: 120.0 min (k6 exit 0)

| métrica | pgrust | postgres | iris |
|---|---:|---:|---:|
| Latência p50 (ms) | 0,862 | 0,941 | 303,7 |
| Latência p95 (ms) | 7,29 | 58,6 | 4.041 |
| Latência p99 (ms) | 23,9 | 481,9 | 4.844 |
| Latência p99,9 (ms) | 95,4 | 933,3 | 7.776 |
| Requisições atendidas | 2.268.424 | 2.268.455 | 2.117.916 |
| Vazão média (req/s) | 315,0 | 315,0 | 294,0 |
| Taxa de erro (%) | 0 | 0 | 0 |
| CPU média (cores) | 0,562 | 0,674 | 1,5 |
| CPU p95 (cores) | 0,685 | 1,29 | 1,97 |
| CPU pico (cores) | 0,746 | 1,42 | 1,98 |
| CPU total (core·h) | 1,13 | 1,36 | 3,02 |
| CPU por requisição (ms de core) | 1,8 | 2,16 | 5,14 |
| Memória média (MB) | 486,7 | 204,1 | 512,0 |
| Memória pico (MB) | 560,3 | 217,4 | 530,9 |
| Memória 10 min iniciais (MB) | 418,9 | 193,1 | 514,2 |
| Memória 10 min finais (MB) | 503,1 | 214,7 | 529,9 |
| Crescimento de memória (MB) | 84,1 | 21,6 | 15,7 |

## 2. Relativo ao postgres (postgres = 1,00×)

Abaixo de 1,00× é menor que o postgres; para latência, erro, CPU e memória, menor é melhor.

| métrica | pgrust | iris |
|---|---:|---:|
| Latência p50 (ms) | 0,92× | 322,72× |
| Latência p95 (ms) | 0,12× | 68,92× |
| Latência p99 (ms) | 0,05× | 10,05× |
| Latência p99,9 (ms) | 0,10× | 8,33× |
| Requisições atendidas | 1,00× | 0,93× |
| Vazão média (req/s) | 1,00× | 0,93× |
| Taxa de erro (%) | = | = |
| CPU média (cores) | 0,83× | 2,23× |
| CPU p95 (cores) | 0,53× | 1,53× |
| CPU pico (cores) | 0,53× | 1,40× |
| CPU total (core·h) | 0,83× | 2,22× |
| CPU por requisição (ms de core) | 0,83× | 2,38× |
| Memória média (MB) | 2,38× | 2,51× |
| Memória pico (MB) | 2,58× | 2,44× |
| Memória 10 min finais (MB) | 2,34× | 2,47× |

## 3. Melhor por métrica

| métrica | melhor | vantagem sobre o seguinte | ordem |
|---|---|---|---|
| Latência p50 (ms) | **pgrust** | 1,1× menor | pgrust > postgres > iris |
| Latência p95 (ms) | **pgrust** | 8,0× menor | pgrust > postgres > iris |
| Latência p99 (ms) | **pgrust** | 20,2× menor | pgrust > postgres > iris |
| Latência p99,9 (ms) | **pgrust** | 9,8× menor | pgrust > postgres > iris |
| Requisições atendidas | **postgres** ≈ **pgrust** (empate < 2%) | 1,07× maior | postgres ≈ pgrust > iris |
| Vazão média (req/s) | **postgres** ≈ **pgrust** (empate < 2%) | 1,07× maior | postgres ≈ pgrust > iris |
| Taxa de erro (%) | empate (< 2%) | — | pgrust ≈ postgres ≈ iris |
| CPU média (cores) | **pgrust** | 1,2× menor | pgrust > postgres > iris |
| CPU p95 (cores) | **pgrust** | 1,9× menor | pgrust > postgres > iris |
| CPU pico (cores) | **pgrust** | 1,9× menor | pgrust > postgres > iris |
| CPU total (core·h) | **pgrust** | 1,2× menor | pgrust > postgres > iris |
| CPU por requisição (ms de core) | **pgrust** | 1,2× menor | pgrust > postgres > iris |
| Memória média (MB) | **postgres** | 2,4× menor | postgres > pgrust > iris |
| Memória pico (MB) | **postgres** | 2,4× menor | postgres > iris > pgrust |
| Memória 10 min finais (MB) | **postgres** | 2,3× menor | postgres > pgrust > iris |
| Crescimento de memória (MB) | **iris** | 1,4× menor | iris > postgres > pgrust |

*Números brutos; a interpretação (contexto, ressalvas e conclusão) fica fora deste arquivo.*
