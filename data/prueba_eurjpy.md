# EUR/JPY 15m: prueba dura

```
Prueba dura de EUR/JPY 15m (objetivo 1.5 ATR, Asia 17-02 MX, top 1%) y modelo del Nasdaq para observación.

Regla fijada antes de ver resultados. Se enciende si, tomando UNA operación a la vez:
  R > 0 y suerte por semana < 5% en 2016-2024; R > 0 en 2021-2024; supera a entrar al azar en el mismo horario y
  dirección; y sigue ganando con el spread 50% más caro.
Informativo: últimos 60 días de Yahoo con el modelo en vivo (nunca vistos).
Uso: python prueba_eurjpy.py eurjpy <raw>   |   python prueba_eurjpy.py nasdaq <raw>
```

## top 1.0%

| Caso | Ops | Ops/mes | Acierto | R prom | Factor | Azar mismo horario | Años + | Suerte (semana) |
|---|---|---|---|---|---|---|---|---|
| Todas las señales | 1061 | 9.8 | 54.1% | +0.096 | 1.18 | -0.338 | 7/9 | 2.42% |
| **Una a la vez** | 672 | 6.2 | 53.9% | +0.090 | 1.17 | -0.337 | 6/9 | 3.25% |
| Una a la vez 2021–2024 | 352 | 7.5 | 49.7% | +0.014 | 1.02 | -0.322 | 2/4 | 42.07% |
| Una a la vez, spread +50% | 672 | 6.2 | 53.3% | -0.036 | 0.94 | -0.337 | 3/9 | 76.57% |
| …solo compras | 334 | 3.1 | 52.7% | +0.044 | 1.08 | -0.348 | 6/9 | 26.69% |
| …solo ventas | 338 | 3.1 | 55.0% | +0.135 | 1.27 | -0.327 | 5/9 | 2.01% |

Por año (una a la vez): 2016: 65 ops +31.0R, 2017: 59 ops -9.2R, 2018: 62 ops +3.4R, 2019: 59 ops +14.0R, 2020: 75 ops +16.3R, 2021: 70 ops -4.3R, 2022: 95 ops +3.0R, 2023: 78 ops +8.2R, 2024: 109 ops -2.0R

Por hora de México: 23h: 9 ops -0.71R, 0h: 8 ops +0.61R, 1h: 17 ops -0.10R, 17h: 55 ops -0.00R, 18h: 113 ops +0.18R, 19h: 106 ops +0.04R, 20h: 64 ops +0.20R, 21h: 182 ops +0.20R, 22h: 118 ops -0.08R

**NO PASA**

## top 0.5%

| Caso | Ops | Ops/mes | Acierto | R prom | Factor | Azar mismo horario | Años + | Suerte (semana) |
|---|---|---|---|---|---|---|---|---|
| Todas las señales | 541 | 5.0 | 55.3% | +0.124 | 1.24 | -0.338 | 5/9 | 2.99% |
| **Una a la vez** | 360 | 3.3 | 56.7% | +0.156 | 1.31 | -0.337 | 7/9 | 0.88% |
| Una a la vez 2021–2024 | 196 | 4.2 | 52.0% | +0.049 | 1.09 | -0.323 | 2/4 | 29.54% |
| Una a la vez, spread +50% | 360 | 3.3 | 55.6% | +0.030 | 1.05 | -0.337 | 4/9 | 32.28% |
| …solo compras | 183 | 1.7 | 55.7% | +0.125 | 1.24 | -0.348 | 8/9 | 9.21% |
| …solo ventas | 177 | 1.6 | 57.6% | +0.188 | 1.38 | -0.327 | 7/9 | 2.08% |

Por año (una a la vez): 2016: 36 ops +18.6R, 2017: 27 ops +5.5R, 2018: 33 ops +2.5R, 2019: 34 ops +2.7R, 2020: 34 ops +17.2R, 2021: 33 ops -3.4R, 2022: 53 ops +3.3R, 2023: 34 ops -1.6R, 2024: 76 ops +11.3R

Por hora de México: 23h: 2 ops -1.21R, 0h: 5 ops +0.66R, 1h: 5 ops +0.09R, 17h: 18 ops +0.01R, 18h: 52 ops +0.14R, 19h: 51 ops +0.03R, 20h: 42 ops +0.44R, 21h: 115 ops +0.23R, 22h: 70 ops +0.01R

**PASA**

## Últimos 60 días, nunca vistos (modelo en vivo, sin velas de 1 minuto)

17 operaciones, acierto 35%, R promedio -0.362, total -6.2R. Azar en el mismo horario: -0.257R.
