"""Turtle Soup clásica (Connors y Raschke, "Street Smarts") en reglas exactas.

Compra (venta al revés), evaluada al cierre de cada vela:
1. El mínimo de la vela rompe el mínimo de las últimas N velas (barrido de liquidez).
2. Ese mínimo anterior se hizo hace al menos 4 velas (no es un nivel recién formado).
3. La vela CIERRA otra vez dentro del rango, arriba del mínimo anterior (rechazo del nivel).
4. Opcional (confirm): la vela cierra alcista, arriba de su apertura.
Entrada: apertura de la vela siguiente. Stop: detrás del extremo del barrido (+0.1 ATR).
Objetivo: tp_r veces lo arriesgado. Cierre por tiempo: max_bars velas.
"""
import numpy as np
import pandas as pd

from .strategy import atr

DEFAULT = {"timeframe": "4h", "lookback": 20, "min_age": 4, "confirm": False, "tp_r": 2.0, "max_bars": 10,
           "atr_len": 14, "buffer_atr": 0.1, "min_risk_atr": 0.5,
           "trend": False, "ema_fast": 50, "ema_slow": 200}


def add_signals(df: pd.DataFrame, p: dict | None = None) -> pd.DataFrame:
    p = {**DEFAULT, **(p or {})}
    df = df.copy()
    n, age = p["lookback"], p["min_age"]
    df["atr"] = atr(df, p["atr_len"])
    lo_prev = df["Low"].rolling(n).min().shift()
    hi_prev = df["High"].rolling(n).max().shift()
    # posición (velas atrás) del mínimo / máximo anterior dentro de la ventana
    lo_age = n - df["Low"].rolling(n).apply(np.argmin, raw=True).shift()
    hi_age = n - df["High"].rolling(n).apply(np.argmax, raw=True).shift()

    long_sig = (df["Low"] < lo_prev) & (df["Close"] > lo_prev) & (lo_age >= age)
    short_sig = (df["High"] > hi_prev) & (df["Close"] < hi_prev) & (hi_age >= age)
    if p["confirm"]:
        long_sig &= df["Close"] > df["Open"]
        short_sig &= df["Close"] < df["Open"]
    if p["trend"]:  # solo a favor de la tendencia: el barrido funciona como retroceso
        ef = df["Close"].ewm(span=p["ema_fast"], adjust=False).mean()
        es = df["Close"].ewm(span=p["ema_slow"], adjust=False).mean()
        long_sig &= ef > es
        short_sig &= ef < es

    df["signal"] = 0
    df.loc[long_sig, "signal"] = 1
    df.loc[short_sig, "signal"] = -1
    df.loc[long_sig & short_sig, "signal"] = 0
    buf = p["buffer_atr"] * df["atr"]
    df["sweep_sl"] = np.where(df["signal"] == 1, df["Low"] - buf, np.where(df["signal"] == -1, df["High"] + buf, np.nan))
    df["nivel"] = np.where(df["signal"] == 1, lo_prev, np.where(df["signal"] == -1, hi_prev, np.nan))
    warm = max(n + 1, p["atr_len"] * 3, p["ema_slow"] if p["trend"] else 0)
    df.iloc[:warm, df.columns.get_loc("signal")] = 0
    return df


def levels(direction: int, entry: float, sweep_sl: float, atr_value: float, p: dict | None = None) -> dict | None:
    """Stop detrás del barrido (mínimo 0.5 ATR de distancia) y objetivo a tp_r x riesgo."""
    p = {**DEFAULT, **(p or {})}
    risk = max((entry - sweep_sl) * direction, p["min_risk_atr"] * atr_value)
    if not np.isfinite(risk) or risk <= 0:
        return None
    return {"entry": entry, "sl": entry - direction * risk, "tp": entry + direction * p["tp_r"] * risk}


def backtest(df: pd.DataFrame, p: dict | None = None, spread: float = 0.0, swap_per_day: float = 0.0,
             include_open: bool = False) -> pd.DataFrame:
    """Mismos supuestos conservadores que la estrategia swing (stop y objetivo en la misma vela = pérdida)."""
    p = {**DEFAULT, **(p or {})}
    o, h, l, c = (df[k].to_numpy() for k in ("Open", "High", "Low", "Close"))
    sig, ssl, a = df["signal"].to_numpy(), df["sweep_sl"].to_numpy(), df["atr"].to_numpy()
    idx, n = df.index, len(df)
    trades, i = [], 0
    while i < n - 1:
        d = sig[i]
        if d == 0 or not np.isfinite(a[i]):
            i += 1
            continue
        e = i + 1
        lv = levels(d, o[e], ssl[i], a[i], p)
        if lv is None:
            i += 1
            continue
        risk = abs(lv["entry"] - lv["sl"])
        exit_price, reason = None, None
        last = min(n - 1, e + p["max_bars"] - 1)
        for j in range(e, last + 1):
            if (l[j] <= lv["sl"]) if d == 1 else (h[j] >= lv["sl"]):
                exit_price, reason = lv["sl"], "Stop"
                break
            if (h[j] >= lv["tp"]) if d == 1 else (l[j] <= lv["tp"]):
                exit_price, reason = lv["tp"], "Objetivo"
                break
        if exit_price is None:
            if last == e + p["max_bars"] - 1:
                exit_price, reason = c[last], "Tiempo"
            else:
                if include_open:
                    trades.append({"entrada_fecha": idx[e], "salida_fecha": None, "direccion": "Compra" if d == 1 else "Venta",
                                   "entrada": lv["entry"], "stop": lv["sl"], "objetivo": lv["tp"], "salida": None,
                                   "motivo": "Abierta", "R": np.nan})
                break
        nights = (idx[j] - idx[e]).total_seconds() / 86400
        r = (exit_price - lv["entry"]) * d / risk - spread / risk - swap_per_day * nights / risk
        trades.append({"entrada_fecha": idx[e], "salida_fecha": idx[j], "direccion": "Compra" if d == 1 else "Venta",
                       "entrada": lv["entry"], "stop": lv["sl"], "objetivo": lv["tp"], "salida": exit_price,
                       "motivo": reason, "R": r})
        i = j + 1
    return pd.DataFrame(trades)


def latest_signal(df: pd.DataFrame, p: dict | None = None) -> dict:
    """Última vela cerrada (df con add_signals). Niveles calculados con el cierre como entrada estimada."""
    last = df.iloc[-1]
    info = {"time": df.index[-1].isoformat(), "close": float(last["Close"]), "atr": float(last["atr"]),
            "signal": int(last["signal"])}
    if info["signal"] != 0:
        lv = levels(info["signal"], info["close"], float(last["sweep_sl"]), info["atr"], p)
        if lv is None:
            info["signal"] = 0
        else:
            info.update(lv)
            info["nivel"] = float(last["nivel"])
    return info


def open_trade(df: pd.DataFrame, p: dict | None = None, spread: float = 0.0) -> dict | None:
    t = backtest(df, p, spread=spread, include_open=True)
    if not t.empty and t.iloc[-1]["motivo"] == "Abierta":
        return t.iloc[-1].to_dict()
    return None
