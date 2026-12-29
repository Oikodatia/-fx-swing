# Señales en prueba 15m: prueba dura

```
Modelo 15m para las señales en prueba (Nasdaq 100 tarde top 1%, Brent Asia top 0.2%; objetivo 1.5 ATR) y su prueba dura.

La prueba es informativa: una operación a la vez, 2021-2024, spread 50% más caro y últimos 60 días de Yahoo.
Uso: python modelo_pruebas.py <raw>   →  data/models/pruebas15.pkl y data/modelo_pruebas.md
```

## Nasdaq 100

| Caso | Ops | Acierto | R prom | Factor | Años + | Suerte (semana) |
|---|---|---|---|---|---|---|
| Todas | 272 | 52.6% | +0.229 | 1.46 | 7/9 | 0.5% |
| **Una a la vez** | 157 | 56.1% | +0.320 | 1.69 | 7/9 | 0.1% |
| Una a la vez 2021–2024 | 92 | 51.1% | +0.203 | 1.39 | 2/4 | 5.7% |
| Una a la vez, spread +50% | 157 | 56.1% | +0.302 | 1.64 | 7/9 | 0.1% |

Últimos 60 días (nunca vistos): 1 señales, acierto 0%, -1.015R por operación; al azar en ese horario -0.169R.

## Petróleo Brent

| Caso | Ops | Acierto | R prom | Factor | Años + | Suerte (semana) |
|---|---|---|---|---|---|---|
| Todas | 477 | 57.2% | +0.195 | 1.39 | 7/9 | 2.1% |
| **Una a la vez** | 279 | 55.6% | +0.122 | 1.22 | 7/9 | 14.6% |
| Una a la vez 2021–2024 | 124 | 54.0% | +0.209 | 1.45 | 3/4 | 4.5% |
| Una a la vez, spread +50% | 279 | 55.2% | +0.070 | 1.12 | 7/9 | 27.3% |

Últimos 60 días (nunca vistos): 50 señales, acierto 40%, -0.137R por operación; al azar en ese horario -0.127R.

