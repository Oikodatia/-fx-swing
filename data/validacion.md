# Validación estadística

Estrategia activa: `{"timeframe": "4h", "family": "breakout", "ema_fast": 50, "ema_slow": 200, "rsi_len": 14, "rsi_long": 40, "rsi_short": 60, "donchian": 55, "atr_len": 14, "sl_atr": 1.5, "tp_r": 2.0, "max_bars": 30}`

Operaciones en el historial: 324 | {"n": 324, "acierto": 45.7, "pf": 1.5, "R_prom": 0.281, "R_total": 91.1}

## 1-2. Significancia y Monte Carlo (riesgo 1% por operación)

```
{
  "p_value": 0.0002,
  "ic95_R_prom": [
    0.123,
    0.441
  ],
  "dd_mediana_R": -11.7,
  "dd_peor5pct_R": -18.8,
  "racha_mediana": 8,
  "racha_peor5pct": 12,
  "año_rend_mediana_pct": 55.1,
  "año_rend_peor5pct_pct": 14.5,
  "año_prob_perdida_pct": 1.0
}
```

## 3. Walk-forward (elegir con el pasado, probar en el futuro)

| ventana_prueba | elegida_con_pasado | pf_pasado | pf_futuro | R_futuro | pf_estrategia_activa | R_estrategia_activa |
|---|---|---|---|---|---|---|
| 2025-05-24 a 2025-10-09 | breakout 55, stop 1.0, 1:3 | 1.56 | 1.23 | 9.0 | 1.14 | 4.5 |
| 2025-10-09 a 2026-02-25 | breakout 55, stop 1.0, 1:3 | 1.47 | 1.87 | 27.0 | 1.84 | 19.1 |
| 2026-02-25 a 2026-07-14 | breakout 55, stop 1.0, 1:3 | 1.54 | 1.02 | 0.6 | 1.42 | 9.0 |
| 2026-07-14 a 2026-11-30 | breakout 55, stop 1.0, 1:3 | 1.46 | 1.19 | 7.7 | 1.87 | 20.8 |

```
{
  "R_total_proceso": 44.3,
  "R_total_estrategia_activa": 53.4,
  "ventanas_positivas_activa": 4,
  "ventanas": 4
}
```

## 4. Filtro de machine learning (meta-etiquetado, walk-forward)

Regla fijada antes: se activa solo si fuera de muestra mejora el factor de beneficio en >= 0.15, mejora el R promedio y conserva >= 40% de las señales.

| bloque | señales | pasan_filtro | pf_sin_filtro | pf_con_filtro |
|---|---|---|---|---|
| 2.0 | 54.0 | 26.0 | 1.5 | 0.71 |
| 3.0 | 54.0 | 23.0 | 1.38 | 1.59 |
| 4.0 | 54.0 | 28.0 | 1.61 | 2.3 |
| 5.0 | 54.0 | 25.0 | 1.95 | 1.86 |

```
{
  "sin_filtro": {
    "n": 216,
    "acierto": 47.2,
    "pf": 1.6,
    "R_prom": 0.326,
    "R_total": 70.3
  },
  "con_filtro": {
    "n": 102,
    "acierto": 46.1,
    "pf": 1.5,
    "R_prom": 0.28,
    "R_total": 28.5
  },
  "aprobado": false
}
```

**Decisión: NO APROBADO — el filtro se queda fuera**
