"""Modo observación: anota señales del Nasdaq 100 (1h, objetivo 1 ATR, 12-17 h MX, top 1%) SIN mandarlas a nadie.

Por qué: 2016-2024 ganó +0.24R por operación (66%), pero en 2025-2026 solo hubo 15 operaciones para comprobarlo
(data/nuevos_nasdaq.md). Con 30 cerradas manda UN resumen al grupo para decidir si se enciende.
Entrada = apertura de la vela siguiente; stop 1 ATR; cierre a 16 velas de 1h; descuenta spread, deslizamiento y swap.
"""
import json
import pickle

import numpy as np
import pandas as pd

from .setups_live import ROOT, _load, minute_data

PAIR, YF, TARDE, META = "Nasdaq 100", "NQ=F", (13, 14, 15, 16, 17), 30
MODEL, LOG = ROOT / "data" / "models" / "nasdaq.pkl", ROOT / "data" / "observacion.json"
COSTO, SWAP = .000043 * 1.5, .05 / 365


def evaluate(log, m1):
    h1 = m1.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    for a in log:
        if a.get("resultado"):
            continue
        w = m1[m1.index >= pd.Timestamp(a["entrada_t"])]
        if w.empty:
            continue
        if "entry" not in a:
            a["entry"] = float(w["open"].iloc[0])
        d, e, r = a["side"], a["entry"], a["atr"]
        bars = h1[h1.index >= w.index[0].floor("1h")]
        full = len(bars) > 16
        end = bars.index[16] if full else w.index[-1] + pd.Timedelta("1min")
        w = w[w.index < end]
        o, best, worst = (w["open"] - e) * d / r, (w["high" if d == 1 else "low"] - e) * d / r, (w["low" if d == 1 else "high"] - e) * d / r
        sl, tp = np.flatnonzero(worst.to_numpy() <= -1), np.flatnonzero(best.to_numpy() >= 1)
        i, j = (sl[0] if len(sl) else 10**9), (tp[0] if len(tp) else 10**9)
        if i <= j and i < 10**9:
            res, R, k = "SL", min(-1.0, float(o.iloc[i])), i
        elif j < 10**9:
            res, R, k = "TP", 1.0, j
        elif full:
            res, R, k = "Tiempo", float((w["close"].iloc[-1] - e) * d / r), len(w) - 1
        else:
            continue
        noches = (w.index[k] - pd.Timedelta(hours=17)).date() - (w.index[0] - pd.Timedelta(hours=17)).date()
        a["resultado"], a["R"] = res, round(R - (COSTO + SWAP * noches.days) * e / r, 2)


def run(send, now=None):
    import setups_study as S
    now = now or pd.Timestamp.now(tz="UTC")
    if not MODEL.exists():
        return
    with open(MODEL, "rb") as f:
        info = pickle.load(f)
    log = _load(LOG, [])
    m1 = minute_data(YF, now)
    if m1.empty:
        return
    S.PIP.setdefault(PAIR, 2)
    last = (now - pd.Timedelta(hours=5)).floor("1h") - pd.Timedelta("1h")
    if last.hour in TARDE and m1.index[-1] >= last + pd.Timedelta("58min") and not any(a["vela"] == str(last) for a in log):
        f = S.build(PAIR, m1, "1h", live=True)
        f = f[f["bar"] == last]
        if len(f):
            row = f.iloc[-1].copy()
            row["par_id"] = info["pairs"][PAIR]
            prob = float(info["model"].predict_proba(np.array([[row.get(c, np.nan) for c in info["feats"]]], dtype=float))[0, 1])
            if prob >= info["th"][.99]:
                log.append({"pair": PAIR, "vela": str(last), "entrada_t": str(last + pd.Timedelta("1h")), "side": 1 if row["dir"] > 0 else -1,
                            "atr": float(row["atr"]), "prob": round(prob, 3), "top05": bool(prob >= info["th"][.995])})
    evaluate(log, m1)
    done = [a for a in log if a.get("resultado")]
    if len(done) >= META and not any(a.get("avisado") for a in log):
        r = np.array([a["R"] for a in done])
        if send(f"🔬 NASDAQ 100: terminó la observación\n{len(r)} señales anotadas · {100 * (r > 0).mean():.0f}% de acierto · {r.mean():+.2f}R por operación · total {r.sum():+.1f}R\n"
                "En la prueba 2016–2024 fue 66% y +0.24R.\nNo se mandó ninguna señal. Con esto ya se puede decidir si se enciende."):
            done[-1]["avisado"] = True
    LOG.write_text(json.dumps(log[-500:], indent=2))
