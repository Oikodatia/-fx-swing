# Validación estadística

Estrategia activa: `{"timeframe": "4h", "family": "breakout", "ema_fast": 50, "ema_slow": 200, "rsi_len": 14, "rsi_long": 40, "rsi_short": 60, "donchian": 55, "atr_len": 14, "sl_atr": 1.5, "tp_r": 2.0, "max_bars": 30}`

Operaciones en el historial: 324 | {"n": 324, "acierto": 45.7, "pf": 1.4, "R_prom": 0.232, "R_total": 75.3}

## 1-2. Significancia y Monte Carlo (riesgo 1% por operación)

```
{
  "p_value": 0.0016,
  "ic95_R_prom": [
    0.076,
    0.393
  ],
  "dd_mediana_R": -13.0,
  "dd_peor5pct_R": -20.9,
  "racha_mediana": 8,
  "racha_peor5pct": 12,
  "año_rend_mediana_pct": 43.4,
  "año_rend_peor5pct_pct": 6.0,
  "año_prob_perdida_pct": 2.7
}
```

## 3. Walk-forward (elegir con el pasado, probar en el futuro)

| ventana_prueba | elegida_con_pasado | pf_pasado | pf_futuro | R_futuro | pf_estrategia_activa | R_estrategia_activa |
|---|---|---|---|---|---|---|
| 2025-05-24 a 2025-10-10 | breakout 55, stop 1.0, 1:3 | 1.46 | 1.16 | 6.5 | 1.08 | 2.7 |
| 2025-10-10 a 2026-02-26 | breakout 55, stop 1.0, 1:3 | 1.38 | 1.75 | 24.3 | 1.73 | 17.1 |
| 2026-02-26 a 2026-07-15 | breakout 55, stop 1.0, 1:3 | 1.44 | 0.94 | -2.1 | 1.31 | 7.0 |
| 2026-07-15 a 2026-12-01 | breakout 55, stop 1.0, 1:3 | 1.36 | 1.09 | 3.8 | 1.72 | 17.8 |

```
{
  "R_total_proceso": 32.5,
  "R_total_estrategia_activa": 44.6,
  "ventanas_positivas_activa": 4,
  "ventanas": 4
}
```

## 4. Filtro de machine learning (meta-etiquetado, walk-forward)

Regla fijada antes: se activa solo si fuera de muestra mejora el factor de beneficio en >= 0.15, mejora el R promedio y conserva >= 40% de las señales.

| bloque | señales | pasan_filtro | pf_sin_filtro | pf_con_filtro |
|---|---|---|---|---|
| 2.0 | 54.0 | 27.0 | 1.43 | 0.91 |
| 3.0 | 54.0 | 22.0 | 1.3 | 1.63 |
| 4.0 | 54.0 | 27.0 | 1.49 | 1.98 |
| 5.0 | 54.0 | 26.0 | 1.79 | 1.59 |

```
{
  "sin_filtro": {
    "n": 216,
    "acierto": 47.2,
    "pf": 1.5,
    "R_prom": 0.279,
    "R_total": 60.3
  },
  "con_filtro": {
    "n": 102,
    "acierto": 47.1,
    "pf": 1.46,
    "R_prom": 0.262,
    "R_total": 26.7
  },
  "aprobado": false
}
```

**Decisión: NO APROBADO — el filtro se queda fuera**
