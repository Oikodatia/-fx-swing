# Turtle Soup clásica: validación

Historia: 14/02/2022 a 02/12/2026, 5 pares, costos reales (spread + deslizamiento + swap).
Variantes probadas: 48 (1h/4h/1d, con y sin vela de confirmación, objetivo 1:1 a 1:3, cierre 10 o 20 velas).

## Reglas fijadas antes de ver resultados
1. Factor de beneficio ≥ 1.10 dentro y fuera de muestra (≥ 40 operaciones fuera).
2. Walk-forward ≥ 1.05.
3. Probabilidad de suerte < 5%.

## Variante elegida (solo con el 70% inicial de los datos)
**1d**, barrido de 20 velas, confirmación=no, objetivo 1:2.0, cierre a 10 velas.

| Periodo | Operaciones | Acierto | Factor beneficio | R promedio | R total |
|---|---|---|---|---|---|
| Dentro de muestra | 113 | 33.6% | 0.88 | -0.081 | -9.1 |
| Fuera de muestra | 46 | 19.6% | 0.39 | -0.511 | -23.5 |
| Todo | 159 | 29.6% | 0.72 | -0.205 | -32.6 |

Por par (todo el periodo):

| Par | Operaciones | Acierto | Factor beneficio | R total |
|---|---|---|---|---|
| EUR/JPY | 35 | 34.3% | 0.89 | -2.7 |
| EUR/USD | 31 | 32.3% | 0.77 | -5.0 |
| GBP/USD | 41 | 26.8% | 0.56 | -13.5 |
| USD/JPY | 28 | 28.6% | 0.78 | -4.3 |
| XAU/USD | 24 | 25.0% | 0.62 | -7.1 |

## Walk-forward

| Bloque probado | Variante elegida con el pasado | Operaciones | Factor beneficio | R |
|---|---|---|---|---|
| 03/12/2022 – 21/09/2023 | 4h conf=True 1:1.0 20v | 65 | 0.71 | -10.8 |
| 21/09/2023 – 09/07/2024 | 1d conf=False 1:3.0 20v | 26 | 0.63 | -8.5 |
| 09/07/2024 – 27/04/2025 | 1d conf=False 1:1.5 10v | 24 | 0.56 | -7.8 |
| 27/04/2025 – 13/02/2026 | 1d conf=False 1:3.0 10v | 28 | 0.53 | -10.6 |
| 13/02/2026 – 02/12/2026 | 1d conf=True 1:1.0 10v | 6 | 0.93 | -0.2 |
| **Total** | | 149 | **0.63** | -37.9 |

Probabilidad de que la ganancia sea suerte (bootstrap): **97.3%**

## Como complemento de la estrategia swing
- Correlación mensual con swing: -0.06 (cerca de 0 o negativa = se complementan).
- Peor caída mensual acumulada: solo swing -28.6R; swing + Turtle Soup -28.9R.

## Mejor variante por temporalidad (informativo)

| Temporalidad | Variante | Dentro | Fuera |
|---|---|---|---|
| 1h | conf=True 1:3.0 20v | PF 0.85 (873 ops) | PF 0.82 (378 ops) |
| 4h | conf=True 1:1.0 20v | PF 0.76 (236 ops) | PF 0.91 (97 ops) |
| 1d | conf=False 1:2.0 10v | PF 0.88 (113 ops) | PF 0.39 (46 ops) |

## Decisión
- Regla 1: ❌  Regla 2: ❌  Regla 3: ❌
- **NO SE ACTIVA**
