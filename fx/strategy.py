"""Estrategia swing: seguir la tendencia y entrar al terminar un retroceso.

Reglas (velas de 4h, se evalúan al cierre de cada vela):
- Tendencia alcista: EMA50 > EMA200 y precio sobre la EMA200.
  COMPRA cuando el RSI(14) cruza hacia arriba de 40.
- Tendencia bajista: EMA50 < EMA200 y precio bajo la EMA200.
  VENTA cuando el RSI(14) cruza hacia abajo de 60.
- Stop loss a 1.5 ATR y objetivo a 3 ATR (riesgo:beneficio 1:2).
"""
import numpy as np
import pandas as pd

from . import config


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(s: pd.Series, n: int) -> pd.Series:
    delta = s.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(50)


def atr(df: pd.DataFrame, n: int) -> pd.Series:
    prev_close = df["Close"].shift()
    tr = pd.concat(
        [
            df["High"] - df["Low"],
            (df["High"] - prev_close).abs(),
            (df["Low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["ema_fast"] = ema(df["Close"], config.EMA_FAST)
    df["ema_slow"] = ema(df["Close"], config.EMA_SLOW)
    df["rsi"] = rsi(df["Close"], config.RSI_LEN)
    df["atr"] = atr(df, config.ATR_LEN)

    up = (df["ema_fast"] > df["ema_slow"]) & (df["Close"] > df["ema_slow"])
    down = (df["ema_fast"] < df["ema_slow"]) & (df["Close"] < df["ema_slow"])
    rsi_prev = df["rsi"].shift()
    long_sig = up & (rsi_prev < config.RSI_LONG_TRIGGER) & (df["rsi"] >= config.RSI_LONG_TRIGGER)
    short_sig = down & (rsi_prev > config.RSI_SHORT_TRIGGER) & (df["rsi"] <= config.RSI_SHORT_TRIGGER)

    df["signal"] = 0
    df.loc[long_sig, "signal"] = 1
    df.loc[short_sig, "signal"] = -1
    # No usar señales hasta que las medias tengan suficiente historia
    df.iloc[: config.EMA_SLOW, df.columns.get_loc("signal")] = 0
    df["trend"] = np.where(up, "Alcista", np.where(down, "Bajista", "Lateral"))
    return df


def trade_levels(direction: int, entry: float, atr_value: float) -> dict:
    """Precio de entrada, stop y objetivo para una señal."""
    sl = entry - direction * config.SL_ATR * atr_value
    tp = entry + direction * config.TP_ATR * atr_value
    return {"entry": entry, "sl": sl, "tp": tp}


def latest_signal(df: pd.DataFrame) -> dict:
    """Estado de la última vela cerrada (df ya debe traer indicadores)."""
    last = df.iloc[-1]
    info = {
        "time": df.index[-1].isoformat(),
        "close": float(last["Close"]),
        "trend": str(last["trend"]),
        "rsi": float(last["rsi"]),
        "atr": float(last["atr"]),
        "signal": int(last["signal"]),
    }
    if info["signal"] != 0:
        info.update(trade_levels(info["signal"], info["close"], info["atr"]))
    return info
