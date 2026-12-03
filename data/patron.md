# ¿Hay un patrón en las pocas entradas intradía que sí ganan?

163,190 entradas candidatas (todos los cruces del estocástico en 15m/30m/1h, 5 pares, 2022–2024), con costos de cuenta estándar. El modelo aprende con ene-2022 a jun-2023, fija su umbral con jul–dic 2023 y se prueba en 2024, que nunca vio.

## 15min · stop 1 ATR · objetivo 1 ATR

| Grupo (en 2024) | Operaciones | Por día | Acierto | R promedio | Factor | Suerte | Pesos/op (0.01 lote) |
|---|---|---|---|---|---|---|---|
| Todas las entradas | 36880 | 116.3 | 48.8% | -0.255 | 0.59 | 100% | -4.3 |
| Top 10% del modelo | 3806 | 12.0 | 51.0% | -0.199 | 0.66 | 100% | -3.7 | 
| Top 5% del modelo | 1851 | 5.8 | 52.2% | -0.164 | 0.71 | 100% | -3.7 | 
| Top 1% del modelo | 395 | 1.2 | 55.7% | -0.077 | 0.85 | 94% | -3.9 | 
| Top 0.5% del modelo | 188 | 0.6 | 57.4% | -0.023 | 0.95 | 64% | -1.2 | 
| Top 0.2% del modelo | 81 | 0.3 | 54.3% | -0.083 | 0.83 | 79% | -5.0 | 

Mejor patrón del árbol: en entrenamiento 8695 ops, acierto 50.2%, R -0.103; **en 2024: 3263 ops, acierto 50.2%, R -0.09, factor 0.83**.

```
|--- atr_rel <= 7.02
|   |--- atr_rel <= 4.30
|   |   |--- di_alineado <= 0.05
|   |   |   |--- value: [-0.38]
|   |   |--- di_alineado >  0.05
|   |   |   |--- value: [-0.52]
|   |--- atr_rel >  4.30
|   |   |--- di_alineado <= -0.09
|   |   |   |--- value: [-0.25]
|   |   |--- di_alineado >  -0.09
|   |   |   |--- value: [-0.33]
|--- atr_rel >  7.02
|   |--- atr_rel <= 10.83
|   |   |--- par_id <= 3.50
|   |   |   |--- value: [-0.18]
|   |   |--- par_id >  3.50
|   |   |   |--- value: [-0.33]
|   |--- atr_rel >  10.83
|   |   |--- par_id <= 3.50
|   |   |   |--- value: [-0.10]
|   |   |--- par_id >  3.50
|   |   |   |--- value: [-0.18]

```

## 15min · stop 1 ATR · objetivo 1.5 ATR

| Grupo (en 2024) | Operaciones | Por día | Acierto | R promedio | Factor | Suerte | Pesos/op (0.01 lote) |
|---|---|---|---|---|---|---|---|
| Todas las entradas | 36880 | 116.3 | 39.7% | -0.254 | 0.65 | 100% | -4.2 |
| Top 10% del modelo | 3655 | 11.5 | 44.0% | -0.128 | 0.8 | 100% | -1.8 | 
| Top 5% del modelo | 1823 | 5.7 | 45.0% | -0.109 | 0.82 | 100% | -0.9 | 
| Top 1% del modelo | 331 | 1.0 | 47.4% | -0.024 | 0.96 | 65% | +3.7 | 
| Top 0.5% del modelo | 145 | 0.5 | 49.0% | +0.047 | 1.09 | 31% | +5.7 | 
| Top 0.2% del modelo | 59 | 0.2 | 59.3% | +0.315 | 1.78 | 2% | +17.1 | 

Mejor patrón del árbol: en entrenamiento 8768 ops, acierto 42.6%, R -0.099; **en 2024: 3986 ops, acierto 40.7%, R -0.131, factor 0.79**.

```
|--- atr_rel <= 8.16
|   |--- atr_rel <= 4.34
|   |   |--- di_alineado <= 0.17
|   |   |   |--- value: [-0.36]
|   |   |--- di_alineado >  0.17
|   |   |   |--- value: [-0.52]
|   |--- atr_rel >  4.34
|   |   |--- par_id <= 3.50
|   |   |   |--- value: [-0.25]
|   |   |--- par_id >  3.50
|   |   |   |--- value: [-0.46]
|--- atr_rel >  8.16
|   |--- par_id <= 3.50
|   |   |--- tend_diaria <= 0.00
|   |   |   |--- value: [-0.17]
|   |   |--- tend_diaria >  0.00
|   |   |   |--- value: [-0.10]
|   |--- par_id >  3.50
|   |   |--- atr_rel <= 13.92
|   |   |   |--- value: [-0.27]
|   |   |--- atr_rel >  13.92
|   |   |   |--- value: [-0.12]

```

## 30min · stop 1 ATR · objetivo 1 ATR

| Grupo (en 2024) | Operaciones | Por día | Acierto | R promedio | Factor | Suerte | Pesos/op (0.01 lote) |
|---|---|---|---|---|---|---|---|
| Todas las entradas | 18336 | 57.8 | 48.5% | -0.186 | 0.68 | 100% | -4.9 |
| Top 10% del modelo | 1960 | 6.2 | 49.2% | -0.174 | 0.7 | 100% | -4.3 | 
| Top 5% del modelo | 955 | 3.0 | 48.9% | -0.169 | 0.71 | 100% | -3.1 | 
| Top 1% del modelo | 180 | 0.6 | 43.3% | -0.277 | 0.56 | 100% | -5.8 | 
| Top 0.5% del modelo | 104 | 0.3 | 47.1% | -0.198 | 0.66 | 98% | -5.5 | 
| Top 0.2% del modelo | 31 | 0.1 | 38.7% | -0.407 | 0.41 | 99% | -10.9 | 

Mejor patrón del árbol: en entrenamiento 512 ops, acierto 55.7%, R +0.014; **en 2024: 314 ops, acierto 45.9%, R -0.178, factor 0.69**.

```
|--- atr_rel <= 13.70
|   |--- tend_4h <= 0.00
|   |   |--- dist_e50 <= -0.80
|   |   |   |--- value: [-0.16]
|   |   |--- dist_e50 >  -0.80
|   |   |   |--- value: [-0.25]
|   |--- tend_4h >  0.00
|   |   |--- dist_min_ayer <= 7.75
|   |   |   |--- value: [-0.13]
|   |   |--- dist_min_ayer >  7.75
|   |   |   |--- value: [-0.24]
|--- atr_rel >  13.70
|   |--- k_alineado <= 86.45
|   |   |--- dist_max_ayer <= -3.11
|   |   |   |--- value: [0.01]
|   |   |--- dist_max_ayer >  -3.11
|   |   |   |--- value: [-0.10]
|   |--- k_alineado >  86.45
|   |   |--- value: [-0.22]

```

## 30min · stop 1 ATR · objetivo 1.5 ATR

| Grupo (en 2024) | Operaciones | Por día | Acierto | R promedio | Factor | Suerte | Pesos/op (0.01 lote) |
|---|---|---|---|---|---|---|---|
| Todas las entradas | 18336 | 57.8 | 39.6% | -0.183 | 0.73 | 100% | -4.8 |
| Top 10% del modelo | 1889 | 6.0 | 41.8% | -0.125 | 0.8 | 100% | -3.9 | 
| Top 5% del modelo | 947 | 3.0 | 45.5% | -0.039 | 0.93 | 84% | -0.2 | 
| Top 1% del modelo | 242 | 0.8 | 44.2% | -0.059 | 0.9 | 79% | -1.4 | 
| Top 0.5% del modelo | 129 | 0.4 | 45.7% | -0.021 | 0.96 | 57% | -5.0 | 
| Top 0.2% del modelo | 55 | 0.2 | 45.5% | -0.052 | 0.91 | 63% | -10.9 | 

Mejor patrón del árbol: en entrenamiento 5779 ops, acierto 42.2%, R -0.065; **en 2024: 2250 ops, acierto 40.8%, R -0.085, factor 0.86**.

```
|--- atr_rel <= 13.55
|   |--- tend_4h <= 0.00
|   |   |--- atr_rel <= 8.59
|   |   |   |--- value: [-0.29]
|   |   |--- atr_rel >  8.59
|   |   |   |--- value: [-0.18]
|   |--- tend_4h >  0.00
|   |   |--- dist_min_ayer <= 9.09
|   |   |   |--- value: [-0.12]
|   |   |--- dist_min_ayer >  9.09
|   |   |   |--- value: [-0.31]
|--- atr_rel >  13.55
|   |--- k_alineado <= 85.10
|   |   |--- par_id <= 3.50
|   |   |   |--- value: [-0.07]
|   |   |--- par_id >  3.50
|   |   |   |--- value: [-0.14]
|   |--- k_alineado >  85.10
|   |   |--- atr_pct <= 0.69
|   |   |   |--- value: [-0.29]
|   |   |--- atr_pct >  0.69
|   |   |   |--- value: [-0.15]

```

## 1h · stop 1 ATR · objetivo 1 ATR

| Grupo (en 2024) | Operaciones | Por día | Acierto | R promedio | Factor | Suerte | Pesos/op (0.01 lote) |
|---|---|---|---|---|---|---|---|
| Todas las entradas | 9098 | 28.7 | 48.6% | -0.135 | 0.76 | 100% | -5.2 |
| Top 10% del modelo | 913 | 2.9 | 47.4% | -0.162 | 0.72 | 100% | -7.9 | 
| Top 5% del modelo | 432 | 1.4 | 44.7% | -0.214 | 0.65 | 100% | -13.1 | 
| Top 1% del modelo | 99 | 0.3 | 36.4% | -0.39 | 0.45 | 100% | -23.0 | 
| Top 0.5% del modelo | 79 | 0.2 | 40.5% | -0.301 | 0.54 | 100% | -19.1 | 
| Top 0.2% del modelo | 34 | 0.1 | 38.2% | -0.344 | 0.5 | 97% | -17.9 | 

Mejor patrón del árbol: en entrenamiento 530 ops, acierto 62.8%, R +0.175; **en 2024: 464 ops, acierto 44.0%, R -0.226, factor 0.64**.

```
|--- rsi_alineado <= 36.73
|   |--- adx <= 31.97
|   |   |--- rsi_alineado <= 31.38
|   |   |   |--- value: [-0.20]
|   |   |--- rsi_alineado >  31.38
|   |   |   |--- value: [-0.03]
|   |--- adx >  31.97
|   |   |--- adx <= 44.13
|   |   |   |--- value: [0.17]
|   |   |--- adx >  44.13
|   |   |   |--- value: [-0.10]
|--- rsi_alineado >  36.73
|   |--- atr_pct <= 0.73
|   |   |--- k <= 19.81
|   |   |   |--- value: [-0.02]
|   |   |--- k >  19.81
|   |   |   |--- value: [-0.15]
|   |--- atr_pct >  0.73
|   |   |--- pend_e50 <= 0.66
|   |   |   |--- value: [-0.08]
|   |   |--- pend_e50 >  0.66
|   |   |   |--- value: [0.05]

```

## 1h · stop 1 ATR · objetivo 1.5 ATR

| Grupo (en 2024) | Operaciones | Por día | Acierto | R promedio | Factor | Suerte | Pesos/op (0.01 lote) |
|---|---|---|---|---|---|---|---|
| Todas las entradas | 9098 | 28.7 | 39.7% | -0.124 | 0.81 | 100% | -4.5 |
| Top 10% del modelo | 988 | 3.1 | 39.3% | -0.147 | 0.78 | 100% | -7.6 | 
| Top 5% del modelo | 555 | 1.7 | 36.4% | -0.203 | 0.7 | 100% | -14.0 | 
| Top 1% del modelo | 155 | 0.5 | 41.9% | -0.039 | 0.94 | 66% | -5.1 | 
| Top 0.5% del modelo | 73 | 0.2 | 31.5% | -0.269 | 0.62 | 97% | -38.1 | 
| Top 0.2% del modelo | 43 | 0.1 | 32.6% | -0.247 | 0.65 | 92% | -44.7 | 

Mejor patrón del árbol: en entrenamiento 482 ops, acierto 51.2%, R +0.188; **en 2024: 434 ops, acierto 37.1%, R -0.192, factor 0.72**.

```
|--- pend_e50 <= -0.57
|   |--- atr_pct <= 0.71
|   |   |--- cuerpo_rango <= 0.51
|   |   |   |--- value: [0.19]
|   |   |--- cuerpo_rango >  0.51
|   |   |   |--- value: [-0.02]
|   |--- atr_pct >  0.71
|   |   |--- rsi_alineado <= 31.58
|   |   |   |--- value: [-0.19]
|   |   |--- rsi_alineado >  31.58
|   |   |   |--- value: [0.02]
|--- pend_e50 >  -0.57
|   |--- atr_pct <= 0.73
|   |   |--- pend_e50 <= 0.65
|   |   |   |--- value: [-0.12]
|   |   |--- pend_e50 >  0.65
|   |   |   |--- value: [-0.35]
|   |--- atr_pct >  0.73
|   |   |--- bb_pos <= 0.48
|   |   |   |--- value: [0.03]
|   |   |--- bb_pos >  0.48
|   |   |   |--- value: [-0.10]

```

## todas · stop 1 ATR · objetivo 1 ATR

| Grupo (en 2024) | Operaciones | Por día | Acierto | R promedio | Factor | Suerte | Pesos/op (0.01 lote) |
|---|---|---|---|---|---|---|---|
| Todas las entradas | 64314 | 202.8 | 48.7% | -0.218 | 0.64 | 100% | -4.6 |
| Top 10% del modelo | 6314 | 19.9 | 50.8% | -0.164 | 0.71 | 100% | -3.5 | 
| Top 5% del modelo | 3132 | 9.9 | 50.7% | -0.168 | 0.71 | 100% | -3.8 | 
| Top 1% del modelo | 590 | 1.9 | 51.0% | -0.138 | 0.75 | 100% | -4.1 | 
| Top 0.5% del modelo | 297 | 0.9 | 51.2% | -0.123 | 0.78 | 98% | -5.5 | 
| Top 0.2% del modelo | 145 | 0.5 | 49.7% | -0.148 | 0.74 | 96% | -9.3 | 

Mejor patrón del árbol: en entrenamiento 7954 ops, acierto 50.3%, R -0.061; **en 2024: 2981 ops, acierto 50.2%, R -0.057, factor 0.89**.

```
|--- atr_rel <= 9.52
|   |--- atr_rel <= 5.73
|   |   |--- atr_rel <= 4.30
|   |   |   |--- value: [-0.45]
|   |   |--- atr_rel >  4.30
|   |   |   |--- value: [-0.32]
|   |--- atr_rel >  5.73
|   |   |--- par_id <= 3.50
|   |   |   |--- value: [-0.22]
|   |   |--- par_id >  3.50
|   |   |   |--- value: [-0.35]
|--- atr_rel >  9.52
|   |--- par_id <= 3.50
|   |   |--- atr_rel <= 17.49
|   |   |   |--- value: [-0.13]
|   |   |--- atr_rel >  17.49
|   |   |   |--- value: [-0.06]
|   |--- par_id >  3.50
|   |   |--- atr_rel <= 14.55
|   |   |   |--- value: [-0.25]
|   |   |--- atr_rel >  14.55
|   |   |   |--- value: [-0.13]

```

## todas · stop 1 ATR · objetivo 1.5 ATR

| Grupo (en 2024) | Operaciones | Por día | Acierto | R promedio | Factor | Suerte | Pesos/op (0.01 lote) |
|---|---|---|---|---|---|---|---|
| Todas las entradas | 64314 | 202.8 | 39.7% | -0.215 | 0.69 | 100% | -4.4 |
| Top 10% del modelo | 6603 | 20.8 | 43.5% | -0.106 | 0.83 | 100% | -1.2 | 
| Top 5% del modelo | 3425 | 10.8 | 44.3% | -0.089 | 0.86 | 100% | +0.3 | 
| Top 1% del modelo | 577 | 1.8 | 46.4% | -0.026 | 0.96 | 69% | -1.0 | 
| Top 0.5% del modelo | 276 | 0.9 | 47.8% | +0.019 | 1.03 | 39% | -5.5 | 
| Top 0.2% del modelo | 129 | 0.4 | 49.6% | +0.082 | 1.15 | 21% | -2.9 | 

Mejor patrón del árbol: en entrenamiento 8460 ops, acierto 42.0%, R -0.048; **en 2024: 3166 ops, acierto 41.6%, R -0.045, factor 0.93**.

```
|--- atr_rel <= 8.55
|   |--- atr_rel <= 4.34
|   |   |--- value: [-0.44]
|   |--- atr_rel >  4.34
|   |   |--- atr_rel <= 6.05
|   |   |   |--- value: [-0.30]
|   |   |--- atr_rel >  6.05
|   |   |   |--- value: [-0.23]
|--- atr_rel >  8.55
|   |--- atr_rel <= 17.18
|   |   |--- par_id <= 3.50
|   |   |   |--- value: [-0.13]
|   |   |--- par_id >  3.50
|   |   |   |--- value: [-0.23]
|   |--- atr_rel >  17.18
|   |   |--- par_id <= 3.50
|   |   |   |--- value: [-0.05]
|   |   |--- par_id >  3.50
|   |   |   |--- value: [-0.11]

```

## Conclusión
**No apareció un patrón que gane en datos nuevos.** El modelo puede subir un poco el acierto, pero el grupo selecto no supera los costos en 2024.
