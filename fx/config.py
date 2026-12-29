"""Configuración general del sistema."""

# Pares a vigilar: nombre legible -> símbolo en Yahoo Finance
PAIRS = {
    "EUR/USD": "EURUSD=X",
    "XAU/USD": "GC=F",       # oro: Yahoo no da el spot gratis; se usa el futuro del oro (difiere unos dólares del spot)
    "USD/JPY": "USDJPY=X",
    "GBP/USD": "GBPUSD=X",
    "EUR/JPY": "EURJPY=X",
}

# Pares extra (setups intradía y operaciones por tu cuenta)
EXTRA_YF = {"EUR/GBP": "EURGBP=X", "USD/CHF": "CHF=X", "USD/CAD": "CAD=X", "AUD/USD": "AUDUSD=X",
            "GBP/JPY": "GBPJPY=X", "AUD/JPY": "AUDJPY=X", "NZD/USD": "NZDUSD=X"}

# Instrumentos de las señales en prueba (fx/observacion.py). Código de 6 letras, como los pares: así caben en los botones.
PRUEBA = {"NAS/USD": "Nasdaq 100", "BRN/USD": "Brent", "BTC/USD": "Bitcoin"}
EXTRA_YF.update({"NAS/USD": "NQ=F", "BRN/USD": "BZ=F", "BTC/USD": "BTC-USD"})
APROX = ("NAS/USD", "BRN/USD")   # Yahoo da el futuro, ~11 min tarde; FxPro cotiza el contado

# Tamaño de 1 lote estándar (unidades). El oro es distinto: 1 lote = 100 onzas. FxPro: Nasdaq 1 USD por punto, Brent 1000 barriles, 1 BTC.
CONTRACT_SIZE = {"XAU/USD": 100, "NAS/USD": 1, "BRN/USD": 1000, "BTC/USD": 1}
DEFAULT_CONTRACT_SIZE = 100_000

# Cuenta para calcular el lotaje en las alertas de Telegram (la app web deja cambiarlo)
ACCOUNT = {"capital": 1000.0, "risk_pct": 1.0}

# Spread típico de un broker minorista (en precio), se descuenta en cada operación
SPREAD = {"EUR/USD": 0.00012, "GBP/USD": 0.00018, "USD/JPY": 0.018, "XAU/USD": 0.40, "EUR/JPY": 0.020}

# Deslizamiento: el broker ejecuta un poco peor que el precio pedido (fracción extra del spread)
SLIPPAGE_FACTOR = 0.5

# Swap aproximado por noche (en precio), siempre como costo (conservador; varía por broker y dirección)
SWAP_PER_DAY = {"EUR/USD": 0.00008, "GBP/USD": 0.00008, "USD/JPY": 0.010, "XAU/USD": 0.30, "EUR/JPY": 0.012}

# Límite por correlación: todos los pares dependen del dólar.
# Comprar EUR/USD, GBP/USD u oro = apostar contra el USD; comprar USD/JPY = apostar a favor del USD.
USD_SIDE = {"EUR/USD": -1, "GBP/USD": -1, "XAU/USD": -1, "USD/JPY": 1, "EUR/JPY": 0}   # EUR/JPY no lleva dólar
MAX_SAME_USD_SIDE = 2   # máximo de operaciones abiertas apostando en la misma dirección del dólar

# Estrategia activa: elegida con optimize.py (ver data/optimizacion.md).
# 4h breakout 55 velas, stop 1.5 ATR, 1:2 -> factor beneficio 1.45 dentro de muestra y 1.65 fuera de muestra
STRATEGY = {
    "timeframe": "4h",       # 1h, 4h o 1d
    "family": "breakout",    # pullback: entra al terminar un retroceso | breakout: entra al romper máximos/mínimos
    "ema_fast": 50,
    "ema_slow": 200,
    "rsi_len": 14,
    "rsi_long": 40,          # pullback: compra cuando RSI cruza hacia arriba este nivel (en tendencia alcista)
    "rsi_short": 60,         # pullback: vende cuando RSI cruza hacia abajo este nivel (en tendencia bajista)
    "donchian": 55,          # breakout: velas para máximo/mínimo
    "atr_len": 14,
    "sl_atr": 1.5,           # stop = 1.5 x ATR
    "tp_r": 2.0,             # objetivo = 2 x lo arriesgado (riesgo:beneficio 1:2)
    "max_bars": 30,          # cierre por tiempo
}

# Cuánta historia descargar según la temporalidad
HISTORY = {"1h": ("1h", "730d"), "4h": ("1h", "730d"), "1d": ("1d", "10y")}
