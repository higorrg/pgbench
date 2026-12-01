## 1. Valores absolutos

Pool 8 · pgrust: 120.0 min (k6 exit 0) · postgres: 120.0 min (k6 exit 0) · iris: 120.0 min (k6 exit 0)

| métrica | pgrust | postgres | iris |
|---|---:|---:|---:|
| Latência p50 (ms) | 0,936 | 1,36 | 348,8 |
| Latência p95 (ms) | 9,1 | 239,9 | 4.022 |
| Latência p99 (ms) | 43,2 | 1.377 | 4.815 |
| Latência p99,9 (ms) | 573,5 | 4.061 | 4.993 |
| Requisições atendidas | 2.268.871 | 2.263.119 | 2.120.471 |
| Vazão média (req/s) | 315,0 | 314,2 | 294,4 |
| Taxa de erro (%) | 0 | 0 | 0 |
| CPU média (cores) | 0,615 | 0,723 | 1,52 |
| CPU p95 (cores) | 0,725 | 1,32 | 1,97 |
| CPU pico (cores) | 0,872 | 1,54 | 1,99 |
| CPU total (core·h) | 1,24 | 1,46 | 3,06 |
| CPU por requisição (ms de core) | 1,97 | 2,32 | 5,2 |
| Memória média (MB) | 502,1 | 203,7 | 515,4 |
| Memória pico (MB) | 569,1 | 210,4 | 534,2 |
| Memória 10 min iniciais (MB) | 424,0 | 193,0 | 508,7 |
| Memória 10 min finais (MB) | 513,9 | 206,4 | 531,9 |
| Crescimento de memória (MB) | 89,9 | 13,4 | 23,3 |

## 2. Relativo ao postgres (postgres = 1,00×)

Abaixo de 1,00× é menor que o postgres; para latência, erro, CPU e memória, menor é melhor.

| métrica | pgrust | iris |
|---|---:|---:|
| Latência p50 (ms) | 0,69× | 256,29× |
| Latência p95 (ms) | 0,04× | 16,77× |
| Latência p99 (ms) | 0,03× | 3,50× |
| Latência p99,9 (ms) | 0,14× | 1,23× |
| Requisições atendidas | 1,00× | 0,94× |
| Vazão média (req/s) | 1,00× | 0,94× |
| Taxa de erro (%) | = | = |
| CPU média (cores) | 0,85× | 2,10× |
| CPU p95 (cores) | 0,55× | 1,49× |
| CPU pico (cores) | 0,57× | 1,29× |
| CPU total (core·h) | 0,85× | 2,10× |
| CPU por requisição (ms de core) | 0,85× | 2,24× |
| Memória média (MB) | 2,47× | 2,53× |
| Memória pico (MB) | 2,70× | 2,54× |
| Memória 10 min finais (MB) | 2,49× | 2,58× |

## 3. Melhor por métrica

| métrica | melhor | vantagem sobre o seguinte | ordem |
|---|---|---|---|
| Latência p50 (ms) | **pgrust** | 1,5× menor | pgrust > postgres > iris |
| Latência p95 (ms) | **pgrust** | 26,4× menor | pgrust > postgres > iris |
| Latência p99 (ms) | **pgrust** | 31,8× menor | pgrust > postgres > iris |
| Latência p99,9 (ms) | **pgrust** | 7,1× menor | pgrust > postgres > iris |
| Requisições atendidas | **pgrust** ≈ **postgres** (empate < 2%) | 1,07× maior | pgrust ≈ postgres > iris |
| Vazão média (req/s) | **pgrust** ≈ **postgres** (empate < 2%) | 1,07× maior | pgrust ≈ postgres > iris |
| Taxa de erro (%) | empate (< 2%) | — | pgrust ≈ postgres ≈ iris |
| CPU média (cores) | **pgrust** | 1,2× menor | pgrust > postgres > iris |
| CPU p95 (cores) | **pgrust** | 1,8× menor | pgrust > postgres > iris |
| CPU pico (cores) | **pgrust** | 1,8× menor | pgrust > postgres > iris |
| CPU total (core·h) | **pgrust** | 1,2× menor | pgrust > postgres > iris |
| CPU por requisição (ms de core) | **pgrust** | 1,2× menor | pgrust > postgres > iris |
| Memória média (MB) | **postgres** | 2,5× menor | postgres > pgrust > iris |
| Memória pico (MB) | **postgres** | 2,5× menor | postgres > iris > pgrust |
| Memória 10 min finais (MB) | **postgres** | 2,5× menor | postgres > pgrust > iris |
| Crescimento de memória (MB) | **postgres** | 1,7× menor | postgres > iris > pgrust |

*Números brutos; a interpretação (contexto, ressalvas e conclusão) fica fora deste arquivo.*
