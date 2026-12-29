# Instrumentos nuevos con la estrategia swing actual

```
¿Qué instrumentos nuevos de FxPro sirven con la estrategia swing actual? (reglas fijadas antes de ver resultados)

Estrategia: la del bot, SIN reoptimizar (ruptura 55 velas a favor de EMA50/200, stop 1.5 ATR, máx. 30 velas).
Salidas: "2R" (objetivo 2R, la de las señales) y "trail" (sin objetivo; desde +1R el stop sigue a 1.5R del máximo).
Marcos: 4h (el actual) y 1d.
Costos: spread visto en FxPro el 29-dic-2026 x 1.5 (deslizamiento) + swap anual supuesto. Si el precio abre más allá del
stop, se sale a esa apertura (los huecos de acciones e índices cuestan más de 1R).
Control: entradas al azar en el mismo instrumento y dirección, en todo el periodo. Quita el mérito de "la acción ya subió".
Pasa si: >= 40 ops, R > 0 en todo el periodo y en los últimos 4 años, factor >= 1.15 en los últimos 4 años,
gana en >= 60% de los años, supera al azar y q < 0.10 (Benjamini-Hochberg sobre TODAS las pruebas).
```

272 pruebas (68 instrumentos). 4a = últimos 4 años (2023–2026). Azar = R promedio de entradas al azar en la misma dirección.

## Pasan (0)

Ninguno pasa todos los filtros.

## Los 25 más cercanos

| inst | clase | tf | salida | Desde | Ops | Ops/mes | Acierto | R prom | Azar | Factor | Ops 4a | Acierto 4a | R 4a | Factor 4a | Años + | q |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Tesla | Acciones | 1d | trail | 2012 | 67 | 0.4 | 42% | +0.489 | +0.180 | 1.94 | 15 | 20% | -0.205 | 0.74 | 9/13 | 1.000 |
| Bitcoin | Cripto | 1d | 2R | 2018 | 61 | 0.6 | 48% | +0.357 | -0.046 | 1.70 | 25 | 48% | +0.351 | 1.72 | 6/9 | 1.000 |
| Bitcoin | Cripto | 1d | trail | 2018 | 51 | 0.5 | 53% | +0.442 | +0.137 | 2.04 | 21 | 57% | +0.433 | 2.12 | 8/9 | 1.000 |
| Bitcoin | Cripto | 4h | trail | 2017 | 335 | 3.1 | 36% | +0.166 | +0.020 | 1.30 | 143 | 36% | +0.106 | 1.19 | 6/10 | 1.000 |
| Bitcoin | Cripto | 4h | 2R | 2017 | 365 | 3.3 | 40% | +0.124 | -0.048 | 1.20 | 153 | 40% | +0.096 | 1.15 | 8/10 | 1.000 |
| Plata | Materias primas | 4h | trail | 2009 | 428 | 2.1 | 37% | +0.136 | -0.036 | 1.24 | 109 | 33% | +0.053 | 1.09 | 10/17 | 1.000 |
| Netflix | Acciones | 1d | trail | 2012 | 69 | 0.4 | 42% | +0.392 | +0.180 | 1.74 | 21 | 38% | +0.311 | 1.65 | 8/13 | 1.000 |
| Apple | Acciones | 1d | 2R | 2013 | 91 | 0.5 | 47% | +0.208 | +0.064 | 1.34 | 24 | 38% | -0.113 | 0.86 | 8/12 | 1.000 |
| Eli Lilly | Acciones | 1d | 2R | 2013 | 72 | 0.4 | 46% | +0.226 | +0.132 | 1.38 | 21 | 43% | +0.171 | 1.26 | 10/14 | 1.000 |
| MicroStrategy | Acciones | 1d | trail | 2012 | 61 | 0.4 | 46% | +0.262 | -0.134 | 1.51 | 21 | 57% | +0.641 | 2.76 | 7/13 | 1.000 |
| Plata | Materias primas | 1d | trail | 2013 | 68 | 0.4 | 35% | +0.307 | +0.060 | 1.48 | 23 | 26% | +0.482 | 1.79 | 9/14 | 1.000 |
| Netflix | Acciones | 4h | 2R | 2024 | 40 | 1.4 | 48% | +0.252 | -0.082 | 1.44 | 40 | 48% | +0.252 | 1.44 | 2/3 | 1.000 |
| Petróleo Brent | Materias primas | 1d | trail | 2012 | 63 | 0.4 | 44% | +0.199 | -0.015 | 1.42 | 13 | 31% | -0.212 | 0.57 | 8/14 | 1.000 |
| DAX | Índices | 4h | trail | 2011 | 301 | 1.6 | 38% | +1.780 | +0.292 | 4.21 | 72 | 32% | +7.295 | 12.60 | 10/16 | 1.000 |
| Eli Lilly | Acciones | 1d | trail | 2013 | 64 | 0.4 | 42% | +0.232 | +0.263 | 1.46 | 18 | 44% | +0.204 | 1.43 | 7/13 | 1.000 |
| Nikkei 225 | Índices | 1d | trail | 2012 | 72 | 0.4 | 38% | +0.232 | +0.099 | 1.40 | 24 | 38% | +0.114 | 1.22 | 8/14 | 1.000 |
| NVIDIA | Acciones | 1d | trail | 2012 | 82 | 0.5 | 37% | +0.207 | +0.203 | 1.36 | 27 | 37% | +0.011 | 1.02 | 7/14 | 1.000 |
| Binance Coin | Cripto | 1d | trail | 2018 | 56 | 0.6 | 38% | +0.253 | -0.069 | 1.42 | 22 | 32% | -0.017 | 0.97 | 4/9 | 1.000 |
| Chevron | Acciones | 1d | trail | 2013 | 58 | 0.4 | 45% | +0.183 | -0.132 | 1.35 | 15 | 27% | -0.214 | 0.63 | 8/13 | 1.000 |
| AMD | Acciones | 1d | trail | 2012 | 74 | 0.4 | 42% | +0.170 | +0.103 | 1.31 | 21 | 52% | +0.348 | 1.73 | 7/14 | 1.000 |
| Boeing | Acciones | 1d | trail | 2012 | 74 | 0.4 | 38% | +0.206 | -0.047 | 1.33 | 20 | 35% | -0.283 | 0.55 | 5/13 | 1.000 |
| Petróleo Brent | Materias primas | 1d | 2R | 2012 | 77 | 0.5 | 39% | +0.116 | -0.025 | 1.18 | 15 | 20% | -0.507 | 0.44 | 7/14 | 1.000 |
| NVIDIA | Acciones | 1d | 2R | 2012 | 100 | 0.6 | 44% | +0.101 | +0.055 | 1.15 | 30 | 47% | +0.210 | 1.34 | 7/14 | 1.000 |
| Plata | Materias primas | 1d | 2R | 2013 | 83 | 0.5 | 41% | +0.107 | -0.082 | 1.16 | 29 | 45% | +0.272 | 1.46 | 8/13 | 1.000 |
| Apple | Acciones | 1d | trail | 2013 | 77 | 0.5 | 38% | +0.140 | +0.148 | 1.23 | 21 | 38% | -0.089 | 0.87 | 7/12 | 1.000 |

## Por grupo (prueba por mes, porque los instrumentos de un grupo se mueven juntos)

| clase | tf | salida | Desde | Ops | Ops/mes | Acierto | R prom | Azar | Factor | Ops 4a | Acierto 4a | R 4a | Factor 4a | Años + | q |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Forex/oro actuales | 1d | 2R | 2012 | 267 | 1.6 | 38% | +0.004 | -0.075 | 1.01 | 74 | 42% | +0.101 | 1.16 | 9/15 | 1.000 |
| Índices | 1d | 2R | 2012 | 696 | 4.1 | 34% | -0.166 | -0.063 | 0.78 | 206 | 35% | -0.114 | 0.85 | 4/15 | 1.000 |
| Acciones | 1d | 2R | 2012 | 2732 | 16.1 | 38% | -0.117 | -0.074 | 0.84 | 794 | 36% | -0.142 | 0.81 | 3/15 | 1.000 |
| Cripto | 1d | 2R | 2018 | 426 | 4.2 | 38% | -0.123 | -0.203 | 0.83 | 210 | 38% | -0.165 | 0.78 | 3/9 | 1.000 |
| Materias primas | 1d | 2R | 2012 | 729 | 4.3 | 36% | -0.199 | -0.201 | 0.76 | 198 | 35% | -0.242 | 0.72 | 2/15 | 1.000 |
| Dólar | 1d | 2R | 2013 | 75 | 0.5 | 32% | -0.150 | -0.152 | 0.79 | 15 | 27% | -0.470 | 0.47 | 4/14 | 1.000 |
| Forex/oro actuales | 1d | trail | 2012 | 241 | 1.4 | 35% | +0.041 | -0.055 | 1.08 | 68 | 35% | -0.003 | 0.99 | 8/15 | 1.000 |
| Acciones | 1d | trail | 2012 | 2348 | 13.8 | 36% | -0.039 | -0.028 | 0.94 | 693 | 34% | -0.066 | 0.90 | 7/15 | 1.000 |
| Materias primas | 1d | trail | 2012 | 624 | 3.7 | 34% | -0.118 | -0.146 | 0.84 | 164 | 32% | -0.110 | 0.85 | 4/15 | 1.000 |
| Índices | 1d | trail | 2012 | 607 | 3.6 | 33% | -0.154 | -0.055 | 0.75 | 178 | 33% | -0.126 | 0.80 | 4/15 | 1.000 |
| Cripto | 1d | trail | 2018 | 396 | 3.9 | 35% | -0.081 | -0.166 | 0.87 | 197 | 36% | -0.159 | 0.75 | 6/9 | 1.000 |
| Dólar | 1d | trail | 2013 | 64 | 0.4 | 34% | -0.016 | -0.143 | 0.97 | 16 | 31% | -0.242 | 0.53 | 5/14 | 1.000 |
| Forex/oro actuales | 4h | 2R | 2009 | 2634 | 12.8 | 38% | +0.016 | -0.056 | 1.02 | 643 | 39% | +0.040 | 1.06 | 10/18 | 1.000 |
| Dólar | 4h | 2R | 2011 | 507 | 2.6 | 37% | -0.005 | -0.070 | 0.99 | 122 | 39% | +0.029 | 1.04 | 9/16 | 1.000 |
| Índices | 4h | 2R | 2011 | 2404 | 12.5 | 34% | -0.137 | -0.105 | 0.81 | 664 | 34% | -0.143 | 0.80 | 1/16 | 1.000 |
| Materias primas | 4h | 2R | 2009 | 1846 | 9.0 | 35% | -0.072 | -0.096 | 0.90 | 712 | 31% | -0.234 | 0.70 | 9/17 | 1.000 |
| Acciones | 4h | 2R | 2024 | 1058 | 34.7 | 34% | -0.258 | -0.187 | 0.70 | 1058 | 34% | -0.258 | 0.70 | 0/3 | 1.000 |
| Cripto | 4h | 2R | 2017 | 2688 | 24.4 | 36% | -0.371 | -0.482 | 0.59 | 1407 | 35% | -0.495 | 0.49 | 2/10 | 1.000 |
| Índices | 4h | trail | 2011 | 2167 | 11.3 | 33% | +0.112 | -0.042 | 1.18 | 603 | 32% | +0.728 | 2.14 | 5/16 | 1.000 |
| Dólar | 4h | trail | 2011 | 448 | 2.3 | 35% | +0.005 | -0.014 | 1.01 | 109 | 38% | -0.024 | 0.96 | 7/16 | 1.000 |
| Forex/oro actuales | 4h | trail | 2009 | 2347 | 11.4 | 38% | +0.052 | -0.036 | 1.09 | 583 | 37% | -0.032 | 0.94 | 12/18 | 1.000 |
| Materias primas | 4h | trail | 2009 | 1631 | 8.0 | 35% | -0.007 | -0.079 | 0.99 | 628 | 31% | -0.131 | 0.80 | 9/17 | 1.000 |
| Acciones | 4h | trail | 2024 | 957 | 31.3 | 31% | -0.215 | -0.140 | 0.71 | 957 | 31% | -0.215 | 0.71 | 0/3 | 1.000 |
| Cripto | 4h | trail | 2017 | 2516 | 22.9 | 29% | -0.371 | -0.465 | 0.55 | 1327 | 27% | -0.483 | 0.47 | 2/10 | 1.000 |

## Referencia: los pares actuales

| inst | clase | tf | salida | Desde | Ops | Ops/mes | Acierto | R prom | Azar | Factor | Ops 4a | Acierto 4a | R 4a | Factor 4a | Años + | q |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| EUR/JPY | Forex/oro actuales | 1d | 2R | 2012 | 53 | 0.3 | 36% | -0.097 | -0.128 | 0.85 | 17 | 47% | +0.103 | 1.18 | 4/13 | 1.000 |
| EUR/JPY | Forex/oro actuales | 1d | trail | 2012 | 50 | 0.3 | 34% | -0.123 | -0.143 | 0.78 | 17 | 41% | -0.196 | 0.66 | 3/12 | 1.000 |
| EUR/JPY | Forex/oro actuales | 4h | 2R | 2009 | 511 | 2.5 | 37% | -0.016 | -0.066 | 0.98 | 123 | 33% | -0.143 | 0.80 | 8/18 | 1.000 |
| EUR/JPY | Forex/oro actuales | 4h | trail | 2009 | 462 | 2.3 | 37% | +0.035 | -0.038 | 1.06 | 114 | 33% | -0.153 | 0.74 | 10/18 | 1.000 |
| EUR/USD | Forex/oro actuales | 1d | 2R | 2012 | 47 | 0.3 | 34% | -0.129 | -0.150 | 0.82 | 11 | 18% | -0.613 | 0.33 | 4/11 | 1.000 |
| EUR/USD | Forex/oro actuales | 1d | trail | 2012 | 44 | 0.3 | 27% | -0.109 | -0.130 | 0.83 | 11 | 9% | -0.545 | 0.29 | 4/11 | 1.000 |
| EUR/USD | Forex/oro actuales | 4h | 2R | 2009 | 538 | 2.6 | 37% | -0.030 | -0.084 | 0.95 | 122 | 38% | +0.005 | 1.01 | 8/18 | 1.000 |
| EUR/USD | Forex/oro actuales | 4h | trail | 2009 | 474 | 2.3 | 37% | -0.022 | -0.074 | 0.96 | 111 | 34% | -0.105 | 0.82 | 7/17 | 1.000 |
| GBP/USD | Forex/oro actuales | 1d | 2R | 2012 | 48 | 0.3 | 33% | -0.196 | -0.131 | 0.72 | 12 | 25% | -0.413 | 0.48 | 3/12 | 1.000 |
| GBP/USD | Forex/oro actuales | 1d | trail | 2012 | 45 | 0.3 | 29% | -0.230 | -0.124 | 0.59 | 11 | 9% | -0.658 | 0.13 | 3/12 | 1.000 |
| GBP/USD | Forex/oro actuales | 4h | 2R | 2009 | 534 | 2.6 | 35% | -0.053 | -0.072 | 0.92 | 124 | 37% | -0.041 | 0.94 | 7/18 | 1.000 |
| GBP/USD | Forex/oro actuales | 4h | trail | 2009 | 479 | 2.3 | 35% | -0.005 | -0.080 | 0.99 | 113 | 35% | -0.100 | 0.82 | 8/18 | 1.000 |
| Oro | Forex/oro actuales | 1d | 2R | 2013 | 68 | 0.4 | 50% | +0.423 | +0.010 | 1.81 | 24 | 58% | +0.705 | 2.63 | 10/13 | 0.799 |
| Oro | Forex/oro actuales | 1d | trail | 2013 | 59 | 0.4 | 51% | +0.542 | +0.100 | 2.50 | 20 | 60% | +0.796 | 3.42 | 11/13 | 0.690 |
| Oro | Forex/oro actuales | 4h | 2R | 2009 | 514 | 2.5 | 41% | +0.157 | -0.012 | 1.26 | 140 | 49% | +0.360 | 1.68 | 13/18 | 0.690 |
| Oro | Forex/oro actuales | 4h | trail | 2009 | 455 | 2.2 | 41% | +0.196 | +0.026 | 1.39 | 126 | 44% | +0.231 | 1.47 | 11/18 | 0.690 |
| USD/JPY | Forex/oro actuales | 1d | 2R | 2012 | 51 | 0.3 | 31% | -0.138 | -0.011 | 0.81 | 10 | 40% | +0.050 | 1.08 | 5/10 | 1.000 |
| USD/JPY | Forex/oro actuales | 1d | trail | 2012 | 43 | 0.3 | 28% | -0.016 | -0.018 | 0.98 | 9 | 33% | +0.047 | 1.08 | 2/7 | 1.000 |
| USD/JPY | Forex/oro actuales | 4h | 2R | 2009 | 537 | 2.6 | 38% | +0.026 | -0.044 | 1.04 | 134 | 37% | -0.019 | 0.97 | 10/18 | 1.000 |
| USD/JPY | Forex/oro actuales | 4h | trail | 2009 | 477 | 2.3 | 37% | +0.063 | -0.014 | 1.11 | 119 | 36% | -0.062 | 0.89 | 10/18 | 1.000 |
