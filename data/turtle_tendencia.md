# Turtle Soup a favor de la tendencia (EMA 50/200): validación

Historia: 14/02/2022 a 02/12/2026, 5 pares, costos reales (spread + deslizamiento + swap).
Variantes probadas: 48 (1h/4h/1d, con y sin vela de confirmación, objetivo 1:1 a 1:3, cierre 10 o 20 velas).

## Reglas fijadas antes de ver resultados
1. Factor de beneficio ≥ 1.10 dentro y fuera de muestra (≥ 40 operaciones fuera).
2. Walk-forward ≥ 1.05.
3. Probabilidad de suerte < 5%.

## Variante elegida (solo con el 70% inicial de los datos)
**4h**, barrido de 20 velas, confirmación=sí, objetivo 1:1.0, cierre a 20 velas.

| Periodo | Operaciones | Acierto | Factor beneficio | R promedio | R total |
|---|---|---|---|---|---|
| Dentro de muestra | 109 | 54.1% | 1.0 | 0.002 | +0.2 |
| Fuera de muestra | 42 | 45.2% | 0.65 | -0.208 | -8.7 |
| Todo | 151 | 51.7% | 0.89 | -0.057 | -8.5 |

Por par (todo el periodo):

| Par | Operaciones | Acierto | Factor beneficio | R total |
|---|---|---|---|---|
| EUR/JPY | 24 | 54.2% | 0.96 | -0.4 |
| EUR/USD | 38 | 47.4% | 0.79 | -4.4 |
| GBP/USD | 31 | 48.4% | 0.79 | -3.6 |
| USD/JPY | 29 | 44.8% | 0.64 | -6.2 |
| XAU/USD | 29 | 65.5% | 1.58 | +6.1 |

## Walk-forward

| Bloque probado | Variante elegida con el pasado | Operaciones | Factor beneficio | R |
|---|---|---|---|---|
| 03/12/2022 – 21/09/2023 | 4h conf=False 1:3.0 20v | 88 | 0.99 | -0.8 |
| 21/09/2023 – 09/07/2024 | 4h conf=False 1:3.0 20v | 78 | 0.79 | -13.0 |
| 09/07/2024 – 27/04/2025 | 4h conf=False 1:2.0 20v | 96 | 0.7 | -21.7 |
| 27/04/2025 – 13/02/2026 | 1h conf=True 1:3.0 20v | 114 | 0.74 | -24.2 |
| 13/02/2026 – 02/12/2026 | 4h conf=True 1:3.0 10v | 23 | 0.74 | -4.2 |
| **Total** | | 399 | **0.8** | -63.9 |

Probabilidad de que la ganancia sea suerte (bootstrap): **75.5%**

## Como complemento de la estrategia swing
- Correlación mensual con swing: 0.15 (cerca de 0 o negativa = se complementan).
- Peor caída mensual acumulada: solo swing -28.6R; swing + Turtle Soup -33.1R.

## Mejor variante por temporalidad (informativo)

| Temporalidad | Variante | Dentro | Fuera |
|---|---|---|---|
| 1h | conf=True 1:3.0 20v | PF 0.98 (421 ops) | PF 0.72 (171 ops) |
| 4h | conf=True 1:1.0 20v | PF 1.0 (109 ops) | PF 0.65 (42 ops) |
| 1d | conf=False 1:2.0 10v | PF 1.02 (47 ops) | PF 0.76 (24 ops) |

## Decisión
- Regla 1: ❌  Regla 2: ❌  Regla 3: ❌
- **NO SE ACTIVA**
