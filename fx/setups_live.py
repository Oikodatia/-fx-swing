"""Alertas de los setups de alta probabilidad (intradía).

Setups validados en data/setups.md (2016-2024, cada año probado sin verlo antes):
  EUR/GBP 15m objetivo 1 ATR (top 0.2%), USD/JPY 15m objetivo 1 ATR en Asia (top 0.2%),
  USD/CHF 15m objetivo 1.5 ATR en Asia (top 0.2%), EUR/JPY 1h objetivo 1.5 ATR (top 1%).
Stop 1 ATR; si no toca stop ni objetivo en 16 velas se cierra.
"""
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from .notify import publish_result, publish_signal

ROOT = Path(__file__).resolve().parent.parent
MODEL_FILE = ROOT / "data" / "models" / "setups.pkl"
STATE_FILE = ROOT / "data" / "setups_state.json"
LOG_FILE = ROOT / "data" / "setups_log.json"
ASIA = (18, 19, 20, 21, 22, 23, 0, 1, 2)  # hora del dato (Nueva York sin horario de verano)
SETUPS = [
    {"pair": "EUR/GBP", "yf": "EURGBP=X", "model": "15min_R1", "q": 0.998, "asia": False, "m": 1.0,
     "acierto": 74, "anios": "9/9", "spread": 1.8},
    {"pair": "USD/JPY", "yf": "JPY=X", "model": "15min_R1", "q": 0.998, "asia": True, "m": 1.0,
     "acierto": 70, "anios": "9/9", "spread": 1.8},
    {"pair": "USD/CHF", "yf": "CHF=X", "model": "15min_R15", "q": 0.998, "asia": True, "m": 1.5,
     "acierto": 66, "anios": "8/9", "spread": 2.0},
    {"pair": "EUR/JPY", "yf": "EURJPY=X", "model": "1h_R15", "q": 0.99, "asia": False, "m": 1.5,
     "acierto": 55, "anios": "8/9", "spread": 2.3},
]
TIERS = (100, 1000, 5000)


def _load(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def _yf(symbol, interval, period):
    import yfinance as yf
    raw = yf.download(symbol, period=period, interval=interval, auto_adjust=False, progress=False, threads=False)
    if raw is None or raw.empty:
        return pd.DataFrame()
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    raw = raw[["Open", "High", "Low", "Close"]].astype(float).dropna()
    raw.columns = ["open", "high", "low", "close"]
    raw.index = raw.index.tz_localize("UTC") if raw.index.tz is None else raw.index.tz_convert("UTC")
    return raw


def minute_data(symbol, now):
    """Une velas de 1h (antiguas), 5m (60 días) y 1m (7 días) en una sola serie, en la hora de los datos históricos
    (Nueva York sin horario de verano = UTC-5), y quita lo que aún no cierra."""
    h1, m5, m1 = _yf(symbol, "1h", "2y"), _yf(symbol, "5m", "60d"), _yf(symbol, "1m", "7d")
    if m5.empty or h1.empty:
        return pd.DataFrame()
    m1 = m1[m1.index + pd.Timedelta("1min") <= now] if not m1.empty else m1
    parts = [h1[h1.index < m5.index[0]]]
    if m1.empty:
        parts.append(m5)
    else:
        parts += [m5[m5.index < m1.index[0]], m1]
    df = pd.concat(parts).sort_index()
    df = df[~df.index.duplicated(keep="last")]
    df.index = df.index - pd.Timedelta(hours=5)  # mismo reloj que HistData
    return df


def decimals(pair):
    return 3 if "JPY" in pair else 5


def message(s, row, prob):
    pair, d = s["pair"], decimals(s["pair"])
    side = 1 if row["dir"] > 0 else -1
    pip = 0.01 if "JPY" in pair else 0.0001
    atr, entry = float(row["atr"]), float(row["close"])
    sl, tp = entry - side * atr, entry + side * s["m"] * atr
    sl_p, tp_p = atr / pip, s["m"] * atr / pip
    import setups_study as S
    mxn = S.MXN_PIP[pair]
    loss, gain = sl_p * mxn, tp_p * mxn
    tf = "15m" if s["model"].startswith("15") else "1h"
    hrs = 4 if tf == "15m" else 16
    lines = [f"🎯 SETUP ALTA PROBABILIDAD · {pair} {tf} · {'COMPRA' if side == 1 else 'VENTA'}",
             f"Acierto histórico {s['acierto']}% · ganó {s['anios']} años · prob. del modelo {prob:.0%}",
             "",
             f"Entrada: ~{entry:.{d}f}",
             f"SL: {sl:.{d}f} ({sl_p:.0f} pips)",
             f"TP: {tp:.{d}f} ({tp_p:.0f} pips)",
             f"⏱ Si en {hrs} h no toca ninguno, cierra a mercado.",
             f"⚠️ No entres si el spread en FxPro es mayor a {s['spread']:.1f} pips o si el precio ya se movió más de "
             f"{0.2 * sl_p:.0f} pips desde la entrada.",
             "📲 ¿Entraste? Toca el botón: eliges tu lote y te llega tu tarjeta de gestión.",
             "",
             "💰 Con 0.01 lote:"]
    for cap in TIERS:
        pct = 100 * loss / cap
        tag = "✅" if pct <= 2 else "⚠️ riesgo alto" if pct <= 5 else "❌ arriesgas demasiado"
        lines.append(f"• ${cap:,} → pierdes ${loss:,.0f} ({pct:.0f}%) o ganas ${gain:,.0f}  {tag}")
    return "\n".join(lines), {"entry": entry, "sl": sl, "tp": tp, "side": side, "hrs": hrs}


def evaluate(log, data, now):
    """Marca el resultado de las alertas abiertas con las velas que ya pasaron."""
    for a in log:
        if a.get("resultado") or a["pair"] not in data:
            continue
        df = data[a["pair"]]
        t0 = pd.Timestamp(a["entrada_t"])
        end = t0 + pd.Timedelta(hours=a["hrs"])
        w = df[(df.index >= t0) & (df.index < end)]
        res = None
        for _, r in w.iterrows():
            hit_sl = r["low"] <= a["sl"] if a["side"] == 1 else r["high"] >= a["sl"]
            hit_tp = r["high"] >= a["tp"] if a["side"] == 1 else r["low"] <= a["tp"]
            if hit_sl:
                res = ("SL", -1.0)
                break
            if hit_tp:
                res = ("TP", a["m"])
                break
        if res is None and (now - pd.Timedelta(hours=5)) >= end and len(w):
            last = float(w["close"].iloc[-1])
            res = ("Tiempo", (last - a["entry"]) * a["side"] / abs(a["entry"] - a["sl"]))
        if res:
            a["resultado"], a["R"] = res[0], round(res[1], 2)
            publish_result(a["pair"], a["side"], a["resultado"], a["R"], a.get("canal_id"))


def run(send, now=None):
    import setups_study as S
    now = now or pd.Timestamp.now(tz="UTC")
    if not MODEL_FILE.exists():
        print("[setups] falta data/models/setups.pkl; corre el entrenamiento")
        return
    with open(MODEL_FILE, "rb") as f:
        pack = pickle.load(f)
    state, log = _load(STATE_FILE, {}), _load(LOG_FILE, [])
    data = {}
    for s in SETUPS:
        try:
            m1 = minute_data(s["yf"], now)
            if m1.empty:
                continue
            data[s["pair"]] = m1
            info = pack["models"][s["model"]]
            tf = info["tf"]
            feats = S.build(s["pair"], m1, tf, live=True)
            last_bar = (now - pd.Timedelta(hours=5)).floor(tf) - pd.Timedelta(tf)  # última vela cerrada
            if m1.index[-1] < last_bar + pd.Timedelta(tf) - pd.Timedelta("2min"):
                print(f"[setups] {s['pair']}: datos aún incompletos para la vela {last_bar}")
                continue
            feats = feats[feats["bar"] == last_bar]
            if feats.empty:
                continue
            row = feats.iloc[-1].copy()
            row["par_id"] = info["pairs"][s["pair"]]
            x = np.array([[row.get(c, np.nan) for c in info["feats"]]], dtype=float)
            prob = float(info["model"].predict_proba(x)[0, 1])
            hora = int(row["hora"])
            print(f"[setups] {s['pair']} {tf} {last_bar} prob {prob:.3f} umbral {info['th'][s['q']]:.3f} hora {hora}")
            if prob < info["th"][s["q"]] or (s["asia"] and hora not in ASIA):
                continue
            key = f"{s['pair']}|{s['model']}"
            if state.get(key) == str(last_bar):
                continue
            text, lv = message(s, row, prob)
            mid = send(text, [[{"text": "📲 Entré",
                         "callback_data": f"g|e|I|{s['pair'].replace('/', '')}|{str(last_bar)[:16]}"}]])
            state[key] = str(last_bar)
            log.append({"pair": s["pair"], "setup": s["model"], "vela": str(last_bar),
                        "entrada_t": str(last_bar + pd.Timedelta(tf)), "prob": round(prob, 3), "m": s["m"], "msg_id": mid, "canal_id": publish_signal(text), **lv})
        except Exception as exc:
            print(f"[setups] {s['pair']} falló: {exc}")
    evaluate(log, data, now)
    STATE_FILE.write_text(json.dumps(state, indent=2))
    LOG_FILE.write_text(json.dumps(log[-500:], indent=2))
