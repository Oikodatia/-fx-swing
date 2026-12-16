"""Gestión de operaciones abiertas: cada 5 minutos revisa las operaciones de la bitácora y avisa cuándo
mover el stop o cerrar, con las reglas que mejoraron el resultado en el estudio data/salidas.md (2020-2024 fuera
de muestra):
  - Swing 4h: stop que sigue al precio sin objetivo (se activa en +1R, a 1.5R del máximo alcanzado).
  - Intradía 15m: modelo "¿seguir o cerrar?" (cierra si seguir vale 0.1R menos que cerrar ya).
  - Intradía 1h: mismo modelo con margen 0.25R.
Las operaciones se registran con /op o con el botón ✅ de las alertas. Si mueves el stop, avísalo con /sl.
"""
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from . import config
from .notify import decimals
from .risk import pnl_usd

DATA = Path(__file__).resolve().parent.parent / "data"
JOURNAL = DATA / "journal.json"
MODEL = DATA / "models" / "exits.pkl"
SETUPS_LOG = DATA / "setups_log.json"
GROUPS = {
    "swing": {"name": "Swing 4h", "bar": "1h", "period": "60d", "T": 120, "span": 80, "rule": "trail", "a": 1.0, "k": 1.5},
    "intradia_15m": {"name": "Intradía 15m", "bar": "5m", "period": "30d", "T": 48, "span": 60, "rule": "modelo", "margin": 0.1},
    "intradia_1h": {"name": "Intradía 1h", "bar": "5m", "period": "30d", "T": 192, "span": 240, "rule": "modelo", "margin": 0.25},
}
FEATS = ["cur", "mfe", "mae", "frac", "ema_d", "ema_s", "m", "atr_r"]


def _load(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def yf_symbol(pair):
    return config.PAIRS.get(pair) or config.EXTRA_YF.get(pair)


def _bars(symbol, interval, period):
    import yfinance as yf
    raw = yf.download(symbol, period=period, interval=interval, auto_adjust=False, progress=False, threads=False)
    if raw is None or raw.empty:
        return pd.DataFrame()
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    raw = raw[["High", "Low", "Close"]].astype(float).dropna()
    raw.columns = ["high", "low", "close"]
    raw.index = raw.index.tz_localize("UTC") if raw.index.tz is None else raw.index.tz_convert("UTC")
    return raw


def classify(op, setups, h1):
    """Grupo de la operación: la señal que siguió o, si es por su cuenta, el tamaño del stop frente al ATR de 1h."""
    t = pd.Timestamp(op["abierta"])
    for s in setups:
        st = pd.Timestamp(s["entrada_t"]) + pd.Timedelta(hours=5)
        if s["pair"] == op["pair"] and s.get("side") == op["dir"] and abs((t - st).total_seconds()) <= 4 * 3600:
            return "intradia_1h" if s.get("setup", "").startswith("1h") else "intradia_15m"
    if op.get("senal"):
        return "swing"
    tr = (h1["high"] - h1["low"]).tail(24 * 5).mean()
    ratio = abs(op["entry"] - op.get("sl0", op["sl"])) / tr if tr > 0 else 3
    return "intradia_15m" if ratio < 0.75 else "intradia_1h" if ratio < 2 else "swing"


def state(op, df, g):
    d, entry = op["dir"], op["entry"]
    risk = abs(entry - op.get("sl0", op["sl"]))
    ema = df["close"].ewm(span=g["span"], adjust=False).mean()
    seg = df[df.index >= pd.Timestamp(op["abierta"]).floor(g["bar"].replace("m", "min"))]
    if seg.empty or risk <= 0:
        return None
    fav = ((seg["high"] - entry) if d == 1 else (entry - seg["low"])) / risk
    adv = ((seg["low"] - entry) if d == 1 else (entry - seg["high"])) / risk
    close = float(seg["close"].iloc[-1])
    ema_d = (df["close"] - ema) * d / risk
    ema_s = float(np.sign(ema_d.iloc[-1] - ema_d.iloc[-6])) if len(ema_d) > 6 else 0.0
    return {"cur": (close - entry) * d / risk, "mfe": float(fav.max()), "mae": float(adv.min()),
            "frac": (len(seg) - 1) / g["T"], "ema_d": float(ema_d.iloc[-1]), "ema_s": ema_s,
            "m": abs(op["tp"] - entry) / risk, "atr_r": risk / entry * 1e4, "price": close, "risk": risk, "k": len(seg)}


def pesos(op, price, usdmxn):
    try:
        return pnl_usd(op["pair"], op["dir"], op["entry"], price, op.get("lots", 0.01)) * usdmxn
    except Exception:
        return None


def run(send, now, usdmxn=19.5):
    ops = _load(JOURNAL, [])
    open_ops = [o for o in ops if not o.get("resultado")]
    if not open_ops:
        return
    pack = None
    if MODEL.exists():
        with open(MODEL, "rb") as fh:
            pack = pickle.load(fh)
    setups = _load(SETUPS_LOG, [])
    cache = {}
    changed = False
    for op in open_ops:
        try:
            sym = yf_symbol(op["pair"])
            if not sym:
                continue
            if (sym, "1h") not in cache:
                cache[(sym, "1h")] = _bars(sym, "1h", "60d")
            h1 = cache[(sym, "1h")]
            if h1.empty:
                continue
            grp = op.get("grupo") or classify(op, setups, h1)
            if op.get("grupo") != grp:
                op["grupo"], changed = grp, True
            g = GROUPS[grp]
            if (sym, g["bar"]) not in cache:
                cache[(sym, g["bar"])] = _bars(sym, g["bar"], g["period"])
            df = cache[(sym, g["bar"])]
            st = state(op, df, g)
            if not st:
                continue
            dec = decimals(op["pair"])
            d, risk = op["dir"], st["risk"]
            now_mx = pesos(op, st["price"], usdmxn)
            head = (f"🧭 Gestión · {op['pair']} {'COMPRA' if d == 1 else 'VENTA'} ({g['name']}) · "
                    f"vas {st['cur']:+.2f}R" + (f" ({now_mx:+,.0f} pesos)" if now_mx is not None else "")
                    + f" · precio {st['price']:.{dec}f}")
            avisos = op.setdefault("avisos", {})
            # tiempo máximo
            if st["k"] >= g["T"] and not avisos.get("tiempo"):
                send(head + f"\n⏱ Ya pasó el tiempo máximo de esta operación. Lo validado es cerrar a mercado.")
                avisos["tiempo"], changed = now.isoformat(), True
                continue
            if g["rule"] == "trail" and st["mfe"] >= g["a"]:
                new_sl = op["entry"] + d * (st["mfe"] - g["k"]) * risk
                ref = avisos.get("sl_sugerido", op["sl"])
                if (new_sl - ref) * d >= 0.25 * risk and (new_sl - op["sl"]) * d > 0:
                    lock = pesos(op, new_sl, usdmxn)
                    first = "sl_sugerido" not in avisos
                    msg = head + f"\n👉 Sube tu SL a {new_sl:.{dec}f}"
                    if lock is not None:
                        msg += (f" (aseguras {lock:+,.0f} pesos)" if lock > 0 else
                                f" (si se regresa pierdes {abs(lock):,.0f} pesos en vez de "
                                f"{abs(pesos(op, op.get('sl0', op['sl']), usdmxn)):,.0f})")
                    if first:
                        msg += ("\n📈 En swing lo que más rindió (2020–2024) fue dejar correr la ganancia: "
                                "quita el TP o súbelo y ve subiendo el SL con estos avisos.")
                    msg += f"\nSi lo moviste, avísame: /sl {op['pair'].replace('/', '').lower()} {new_sl:.{dec}f}"
                    send(msg)
                    avisos["sl_sugerido"], changed = new_sl, True
            elif g["rule"] == "modelo" and pack and grp in pack["models"]:
                x = np.array([[st[f] for f in FEATS]], dtype=float)
                pred = float(pack["models"][grp].predict(x)[0])
                op["modelo"] = {"seguir_R": round(pred, 3), "cerrar_R": round(st["cur"], 3), "hora": now.isoformat()}
                changed = True
                if pred < st["cur"] - g["margin"] and st["k"] >= 1 and not avisos.get("cierre"):
                    keep = pesos(op, op["entry"] + d * pred * risk, usdmxn)
                    send(head + f"\n👉 Sugerencia: CERRAR ahora."
                         f"\nSeguir vale en promedio {pred:+.2f}R" + (f" ({keep:+,.0f} pesos)" if keep is not None else "")
                         + f" y cerrar te da {st['cur']:+.2f}R. Esta regla mejoró el resultado en 2020–2024."
                         f"\nSi cierras: /cerrar {op['pair'].replace('/', '').lower()} {st['price']:.{dec}f}")
                    avisos["cierre"], changed = now.isoformat(), True
        except Exception as exc:
            print(f"[aviso] gestión {op.get('pair')}: {exc}")
    if changed:
        JOURNAL.write_text(json.dumps(ops, indent=2, ensure_ascii=False))
