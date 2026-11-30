"""Estrategias swing (se evalúan al cierre de cada vela).

Filtro de tendencia común: alcista si EMA rápida > EMA lenta y precio sobre la EMA lenta
(bajista al revés).

- pullback: en tendencia, entra cuando el RSI sale de un retroceso.
- breakout: en tendencia, entra cuando el precio rompe el máximo/mínimo de N velas.

Stop a `sl_atr` x ATR; objetivo a `tp_r` veces lo arriesgado.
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
        [df["High"] - df["Low"], (df["High"] - prev_close).abs(), (df["Low"] - prev_close).abs()], axis=1
    ).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def add_indicators(df: pd.DataFrame, p: dict | None = None) -> pd.DataFrame:
    p = {**config.STRATEGY, **(p or {})}
    df = df.copy()
    df["ema_fast"] = ema(df["Close"], p["ema_fast"])
    df["ema_slow"] = ema(df["Close"], p["ema_slow"])
    df["rsi"] = rsi(df["Close"], p["rsi_len"])
    df["atr"] = atr(df, p["atr_len"])

    up = (df["ema_fast"] > df["ema_slow"]) & (df["Close"] > df["ema_slow"])
    down = (df["ema_fast"] < df["ema_slow"]) & (df["Close"] < df["ema_slow"])

    if p["family"] == "breakout":
        hi = df["High"].rolling(p["donchian"]).max().shift()
        lo = df["Low"].rolling(p["donchian"]).min().shift()
        long_sig = up & (df["Close"] > hi)
        short_sig = down & (df["Close"] < lo)
    else:
        prev = df["rsi"].shift()
        long_sig = up & (prev < p["rsi_long"]) & (df["rsi"] >= p["rsi_long"])
        short_sig = down & (prev > p["rsi_short"]) & (df["rsi"] <= p["rsi_short"])

    df["signal"] = 0
    df.loc[long_sig, "signal"] = 1
    df.loc[short_sig, "signal"] = -1
    df.iloc[: p["ema_slow"], df.columns.get_loc("signal")] = 0  # esperar a que las medias tengan historia
    df["trend"] = np.where(up, "Alcista", np.where(down, "Bajista", "Lateral"))
    return df


def trade_levels(direction: int, entry: float, atr_value: float, p: dict | None = None) -> dict:
    p = {**config.STRATEGY, **(p or {})}
    risk = p["sl_atr"] * atr_value
    return {"entry": entry, "sl": entry - direction * risk, "tp": entry + direction * p["tp_r"] * risk}


def latest_signal(df: pd.DataFrame, p: dict | None = None) -> dict:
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
        info.update(trade_levels(info["signal"], info["close"], info["atr"], p))
    return info
