# Nasdaq 100 por la tarde: prueba dura

```
Prueba dura de lo único que pasó: Nasdaq 100, 1h, objetivo 1 ATR, tarde (12-17 MX).

1. Misma validación año por año 2016-2024, con el modelo original y con uno sin velas chicas (para poder usar Yahoo).
2. Datos nunca vistos: ene-2025 a dic-2026 (NQ=F de Yahoo). Entrena hasta 2023, umbral con 2024.
Se descuenta también el swap si cruza las 17:00 de Nueva York, se separan compras y ventas, se compara con TODAS las
entradas candidatas del mismo horario y dirección, y la suerte se mide por semana (las señales salen en racimo).
Uso: python nuevos_nasdaq.py <raw>
```

## modelo original, top 1.0%

| Periodo | Dirección | Ops | Acierto | R prom | Factor | Azar mismo horario | Años + | Suerte (por semana) |
|---|---|---|---|---|---|---|---|---|
| 2016–2024 | Todas | 233 | 66% | +0.237 | 1.65 | -0.070 | 8/9 | 0.0% |
| 2016–2024 | Compras | 211 | 66% | +0.243 | 1.67 | -0.062 | 8/9 | 0.0% |
| 2016–2024 | Ventas | 22 | 64% | +0.174 | 1.42 | -0.149 | 5/8 | 19.5% |
| 2021–2024 | Todas | 131 | 66% | +0.226 | 1.60 | -0.090 | 3/4 | 0.4% |
| 2021–2024 | Compras | 120 | 67% | +0.248 | 1.69 | -0.088 | 4/4 | 0.2% |
| 2021–2024 | Ventas | 11 | 55% | -0.015 | 0.97 | -0.111 | 2/4 | 51.9% |

Por hora (México = hora − 1): 12h: 14 ops -0.10R, 13h: 30 ops +0.25R, 14h: 63 ops +0.12R, 15h: 75 ops +0.31R, 16h: 51 ops +0.37R

## modelo original, top 0.5%

| Periodo | Dirección | Ops | Acierto | R prom | Factor | Azar mismo horario | Años + | Suerte (por semana) |
|---|---|---|---|---|---|---|---|---|
| 2016–2024 | Todas | 123 | 67% | +0.266 | 1.76 | -0.066 | 7/9 | 0.2% |
| 2016–2024 | Compras | 117 | 67% | +0.249 | 1.69 | -0.062 | 7/9 | 0.5% |
| 2016–2024 | Ventas | 6 | 83% | +0.607 | 4.51 | -0.149 | 4/5 | 100.0% |
| 2021–2024 | Todas | 71 | 69% | +0.299 | 1.89 | -0.089 | 3/4 | 0.5% |
| 2021–2024 | Compras | 67 | 69% | +0.289 | 1.85 | -0.088 | 3/4 | 0.8% |
| 2021–2024 | Ventas | 4 | – | – | – | – | – | – |

## sin velas chicas, top 1.0%

| Periodo | Dirección | Ops | Acierto | R prom | Factor | Azar mismo horario | Años + | Suerte (por semana) |
|---|---|---|---|---|---|---|---|---|
| 2016–2024 | Todas | 202 | 59% | +0.107 | 1.24 | -0.074 | 6/9 | 7.8% |
| 2016–2024 | Compras | 175 | 58% | +0.093 | 1.21 | -0.062 | 5/9 | 12.7% |
| 2016–2024 | Ventas | 27 | 63% | +0.197 | 1.50 | -0.149 | 6/8 | 16.2% |
| 2021–2024 | Todas | 114 | 63% | +0.194 | 1.50 | -0.091 | 4/4 | 2.0% |
| 2021–2024 | Compras | 98 | 62% | +0.174 | 1.44 | -0.088 | 3/4 | 4.5% |
| 2021–2024 | Ventas | 16 | 69% | +0.318 | 1.97 | -0.111 | 4/4 | 11.5% |

Por hora (México = hora − 1): 12h: 10 ops -0.68R, 13h: 26 ops +0.31R, 14h: 52 ops +0.04R, 15h: 64 ops +0.11R, 16h: 50 ops +0.21R

## sin velas chicas, top 0.5%

| Periodo | Dirección | Ops | Acierto | R prom | Factor | Azar mismo horario | Años + | Suerte (por semana) |
|---|---|---|---|---|---|---|---|---|
| 2016–2024 | Todas | 108 | 69% | +0.293 | 1.87 | -0.073 | 8/9 | 0.1% |
| 2016–2024 | Compras | 94 | 68% | +0.282 | 1.82 | -0.062 | 7/9 | 0.3% |
| 2016–2024 | Ventas | 14 | 71% | +0.364 | 2.20 | -0.149 | 5/8 | 8.3% |
| 2021–2024 | Todas | 64 | 72% | +0.361 | 2.19 | -0.090 | 4/4 | 0.1% |
| 2021–2024 | Compras | 58 | 71% | +0.335 | 2.06 | -0.088 | 4/4 | 0.4% |
| 2021–2024 | Ventas | 6 | 83% | +0.608 | 4.49 | -0.111 | 3/4 | 100.0% |

## Datos nunca vistos: 2025–2026 (sin velas chicas)

| Periodo | Dirección | Ops | Acierto | R prom | Factor | Azar mismo horario | Años + | Suerte (por semana) |
|---|---|---|---|---|---|---|---|---|
| top 1.0% tarde | Todas | 15 | 60% | +0.141 | 1.32 | -0.084 | 2/2 | 30.5% |
| top 1.0% tarde | Compras | 9 | 44% | -0.183 | 0.70 | -0.087 | 0/2 | 68.6% |
| top 1.0% tarde | Ventas | 6 | 83% | +0.628 | 4.55 | -0.079 | 2/2 | 100.0% |
| top 1.0% todo el día | Todas | 76 | 50% | -0.063 | 0.88 | -0.084 | 1/2 | 69.1% |
| top 1.0% todo el día | Compras | 53 | 43% | -0.195 | 0.68 | -0.088 | 1/2 | 89.3% |
| top 1.0% todo el día | Ventas | 23 | 65% | +0.243 | 1.65 | -0.075 | 1/2 | 18.5% |
| top 0.5% tarde | Todas | 5 | 80% | +0.560 | 3.70 | -0.086 | 2/2 | 100.0% |
| top 0.5% tarde | Compras | 4 | – | – | – | – | – | – |
| top 0.5% tarde | Ventas | 1 | – | – | – | – | – | – |
| top 0.5% todo el día | Todas | 29 | 55% | +0.045 | 1.09 | -0.085 | 1/2 | 41.8% |
| top 0.5% todo el día | Compras | 22 | 50% | -0.058 | 0.89 | -0.088 | 1/2 | 59.7% |
| top 0.5% todo el día | Ventas | 7 | 71% | +0.367 | 2.21 | -0.075 | 1/2 | 100.0% |
