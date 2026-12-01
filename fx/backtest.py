"""Prueba histórica de la estrategia.

Supuestos conservadores:
- Se entra a la apertura de la vela siguiente a la señal.
- Si en una misma vela se tocan stop y objetivo, se cuenta como pérdida.
- Se descuenta el spread del broker en cada operación.
- Resultados en "R": 1R = lo que arriesgas por operación.
"""
import numpy as np
import pandas as pd

from . import config
from .strategy import trade_levels


def costs(pair: str) -> dict:
    """Costos realistas del par: spread + deslizamiento y swap por noche."""
    return {
        "spread": config.SPREAD.get(pair, 0.0) * (1 + config.SLIPPAGE_FACTOR),
        "swap_per_day": config.SWAP_PER_DAY.get(pair, 0.0),
    }


def run_backtest(df: pd.DataFrame, p: dict | None = None, spread: float = 0.0, include_open: bool = False,
                 swap_per_day: float = 0.0) -> pd.DataFrame:
    """df con indicadores (add_indicators). Devuelve una fila por operación.

    Costos: spread (+deslizamiento) en cada operación y swap por cada noche abierta.
    include_open=True agrega la operación que sigue abierta al final de los datos (motivo "Abierta").
    """
    p = {**config.STRATEGY, **(p or {})}
    o, h, l, c = (df[k].to_numpy() for k in ("Open", "High", "Low", "Close"))
    sig, atr_arr = df["signal"].to_numpy(), df["atr"].to_numpy()
    idx = df.index
    trades = []
    i, n = 0, len(df)

    while i < n - 1:
        d = sig[i]
        if d == 0 or not np.isfinite(atr_arr[i]) or atr_arr[i] <= 0:
            i += 1
            continue
        e = i + 1
        lv = trade_levels(d, o[e], atr_arr[i], p)
        risk = abs(lv["entry"] - lv["sl"])
        exit_price, reason, j = None, None, e
        last = min(n - 1, e + p["max_bars"] - 1)
        for j in range(e, last + 1):
            hit_sl = l[j] <= lv["sl"] if d == 1 else h[j] >= lv["sl"]
            hit_tp = h[j] >= lv["tp"] if d == 1 else l[j] <= lv["tp"]
            if hit_sl:
                exit_price, reason = lv["sl"], "Stop"
                break
            if hit_tp:
                exit_price, reason = lv["tp"], "Objetivo"
                break
        if exit_price is None:
            if last == e + p["max_bars"] - 1:
                exit_price, reason = c[last], "Tiempo"
            else:  # operación aún abierta al final de los datos
                if include_open:
                    trades.append({"entrada_fecha": idx[e], "salida_fecha": None, "direccion": "Compra" if d == 1 else "Venta",
                                   "entrada": lv["entry"], "stop": lv["sl"], "objetivo": lv["tp"], "salida": None,
                                   "motivo": "Abierta", "R": np.nan})
                break
        nights = (idx[j] - idx[e]).total_seconds() / 86400
        r = (exit_price - lv["entry"]) * d / risk - spread / risk - swap_per_day * nights / risk
        trades.append(
            {
                "entrada_fecha": idx[e],
                "salida_fecha": idx[j],
                "direccion": "Compra" if d == 1 else "Venta",
                "entrada": lv["entry"],
                "stop": lv["sl"],
                "objetivo": lv["tp"],
                "salida": exit_price,
                "motivo": reason,
                "R": r,
            }
        )
        i = j + 1
    return pd.DataFrame(trades)


def open_trade(df: pd.DataFrame, p: dict | None = None) -> dict | None:
    """Operación que seguiría abierta en la última vela (o None)."""
    t = run_backtest(df, p, include_open=True)
    if not t.empty and t.iloc[-1]["motivo"] == "Abierta":
        return t.iloc[-1].to_dict()
    return None


def stats(trades: pd.DataFrame, risk_pct: float = 1.0) -> dict:
    """Resumen entendible de los resultados."""
    if trades.empty:
        return {"operaciones": 0}
    r = trades["R"]
    wins, losses = r[r > 0], r[r <= 0]
    cum = r.cumsum()
    dd = (cum - cum.cummax()).min()
    streak = max_streak = 0
    for x in r:
        streak = streak + 1 if x <= 0 else 0
        max_streak = max(max_streak, streak)
    equity = (1 + r * risk_pct / 100).cumprod()
    return {
        "operaciones": int(len(r)),
        "acierto_pct": round(100 * len(wins) / len(r), 1),
        "R_promedio": round(float(r.mean()), 3),
        "R_total": round(float(r.sum()), 2),
        "factor_beneficio": round(float(wins.sum() / abs(losses.sum())), 2) if losses.sum() != 0 else None,
        "peor_caida_R": round(float(dd), 2),
        "peor_racha_perdedora": int(max_streak),
        "rendimiento_pct": round(float(100 * (equity.iloc[-1] - 1)), 1),
        "riesgo_por_operacion_pct": risk_pct,
    }
