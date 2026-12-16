# Manejo de la operación abierta: ¿qué mejora el resultado? (fuera de muestra 2020–2024)

Parámetros elegidos con 2012–2019; la tabla muestra 2020–2024 sin haberlos visto. Con spread y swap. Pasa una regla si mejora el R promedio frente a stop y objetivo fijos (prueba pareada p < 5%) y mejora en al menos 3 de 5 años.

## Swing 4h (836 operaciones de prueba; 1527 para elegir)

| Regla | Parámetro | Ops | Acierto | R prom | R total | Factor | Peor caída | Mejora vs fijo | Suerte | Años mejor | ¿Pasa? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Stop que sigue al precio, sin objetivo | desde +1.0R, a 1.5R del máximo | 836 | 35.5% | +0.049 | +41.3 | 1.09 | -40.1 | +0.079R | 2% | 4/6 | ✅ |
| Stop que sigue al precio | desde +1.0R, a 0.75R del máximo | 836 | 51.9% | -0.016 | -13.0 | 0.97 | -31.2 | +0.014R | 32% | 3/6 | ❌ |
| Stop y objetivo fijos (actual) |  | 836 | 36.0% | -0.029 | -24.6 | 0.96 | -56.8 | +0.000R | 100% | 0/6 | – |
| Mover stop a la entrada | al ir +1.0R | 836 | 27.3% | -0.029 | -23.9 | 0.95 | -44.9 | +0.001R | 48% | 3/6 | ❌ |
| Cerrar mitad y stop a la entrada | en +1.0R | 836 | 51.9% | -0.029 | -24.0 | 0.95 | -40.9 | +0.001R | 49% | 2/6 | ❌ |
| Salir si la tendencia se voltea |  | 836 | 33.4% | -0.039 | -32.3 | 0.94 | -52.5 | -0.009R | 71% | 2/6 | ❌ |
| Salir si no avanza a tiempo | a 50% del tiempo si va < 0.0R | 836 | 34.1% | -0.044 | -36.8 | 0.94 | -60.4 | -0.014R | 94% | 2/6 | ❌ |
| Modelo: ¿seguir o cerrar? | margen 0.25R | 836 | 37.6% | -0.080 | -66.5 | 0.82 | -77.1 | -0.050R | 93% | 2/6 | ❌ |

## Intradía 🎯 15m (EUR/GBP, USD/JPY, USD/CHF) (14094 operaciones de prueba; 21906 para elegir)

| Regla | Parámetro | Ops | Acierto | R prom | R total | Factor | Peor caída | Mejora vs fijo | Suerte | Años mejor | ¿Pasa? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Modelo: ¿seguir o cerrar? | margen 0.1R | 14094 | 33.4% | -0.349 | -4919.5 | 0.35 | -4922.1 | +0.058R | 0% | 6/6 | ✅ |
| Stop que sigue al precio | desde +0.5R, a 0.5R del máximo | 14094 | 35.3% | -0.378 | -5324.9 | 0.33 | -5327.3 | +0.029R | 0% | 5/6 | ✅ |
| Stop que sigue al precio, sin objetivo | desde +1.0R, a 0.75R del máximo | 14094 | 40.6% | -0.380 | -5354.7 | 0.47 | -5357.8 | +0.027R | 0% | 6/6 | ✅ |
| Cerrar mitad y stop a la entrada | en +0.5R | 14094 | 38.0% | -0.380 | -5355.4 | 0.3 | -5356.8 | +0.027R | 0% | 5/6 | ✅ |
| Mover stop a la entrada | al ir +0.5R | 14094 | 29.0% | -0.397 | -5598.0 | 0.36 | -5600.3 | +0.010R | 3% | 4/6 | ✅ |
| Salir si no avanza a tiempo | a 33% del tiempo si va < 0.25R | 14094 | 39.3% | -0.406 | -5728.5 | 0.43 | -5734.7 | +0.000R | 46% | 4/6 | ❌ |
| Stop y objetivo fijos (actual) |  | 14094 | 44.0% | -0.407 | -5733.2 | 0.45 | -5739.6 | +0.000R | 100% | 0/6 | – |
| Salir si la tendencia se voltea |  | 14094 | 38.2% | -0.410 | -5772.7 | 0.41 | -5777.9 | -0.003R | 77% | 4/6 | ❌ |

## Intradía 🎯 1h (EUR/JPY) (4698 operaciones de prueba; 7302 para elegir)

| Regla | Parámetro | Ops | Acierto | R prom | R total | Factor | Peor caída | Mejora vs fijo | Suerte | Años mejor | ¿Pasa? |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Modelo: ¿seguir o cerrar? | margen 0.25R | 4698 | 37.0% | -0.115 | -539.8 | 0.7 | -548.7 | +0.026R | 2% | 5/6 | ✅ |
| Stop que sigue al precio, sin objetivo | desde +1.0R, a 1.5R del máximo | 4698 | 33.3% | -0.127 | -596.5 | 0.8 | -612.3 | +0.014R | 15% | 5/6 | ❌ |
| Cerrar mitad y stop a la entrada | en +1.0R | 4698 | 48.8% | -0.134 | -627.6 | 0.77 | -638.7 | +0.008R | 15% | 3/6 | ❌ |
| Salir si no avanza a tiempo | a 33% del tiempo si va < 0.0R | 4698 | 36.4% | -0.137 | -644.6 | 0.78 | -656.7 | +0.004R | 21% | 4/6 | ❌ |
| Stop y objetivo fijos (actual) |  | 4698 | 39.4% | -0.141 | -664.1 | 0.79 | -678.2 | +0.000R | 100% | 0/6 | – |
| Stop que sigue al precio | desde +1.0R, a 0.5R del máximo | 4698 | 48.8% | -0.141 | -660.4 | 0.75 | -671.9 | +0.001R | 47% | 2/6 | ❌ |
| Mover stop a la entrada | al ir +0.5R | 4698 | 21.4% | -0.144 | -674.4 | 0.67 | -680.9 | -0.002R | 58% | 4/6 | ❌ |
| Salir si la tendencia se voltea |  | 4698 | 37.2% | -0.151 | -709.7 | 0.72 | -718.5 | -0.010R | 85% | 2/6 | ❌ |

## Conclusión

- **Swing 4h:** Stop que sigue al precio, sin objetivo (desde +1.0R, a 1.5R del máximo, +0.079R por operación)
- **Intradía 🎯 15m (EUR/GBP, USD/JPY, USD/CHF):** Modelo: ¿seguir o cerrar? (margen 0.1R, +0.058R por operación), Stop que sigue al precio (desde +0.5R, a 0.5R del máximo, +0.029R por operación), Stop que sigue al precio, sin objetivo (desde +1.0R, a 0.75R del máximo, +0.027R por operación), Cerrar mitad y stop a la entrada (en +0.5R, +0.027R por operación), Mover stop a la entrada (al ir +0.5R, +0.010R por operación)
- **Intradía 🎯 1h (EUR/JPY):** Modelo: ¿seguir o cerrar? (margen 0.25R, +0.026R por operación)
