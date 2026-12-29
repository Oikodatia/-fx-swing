"""Tarjeta de gestión: una por operación, se actualiza sola cada 5 minutos.

Muestra cuánto llevas, la mejor acción ahora (seguir / mover el SL / cerrar), la probabilidad desde ese punto de
llegar al TP, cerrar por tiempo o tocar el SL, y cuántos pesos esperas con cada opción. Modelo: data/models/gestor.pkl
(prob_study.py). Si la política del modelo no pasó la prueba 2020-2024, la acción sale de las reglas ya validadas
(data/salidas.md) y el modelo solo se usa para mostrar probabilidades.
Avisa con un mensaje corto solo cuando cambia la mejor acción.
"""
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, flow
from .risk import pnl_usd

DATA = Path(__file__).resolve().parent.parent / "data"
JOURNAL = DATA / "journal.json"
GESTOR = DATA / "models" / "gestor.pkl"
EXITS = DATA / "models" / "exits.pkl"
SETUPS_LOG = DATA / "setups_log.json"
GROUPS = {
    "swing": {"name": "Swing 4h", "bar": "1h", "period": "60d", "T": 120, "span": 80},
    "intradia_15m": {"name": "Intradía 15m", "bar": "5m", "period": "30d", "T": 48, "span": 60, "old_margin": 0.1},
    "intradia_1h": {"name": "Intradía 1h", "bar": "5m", "period": "30d", "T": 192, "span": 240, "old_margin": 0.25},
}
CALIB = {  # probabilidad de TP del modelo → frecuencia real 2020-2024 (data/gestor.md)
    "swing": ([0, .05, .15, .25, .35, .45, .55, .65, .82, 1], [0, .17, .22, .29, .34, .37, .40, .50, .63, .70]),
    "intradia_1h": ([0, .07, .15, .25, .35, .45, .55, .65, .80, 1], [0, .11, .19, .27, .34, .43, .49, .56, .71, .80]),
}
OLD_FEATS = ["cur", "mfe", "mae", "frac", "ema_d", "ema_s", "m", "atr_r"]


def _load(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def _pickle(path):
    try:
        with open(path, "rb") as fh:
            return pickle.load(fh)
    except Exception:
        return None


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
    if op.get("grupo"):
        return op["grupo"]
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
    cur = (close - entry) * d / risk
    stop = (op["sl"] - entry) * d / risk
    return {"cur": cur, "mfe": float(fav.max()), "mae": float(adv.min()), "frac": (len(seg) - 1) / g["T"],
            "ema_d": float(ema_d.iloc[-1]), "ema_s": float(np.sign(ema_d.iloc[-1] - ema_d.iloc[-6])) if len(ema_d) > 6 else 0.0,
            "m": abs(op["tp"] - entry) / risk, "atr_r": risk / entry * 1e4, "stop": stop, "gap": cur - stop,
            "price": close, "risk": risk, "k": len(seg)}


def pesos_R(op, usdmxn):
    try:
        return abs(pnl_usd(op["pair"], op["dir"], op["entry"], op.get("sl0", op["sl"]), op.get("lots", 0.01))) * usdmxn
    except Exception:
        return None


def candidates(cur, mfe):
    return [c for c in {-1.0, -0.5, 0.0, round(cur - 0.5, 3), round(cur - 1.0, 3), round(mfe - 1.5, 3)} if c >= -1.0]


def suggested(op, st):
    """Último SL sugerido, en R (None si no hay)."""
    av = op.get("avisos", {})
    price = av.get("sl_sug")
    if price is None and str(av.get("accion", "")).startswith("mover:"):  # operaciones abiertas antes de este cambio
        price = float(av["accion"].split(":", 1)[1].replace(",", ""))
    return None if price is None else (price - op["entry"]) * op["dir"] / st["risk"]


def decide(op, st, grp, gestor, exits_old):
    """Devuelve dict con probabilidades, valores esperados (en R) y la mejor acción."""
    g = GROUPS[grp]
    out = {"probs": None, "ev_close": st["cur"], "ev_keep": None, "ev_move": None, "move_to": None, "accion": "seguir",
           "fuente": "modelo"}
    model = (gestor or {}).get("models", {}).get(grp)
    feats = (gestor or {}).get("feats")
    margin = (gestor or {}).get("margin", 0.05)
    if model:
        x = np.array([[st[f] for f in feats]], dtype=float)
        pr = np.zeros(3)
        pr[model["clf"].classes_] = model["clf"].predict_proba(x)[0]
        if grp in CALIB:  # el modelo se pasa de optimista en probabilidades altas: se corrige con la prueba 2020-2024
            xs, ys = CALIB[grp]
            new = float(np.interp(pr[0], xs, ys))
            rest = pr[1] + pr[2]
            pr = np.array([new, pr[1] / rest * (1 - new), pr[2] / rest * (1 - new)]) if rest > 0 else pr
        out["probs"] = pr
        keep = float(model["reg"].predict(x)[0])
        out["ev_keep"] = keep
        best, best_s = keep, None
        for s in candidates(st["cur"], st["mfe"]):
            if s > st["stop"] + 0.05 and s < st["cur"] - 0.1:
                xs = x.copy()
                xs[0, feats.index("stop")], xs[0, feats.index("gap")] = s, st["cur"] - s
                v = float(model["reg"].predict(xs)[0])
                if v > best:
                    best, best_s = v, s
        if best_s is not None:
            out["ev_move"], out["move_to"] = best, best_s
        if model.get("politica_pasa"):
            if st["cur"] > max(best, keep) + margin:
                out["accion"] = "cerrar"
            elif best_s is not None and best > keep + margin:
                out["accion"] = "mover"
            return out
    # reglas validadas en data/salidas.md
    out["fuente"] = "regla"
    if grp == "swing":
        # El stop sugerido solo avanza: Yahoo a veces corrige el máximo de una vela y sin esto el nivel se regresaba.
        s, sug = st["mfe"] - 1.5, suggested(op, st)
        base = st["stop"] if sug is None else max(st["stop"], sug)
        if not (st["mfe"] >= 1.0 and s > base + 0.25 and s < st["cur"] - 0.1):
            s = sug if sug is not None and sug > st["stop"] + 0.02 else None  # sigue pendiente el último sugerido
        if s is not None and s >= st["cur"]:
            out["accion"], out["tocado"] = "cerrar", s
        elif s is not None:
            out["accion"], out["move_to"] = "mover", s
            if model:
                xs = np.array([[st[f] for f in feats]], dtype=float)
                xs[0, feats.index("stop")], xs[0, feats.index("gap")] = s, st["cur"] - s
                out["ev_move"] = float(model["reg"].predict(xs)[0])
    elif exits_old and grp in exits_old.get("models", {}):
        xo = np.array([[st[f] for f in OLD_FEATS]], dtype=float)
        pred = float(exits_old["models"][grp].predict(xo)[0])
        if pred < st["cur"] - g["old_margin"]:
            out["accion"] = "cerrar"
    return out


def bar(pr, n=10):
    a = int(round(pr[0] * n))
    c = int(round(pr[2] * n))
    b = max(0, n - a - c)
    return "🟩" * a + "⬜" * b + "🟥" * c


def money(v):
    return f"{v:+,.0f} pesos" if v is not None else ""


def card(op, st, dec, grp, usdmxn, now):
    pair, d = op["pair"], op["dir"]
    rp = pesos_R(op, usdmxn)
    P = (lambda r: r * rp) if rp else (lambda r: None)
    price_sl = lambda s: op["entry"] + d * s * st["risk"]
    side_word = "Sube" if d == 1 else "Baja"
    lines = [f"📊 {flow.name(pair)} · {'COMPRA' if d == 1 else 'VENTA'} · {op.get('lots', 0.01):.2f} · {op.get('quien', '')}",
             f"Entrada {flow.fmt(pair, op['entry'])} → ahora {flow.fmt(pair, st['price'])}",
             f"💰 {money(P(st['cur']))} ({st['cur']:+.2f}R)", ""]
    a = dec["accion"]
    if st["k"] >= op.get("T", GROUPS[grp]["T"]):
        a = "tiempo"
    if a == "mover":
        s = dec["move_to"]
        lock = P(s)
        lines.append(f"👉 LO MEJOR AHORA: {side_word.lower()} tu SL a {flow.fmt(pair, price_sl(s))}")
        if lock is not None:
            lines.append(f"   {'aseguras' if s > 0 else 'si se regresa pierdes'} {abs(lock):,.0f} pesos"
                         + ("" if s > 0 else f" en vez de {abs(P(-1)):,.0f}"))
    elif a == "cerrar":
        lines.append("👉 LO MEJOR AHORA: 🔒 cierra la operación")
        if dec.get("tocado") is not None:
            lines.append(f"   El precio ya tocó el SL que te sugerí ({flow.fmt(pair, price_sl(dec['tocado']))}). "
                         "Si lo habías movido, ya se cerró sola: toca 🔒 Ya la cerré.")
    elif a == "tiempo":
        lines.append("👉 LO MEJOR AHORA: 🔒 cierra (ya pasó el tiempo de esta operación)")
    else:
        lines.append("👉 LO MEJOR AHORA: ✋ sigue igual, no muevas nada")
    if dec["probs"] is not None:
        pr = dec["probs"]
        lines += ["", "Probabilidad desde aquí:", bar(pr),
                  f"TP {pr[0]:.0%} · cierre por tiempo {pr[1]:.0%} · SL {pr[2]:.0%}"]
    if rp:
        lines += ["", "Si llega al TP: " + money(P(abs(op["tp"] - op["entry"]) / st["risk"])),
                  "Si toca tu SL: " + money(P(st["stop"]))]
    if dec["fuente"] == "regla":
        lines.append("ℹ️ La acción sigue la regla probada con 2020–2024.")
    if dec["fuente"] == "prueba":
        lines.append("ℹ️ Señal en prueba: se deja correr a SL, TP o tiempo. Aún no hay probabilidades para este instrumento.")
        if pair in config.APROX:
            lines.append("⚠️ Precio aproximado y con unos 11 min de retraso. Manda lo que veas en FxPro.")
    lines += ["", f"SL {flow.fmt(pair, op['sl'])} · TP {flow.fmt(pair, op['tp'])} · "
                  f"⏱ {now.tz_convert('America/Mexico_City'):%H:%M}"]
    rows = []
    if a == "mover":
        rows.append([(f"✅ Ya {'subí' if d == 1 else 'bajé'} el SL a {flow.fmt(pair, price_sl(dec['move_to']))}",
                      f"g|m|{op['id']}|{price_sl(dec['move_to']):.{flow.dec(pair)}f}")])
    rows.append([("🔒 Ya la cerré", f"g|x|{op['id']}")])
    key = a if a != "mover" else f"mover:{flow.fmt(pair, price_sl(dec['move_to']))}"
    return "\n".join(lines), rows, key


def final_card(op, usdmxn=19.5):
    pair = op["pair"]
    pesos = op.get("usd", 0) * usdmxn
    icon = "✅" if pesos > 0 else "❌"
    txt = (f"{icon} {flow.name(pair)} · {'COMPRA' if op['dir'] == 1 else 'VENTA'} · cerrada ({op.get('resultado', '')})\n"
           f"Entrada {flow.fmt(pair, op['entry'])} → salida {flow.fmt(pair, op.get('salida', op['entry']))}\n"
           f"💰 {pesos:+,.0f} pesos ({op.get('R', 0):+.2f}R)")
    sug = op.get("avisos", {}).get("sugerencias", 0)
    if sug:
        txt += f"\n🧭 El gestor te dio {sug} sugerencia{'s' if sug > 1 else ''} durante la operación."
    return bool(op.get("card_id")) and flow.edit(op["card_id"], txt)


def notify(op, av, key, text, now):
    """Manda un 🔔 cuando cambia la mejor acción y marca el anterior como vencido. True si cambió algo que guardar."""
    last = av.get("accion")
    if key == last:
        return av.pop("calma", None) is not None
    first = "🔔 " + text.split("\n")[0].replace("📊 ", "")

    def expire():
        if av.get("aviso_id"):
            flow.edit(av["aviso_id"], f"{av['aviso_txt']}\n⚠️ Ya no aplica ({now.tz_convert('America/Mexico_City'):%H:%M})")
            av.pop("aviso_id"), av.pop("aviso_txt", None)

    if key == "seguir":
        if last in ("cerrar", "tiempo"):
            av["calma"] = av.get("calma", 0) + 1
            if av["calma"] < 2:  # espera dos revisiones seguidas para no avisar en cada vaivén
                return True
            expire()
            flow.send(f"{first}\n✋ Ya no hace falta cerrar: sigue igual\nMira tu tarjeta ☝️", reply_to=op["card_id"])
    else:
        expire()
        act_line = next(l for l in text.split("\n") if l.startswith("👉")).replace("👉 LO MEJOR AHORA: ", "")
        av["aviso_txt"] = f"{first}\n{act_line}"
        av["aviso_id"] = flow.send(f"{av['aviso_txt']}\nMira tu tarjeta ☝️", reply_to=op["card_id"])
        av["sugerencias"] = av.get("sugerencias", 0) + 1
    av["accion"] = key
    av.pop("calma", None)
    return True


def manage_prueba(op, usdmxn, now):
    """Nasdaq, Brent y Bitcoin: tarjeta sin modelo (los modelos se entrenaron con pares de divisas y oro)."""
    old = op.get("offset")
    df = flow.bars_prueba(op)
    if df is None:
        return False
    grp = op.get("grupo") or "swing"
    st = state(op, df.rename(columns=str.lower), {**GROUPS[grp], "bar": "5m"})
    if not st:
        return old != op.get("offset")
    # velas de su marco: "T" está en velas de GROUPS (5m en intradía, 1h en swing)
    st["k"] = df.index.floor(GROUPS[grp]["bar"].replace("5m", "5min")).nunique()
    dec = {"probs": None, "ev_close": st["cur"], "ev_keep": None, "ev_move": None, "move_to": None, "accion": "seguir", "fuente": "prueba"}
    text, rows, key = card(op, st, dec, grp, usdmxn, now)
    changed = old != op.get("offset")
    if op.get("card_txt") != text:
        if not op.get("card_id"):
            op["card_id"] = flow.send(text, rows)
            op["card_txt"], changed = text, True
        elif flow.edit(op["card_id"], text, rows):
            op["card_txt"], changed = text, True
    return notify(op, op.setdefault("avisos", {}), key, text, now) or changed


def run(send, now, usdmxn=19.5):
    ops = _load(JOURNAL, [])
    open_ops = [o for o in ops if not o.get("resultado")]
    if not open_ops:
        return
    gestor, exits_old = _pickle(GESTOR), _pickle(EXITS)
    setups = _load(SETUPS_LOG, [])
    cache, changed = {}, False
    for op in open_ops:
        try:
            sym = config.PAIRS.get(op["pair"]) or config.EXTRA_YF.get(op["pair"])
            if not sym:
                continue
            if op["pair"] in config.PRUEBA:
                changed = manage_prueba(op, usdmxn, now) or changed
                continue
            if (sym, "1h") not in cache:
                cache[(sym, "1h")] = _bars(sym, "1h", "60d")
            h1 = cache[(sym, "1h")]
            if h1.empty:
                continue
            grp = classify(op, setups, h1)
            if op.get("grupo") != grp:
                op["grupo"], changed = grp, True
            g = GROUPS[grp]
            if (sym, g["bar"]) not in cache:
                cache[(sym, g["bar"])] = _bars(sym, g["bar"], g["period"])
            df = cache[(sym, g["bar"])].copy()
            if op["pair"].startswith("XAU"):
                off = flow.gold_offset() or op.get("offset", 0.0)
                df[["high", "low", "close"]] -= off
            st = state(op, df, g)
            if not st:
                continue
            dec = decide(op, st, grp, gestor, exits_old)
            text, rows, key = card(op, st, dec, grp, usdmxn, now)
            if not op.get("card_id"):
                op["card_id"] = flow.send(text, rows)
                op["card_txt"], changed = text, True
            elif op.get("card_txt") != text:
                if flow.edit(op["card_id"], text, rows):
                    op["card_txt"], changed = text, True
            av = op.setdefault("avisos", {})
            if dec["move_to"] is not None and dec["accion"] == "mover":
                level = round(op["entry"] + op["dir"] * dec["move_to"] * st["risk"], 5)
                if av.get("sl_sug") != level:
                    av["sl_sug"], changed = level, True
            changed = notify(op, av, key, text, now) or changed
        except Exception as exc:
            print(f"[aviso] gestión {op.get('pair')}: {exc}")
    if changed:
        JOURNAL.write_text(json.dumps(ops, indent=2, ensure_ascii=False))
