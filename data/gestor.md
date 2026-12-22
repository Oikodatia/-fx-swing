# Tarjeta del gestor: probabilidades y mejor acción (prueba 2020–2024, sin haberla visto)

El modelo aprende con 2012–2019 qué pasa desde cada punto de una operación (con distintos niveles de stop) y se prueba en 2020–2024. Política: en cada vela elige cerrar, seguir o apretar el stop, lo que valga más según el modelo (con margen de 0.05R).

## Swing 4h

**Calibración:** error de las probabilidades 0.497 contra 0.528 sin modelo (6% mejor); error del valor esperado 1.13R contra 1.24R.

| Probabilidad de TP que da el modelo | Veces que llegó al TP | Casos |
|---|---|---|
| 5% | 17% | 2851 |
| 15% | 22% | 3429 |
| 25% | 29% | 2988 |
| 35% | 34% | 2209 |
| 45% | 37% | 1610 |
| 55% | 40% | 1341 |
| 65% | 50% | 1081 |
| 82% | 63% | 1821 |

| Manejo | Resultado 2020–2024 |
|---|---|
| Stop y objetivo fijos | 836 ops · acierto 36.0% · R prom -0.029 · factor 0.96 |
| Regla anterior (stop que sigue al precio) | 836 ops · acierto 35.5% · R prom +0.049 · factor 1.09 |
| **Mejor acción del modelo** | **836 ops · acierto 38.4% · R prom -0.054 · factor 0.83** |

Mejora contra fijo: -0.025R por operación (suerte 73.2%, mejora en 2/6 años). Contra la regla anterior: -0.104R (suerte 98.0%). Acciones sugeridas: 41 veces mover el stop, 622 veces cerrar. → ❌ no pasa

## Intradía 15m

**Calibración:** error de las probabilidades 0.479 contra 0.587 sin modelo (18% mejor); error del valor esperado 0.80R contra 0.90R.

| Probabilidad de TP que da el modelo | Veces que llegó al TP | Casos |
|---|---|---|
| 6% | 7% | 19791 |
| 15% | 17% | 39899 |
| 25% | 26% | 42953 |
| 35% | 35% | 37524 |
| 45% | 45% | 27160 |
| 55% | 53% | 20102 |
| 65% | 63% | 13544 |
| 78% | 74% | 12015 |

| Manejo | Resultado 2020–2024 |
|---|---|
| Stop y objetivo fijos | 14094 ops · acierto 44.0% · R prom -0.407 · factor 0.45 |
| Regla anterior (modelo seguir o cerrar) | 14094 ops · acierto 35.1% · R prom -0.315 · factor 0.40 |
| **Mejor acción del modelo** | **14094 ops · acierto 32.6% · R prom -0.354 · factor 0.32** |

Mejora contra fijo: +0.053R por operación (suerte 0.0%, mejora en 6/6 años). Contra la regla anterior: -0.039R (suerte 100.0%). Acciones sugeridas: 279 veces mover el stop, 8657 veces cerrar. → ❌ no pasa

## Intradía 1h

**Calibración:** error de las probabilidades 0.466 contra 0.529 sin modelo (12% mejor); error del valor esperado 0.95R contra 1.04R.

| Probabilidad de TP que da el modelo | Veces que llegó al TP | Casos |
|---|---|---|
| 7% | 11% | 7608 |
| 15% | 19% | 16453 |
| 25% | 27% | 19837 |
| 35% | 34% | 15853 |
| 45% | 43% | 11579 |
| 55% | 49% | 8076 |
| 65% | 56% | 5564 |
| 80% | 71% | 5795 |

| Manejo | Resultado 2020–2024 |
|---|---|
| Stop y objetivo fijos | 4698 ops · acierto 39.4% · R prom -0.141 · factor 0.79 |
| Regla anterior (modelo seguir o cerrar) | 4698 ops · acierto 42.0% · R prom -0.045 · factor 0.88 |
| **Mejor acción del modelo** | **4698 ops · acierto 35.3% · R prom -0.112 · factor 0.62** |

Mejora contra fijo: +0.030R por operación (suerte 2.2%, mejora en 5/6 años). Contra la regla anterior: -0.067R (suerte 100.0%). Acciones sugeridas: 448 veces mover el stop, 3578 veces cerrar. → ❌ no pasa

