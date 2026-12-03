# Investigación: ¿existe una mejor combinación de indicadores y temporalidad?

Diseño fijado antes de ver resultados: 6 familias de señales × 5 temporalidades × 9 salidas, 5 pares, costos reales.
Se elige solo con el periodo de descubrimiento; el periodo de validación queda bloqueado y se usa una sola vez.
Se corrige por el número de pruebas (Sharpe deflactado) y se mide la probabilidad de sobreajuste (PBO).

## Pista A: 15m/30m
Descubrimiento desde 2022-01-01 hasta 2024-01-01; validación bloqueada desde 2024-01-01. 216 configuraciones probadas.

- Configuraciones con ganancia promedio positiva: 4/216 en descubrimiento; 0/216 en validación.
- **Probabilidad de sobreajuste (PBO): 3%** (si es alta, la 'mejor' del descubrimiento suele fallar fuera).

| # | Configuración | Desc.: ops / acierto / R prom / FB | Sharpe deflactado | Validación: ops / acierto / R prom / FB | Suerte (p) | ¿Pasa? |
|---|---|---|---|---|---|---|
| 1 | 30min · rango_asia (tendencia) · stop 2.0×ATR · objetivo 1:3 | 1110 / 34.9% / +0.046 / 1.07 | 0.00 | 679 / 34.3% / -0.052 / 0.92 | 82% | ❌ |
| 2 | 30min · estocastico (emas) · stop 2.0×ATR · objetivo 1:3 | 351 / 35.3% / +0.078 / 1.12 | 0.02 | 246 / 30.9% / -0.148 / 0.79 | 94% | ❌ |
| 3 | 30min · estocastico (emas) · stop 1.5×ATR · objetivo 1:3 | 353 / 32.3% / +0.066 / 1.09 | 0.01 | 248 / 25.4% / -0.277 / 0.66 | 100% | ❌ |
| 4 | 30min · estocastico (emas) · stop 2.0×ATR · objetivo 1:2 | 353 / 37.7% / +0.005 / 1.01 | 0.00 | 247 / 35.2% / -0.148 / 0.78 | 96% | ❌ |
| 5 | 30min · bollinger_rango (20) · stop 2.0×ATR · objetivo 1:3 | 1359 / 35.4% / -0.016 / 0.97 | 0.00 | 976 / 34.1% / -0.091 / 0.86 | 98% | ❌ |

Mejor configuración por familia (elegida en descubrimiento) y cómo le fue en validación:

| Familia | Configuración | R prom desc. | R prom validación | FB validación |
|---|---|---|---|---|
| ruptura | 30min · ruptura (55) · stop 2.0×ATR · objetivo 1:3 | -0.026 | -0.026 | 0.96 |
| rsi_retroceso | 30min · rsi_retroceso ((30, 70)) · stop 2.0×ATR · objetivo 1:1 | -0.054 | -0.041 | 0.92 |
| macd | 30min · macd (cruce) · stop 2.0×ATR · objetivo 1:3 | -0.035 | -0.058 | 0.91 |
| bollinger_rango | 30min · bollinger_rango (20) · stop 2.0×ATR · objetivo 1:3 | -0.016 | -0.091 | 0.86 |
| estocastico | 30min · estocastico (emas) · stop 2.0×ATR · objetivo 1:3 | +0.078 | -0.148 | 0.79 |
| rango_asia | 30min · rango_asia (tendencia) · stop 2.0×ATR · objetivo 1:3 | +0.046 | -0.052 | 0.92 |

Por temporalidad (mejor en descubrimiento → validación; y cuántas configuraciones ganan en validación):

| Temporalidad | R prom desc. | R prom validación | Ganan en validación |
|---|---|---|---|
| 15min | -0.051 | -0.041 | 0/108 |
| 30min | +0.046 | -0.052 | 0/108 |

## Pista B: 1h/2h/4h
Descubrimiento desde 2022-02-14 hasta 2025-01-01; validación bloqueada desde 2025-01-01. 306 configuraciones probadas.

- Configuraciones con ganancia promedio positiva: 111/306 en descubrimiento; 89/306 en validación.
- **Probabilidad de sobreajuste (PBO): 59%** (si es alta, la 'mejor' del descubrimiento suele fallar fuera).

| # | Configuración | Desc.: ops / acierto / R prom / FB | Sharpe deflactado | Validación: ops / acierto / R prom / FB | Suerte (p) | ¿Pasa? |
|---|---|---|---|---|---|---|
| 1 | 4h · ruptura (55) · stop 2.0×ATR · objetivo 1:3 | 351 / 42.7% / +0.216 / 1.38 | 0.35 | 237 / 38.8% / +0.085 / 1.15 | 18% | ❌ |
| 2 | 2h · macd (cruce) · stop 2.0×ATR · objetivo 1:3 | 1060 / 39.2% / +0.106 / 1.18 | 0.00 | 705 / 34.3% / -0.019 / 0.97 | 64% | ❌ |
| 3 | 2h · ruptura (20) · stop 2.0×ATR · objetivo 1:2 | 1022 / 42.4% / +0.081 / 1.15 | 0.00 | 671 / 39.2% / +0.027 / 1.05 | 31% | ❌ |
| 4 | 4h · ruptura (20) · stop 2.0×ATR · objetivo 1:3 | 470 / 37.9% / +0.142 / 1.23 | 0.07 | 314 / 38.9% / +0.113 / 1.19 | 8% | ❌ |
| 5 | 4h · ruptura (55) · stop 1.5×ATR · objetivo 1:3 | 411 / 34.5% / +0.161 / 1.24 | 0.09 | 268 / 35.1% / +0.112 / 1.17 | 13% | ❌ |

Mejor configuración por familia (elegida en descubrimiento) y cómo le fue en validación:

| Familia | Configuración | R prom desc. | R prom validación | FB validación |
|---|---|---|---|---|
| ruptura | 4h · ruptura (55) · stop 2.0×ATR · objetivo 1:3 | +0.216 | +0.085 | 1.15 |
| rsi_retroceso | 1h · rsi_retroceso ((30, 70)) · stop 2.0×ATR · objetivo 1:1 | +0.099 | -0.012 | 0.97 |
| macd | 2h · macd (cruce) · stop 2.0×ATR · objetivo 1:3 | +0.106 | -0.019 | 0.97 |
| bollinger_rango | 4h · bollinger_rango (20) · stop 2.0×ATR · objetivo 1:3 | +0.137 | +0.188 | 1.32 |
| estocastico | 1h · estocastico (emas) · stop 2.0×ATR · objetivo 1:3 | +0.061 | +0.055 | 1.09 |
| rango_asia | 2h · rango_asia (tendencia) · stop 2.0×ATR · objetivo 1:3 | +0.083 | +0.038 | 1.06 |

Referencia, **nuestra estrategia actual** (4h · ruptura (55) · stop 1.5×ATR · objetivo 1:2): descubrimiento +0.106 R/op (FB 1.17), validación +0.182 R/op (FB 1.31, 296 ops).

Por temporalidad (mejor en descubrimiento → validación; y cuántas configuraciones ganan en validación):

| Temporalidad | R prom desc. | R prom validación | Ganan en validación |
|---|---|---|---|
| 1h | +0.099 | -0.012 | 11/108 |
| 2h | +0.106 | -0.019 | 20/108 |
| 4h | +0.216 | +0.085 | 44/72 |

## Conclusión
**Ninguna configuración pasó todos los filtros.** Lo que parece mejor en el descubrimiento no se sostiene en datos nuevos.
