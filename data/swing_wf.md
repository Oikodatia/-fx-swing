# Swing con validación año por año (2013–2024)

Cada año se elige la mejor de 135 variantes usando solo años anteriores y se prueba en ese año sin haberlo visto. Mismos parámetros para los 5 pares actuales, con spread, deslizamiento y swap.

## Ventana creciente (desde 2010)

| Año | Variante elegida | Ops | Acierto | R total | R prom |
|---|---|---|---|---|---|
| 2013 | 1d ruptura 55, stop 1.0 ATR, 1:3 | 43 | 33% | +8.0 | +0.187 |
| 2014 | 4h pullback RSI 30/70, stop 1.5 ATR, 1:3 | 22 | 27% | -3.9 | -0.176 |
| 2015 | 4h pullback RSI 30/70, stop 2.0 ATR, 1:2 | 21 | 33% | -7.7 | -0.366 |
| 2016 | 4h pullback RSI 30/70, stop 1.5 ATR, 1:2 | 27 | 26% | -9.5 | -0.350 |
| 2017 | 4h pullback RSI 30/70, stop 1.0 ATR, 1:3 | 18 | 28% | -0.3 | -0.016 |
| 2018 | 4h pullback RSI 30/70, stop 1.0 ATR, 1:3 | 23 | 30% | +3.1 | +0.135 |
| 2019 | 4h pullback RSI 30/70, stop 1.0 ATR, 1:3 | 22 | 23% | -7.5 | -0.343 |
| 2020 | 1d ruptura 55, stop 1.0 ATR, 1:3 | 37 | 35% | +8.3 | +0.224 |
| 2021 | 1d ruptura 55, stop 1.0 ATR, 1:3 | 35 | 20% | -12.1 | -0.346 |
| 2022 | 4h pullback RSI 30/70, stop 1.5 ATR, 1:2 | 18 | 22% | -7.2 | -0.399 |
| 2023 | 1d ruptura 55, stop 1.0 ATR, 1:3 | 40 | 22% | -9.2 | -0.230 |
| 2024 | 1d ruptura 55, stop 1.0 ATR, 1:3 | 35 | 29% | +0.5 | +0.014 |

**Total fuera de muestra:** 341 ops, acierto 27.6%, R prom -0.110, R total -37.4, factor 0.86, suerte 89.2%, años ganadores 4/12 → ❌ no pasa

## Ventana reciente (3 años previos)

| Año | Variante elegida | Ops | Acierto | R total | R prom |
|---|---|---|---|---|---|
| 2013 | 1d ruptura 55, stop 1.0 ATR, 1:3 | 43 | 33% | +8.0 | +0.187 |
| 2014 | 1d ruptura 55, stop 1.0 ATR, 1:3 | 41 | 29% | +1.9 | +0.046 |
| 2015 | 1d ruptura 55, stop 2.0 ATR, 1:3 | 18 | 44% | +4.8 | +0.268 |
| 2016 | 1d ruptura 20, stop 2.0 ATR, 1:3 | 34 | 26% | -10.4 | -0.305 |
| 2017 | 1d pullback RSI 40/60, stop 1.0 ATR, 1:2 | 39 | 23% | -16.5 | -0.423 |
| 2018 | 1d ruptura 55, stop 1.0 ATR, 1:2 | 34 | 35% | -2.0 | -0.059 |
| 2019 | 1d ruptura 55, stop 1.0 ATR, 1:1.5 | 34 | 44% | +0.5 | +0.015 |
| 2020 | 1d ruptura 55, stop 1.0 ATR, 1:1.5 | 44 | 43% | -0.0 | -0.001 |
| 2021 | 1d ruptura 55, stop 1.0 ATR, 1:3 | 35 | 20% | -12.1 | -0.346 |
| 2022 | 1d ruptura 55, stop 1.5 ATR, 1:3 | 31 | 42% | +13.6 | +0.439 |
| 2023 | 1d ruptura 55, stop 1.0 ATR, 1:3 | 40 | 22% | -9.2 | -0.230 |
| 2024 | 1d ruptura 20, stop 1.5 ATR, 1:3 | 37 | 38% | +7.5 | +0.202 |

**Total fuera de muestra:** 430 ops, acierto 32.8%, R prom -0.032, R total -13.9, factor 0.96, suerte 66.4%, años ganadores 6/12 → ❌ no pasa

Referencia — estrategia actual fija (4h ruptura 55, stop 1.5 ATR, 1:2), 2013–2024: 1840 ops, R prom -0.044, R total -80.7.

Las 5 mejores variantes en todo 2013–2024 (ojo: elegidas viendo el resultado, solo como referencia):

- 1d pullback RSI 30/70, stop 1.0 ATR, 1:3: 40 ops, R prom +0.191, R total +7.6
- 1d pullback RSI 30/70, stop 2.0 ATR, 1:2: 36 ops, R prom +0.102, R total +3.7
- 1d pullback RSI 30/70, stop 1.0 ATR, 1:2: 40 ops, R prom +0.101, R total +4.0
- 1d ruptura 55, stop 1.0 ATR, 1:2: 458 ops, R prom +0.077, R total +35.0
- 1d ruptura 55, stop 1.0 ATR, 1:3: 414 ops, R prom +0.071, R total +29.5

## Conclusión
**El swing no pasa:** elegir la mejor variante con el pasado no gana de forma consistente en los años siguientes.
