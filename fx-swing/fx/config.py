"""Configuración general del sistema."""

# Pares a vigilar: nombre legible -> símbolo en Yahoo Finance
PAIRS = {
    "EUR/USD": "EURUSD=X",
    "GBP/USD": "GBPUSD=X",
    "USD/JPY": "USDJPY=X",
    "AUD/USD": "AUDUSD=X",
    "USD/MXN": "USDMXN=X",
}

# Temporalidad de la estrategia (swing): velas de 4 horas construidas desde velas de 1 hora
BASE_INTERVAL = "1h"
HISTORY_PERIOD = "730d"      # máximo que Yahoo da en 1h (~2 años)
TIMEFRAME = "4h"

# Parámetros de la estrategia
EMA_FAST = 50
EMA_SLOW = 200
RSI_LEN = 14
RSI_LONG_TRIGGER = 40        # en tendencia alcista: RSI cruza hacia arriba de 40 (fin del retroceso)
RSI_SHORT_TRIGGER = 60       # en tendencia bajista: RSI cruza hacia abajo de 60
ATR_LEN = 14
SL_ATR = 1.5                 # stop loss = 1.5 x ATR
TP_ATR = 3.0                 # take profit = 3 x ATR  (relación riesgo:beneficio 1:2)
MAX_BARS_IN_TRADE = 30       # cierre por tiempo (30 velas de 4h ≈ 5 días)

# Costo aproximado por operación (spread), en múltiplos de ATR, para no inflar resultados
COST_ATR = 0.05
