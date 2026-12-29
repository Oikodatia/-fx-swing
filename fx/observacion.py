"""Señales EN PRUEBA (Nasdaq 100, Brent, Bitcoin): van al grupo (con botón y gestor) y al canal (sin gestor), siempre marcadas.

Aún no pasan todos los filtros (data/nuevos_intradia.md, nuevos_swing.md, nuevos_nasdaq.md, modelo_pruebas.md).
Los precios de Yahoo son del futuro (Nasdaq, Brent) y llegan con retraso: el mensaje da distancias, no niveles.
El resultado se mide desde el minuto en que salió el aviso. Al llegar a 30 cerradas de un tipo manda un resumen.
"""
import json
import pickle

import numpy as np
import pandas as pd

from . import config
from .notify import publish_result, publish_signal
from .setups_live import ASIA, ROOT, _load, minute_data

MODELS, LOG, META = ROOT / "data" / "models", ROOT / "data" / "observacion.json", 30
TARDE = (13, 14, 15, 16, 17)  # hora del dato = México + 1
H5 = pd.Timedelta(hours=5)
# acierto, R y suerte: prueba histórica. costo = spread x 1.5 en fracción del precio; swap anual.
NQ = {"cod": "NAS/USD", "lote": .1, "pair": "Nasdaq 100", "yf": "NQ=F", "pip": 2, "costo": .000043 * 1.5, "swap": .05, "dec": 0, "u": "puntos", "horas": TARDE}
TIPOS = {
    "nq1h": {**NQ, "tf": "1h", "modelo": "nasdaq.pkl", "q": .99, "m": 1.0, "acierto": 66, "R": .29, "anios": "8 de 9"},
    "nq15": {**NQ, "tf": "15min", "modelo": "pruebas15.pkl", "q": .99, "m": 1.5, "acierto": 53, "R": .23, "anios": "7 de 9"},
    "brent15": {"cod": "BRN/USD", "lote": .01, "pair": "Petróleo Brent", "yf": "BZ=F", "pip": .02, "costo": .00023 * 1.5, "swap": .05, "dec": 2, "u": "dólares", "horas": ASIA,
                "tf": "15min", "modelo": "pruebas15.pkl", "q": .998, "m": 1.5, "acierto": 57, "R": .20, "anios": "7 de 9"},
    "btc4h": {"cod": "BTC/USD", "lote": .01, "pair": "Bitcoin", "yf": "BTC-USD", "costo": .00031 * 1.5, "swap": .20, "dec": 0, "u": "dólares", "tf": "4h", "m": 2.0, "acierto": 40, "R": .12, "anios": "8 de 10"},
    "btc1d": {"cod": "BTC/USD", "lote": .01, "pair": "Bitcoin", "yf": "BTC-USD", "costo": .00031 * 1.5, "swap": .20, "dec": 0, "u": "dólares", "tf": "1d", "m": 2.0, "acierto": 48, "R": .36, "anios": "6 de 9"},
}
NOMBRE = {"15min": "15m", "1h": "1h", "4h": "4h", "1d": "diario"}


# grupo del gestor y duración máxima en sus velas (5m en intradía, 1h en swing)
GESTOR = {"nq1h": ("intradia_1h", 192), "nq15": ("intradia_15m", 48), "brent15": ("intradia_15m", 48), "btc4h": ("swing", 120), "btc1d": ("swing", 720)}


def message(k, side, dist, ref, bar_end, log, mxn=19.5):
    """bar_end en UTC."""
    s = TIPOS[k]
    f = lambda x: f"{x:,.{s['dec']}f}"
    mx = bar_end.tz_convert("America/Mexico_City")
    done = [a for a in log if a["tipo"] == k and a.get("resultado")]
    vivo = f"{sum(a['R'] > 0 for a in done)} de {len(done)} ganadas" if done else "aún sin operaciones cerradas"
    dur = {"15min": "4 h", "1h": "16 h", "4h": "5 días", "1d": "30 días"}[s["tf"]]
    usd = config.CONTRACT_SIZE[s["cod"]] * s["lote"] * mxn
    signo = ("-", "+") if side == 1 else ("+", "-")
    L = [f"🧪 EN PRUEBA · {s['pair']} {NOMBRE[s['tf']]} · {'🟢 COMPRA' if side == 1 else '🔴 VENTA'}",
         f"Acierto histórico: {s['acierto']}% · ganó {s['anios']} años",
         f"Desde que se prueba: {vivo}", "",
         "Desde TU precio de entrada:",
         f"SL: {signo[0]}{f(dist)} {s['u']}",
         f"TP: {signo[1]}{f(dist * s['m'])} {s['u']} (ganas {s['m']:g} por cada 1 que arriesgas)",
         f"💰 Con {s['lote']:.2f} lotes: pierdes ${dist * usd:,.0f} o ganas ${dist * s['m'] * usd:,.0f} pesos",
         f"⏱ Si en {dur} no toca ninguno, cierra a mercado.", "",
         f"Precio a las {mx:%H:%M}: ~{f(ref)}" + (" (futuro; tu plataforma puede marcar distinto)" if s["yf"].endswith("=F") else ""),
         f"⚠️ No entres si desde las {mx:%H:%M} el precio ya se movió más de {f(.2 * dist)} {s['u']}."]
    otras = sorted({NOMBRE[TIPOS[a["tipo"]]["tf"]] for a in log if a["pair"] == s["pair"] and not a.get("resultado")})
    if otras:
        L.append(f"⚠️ Ya hay otra señal abierta en {s['pair']} ({', '.join(otras)}): si entras a las dos, sumas riesgo.")
    L += ["📲 ¿Entraste? Toca el botón: eliges tu lote y te llega tu tarjeta de gestión.", "", "Aún no está comprobado que no sea suerte."]
    return "\n".join(L)


def intradia(k, m1, now, cache):
    """(side, dist, precio, cierre de vela, prob) si la última vela completa da señal."""
    import setups_study as S
    s = TIPOS[k]
    path = MODELS / s["modelo"]
    if not path.exists():
        return None
    if path not in cache:
        with open(path, "rb") as fh:
            cache[path] = pickle.load(fh)
    info, tf = cache[path], pd.Timedelta(s["tf"])
    bar = (m1.index[-1] + pd.Timedelta("2min")).floor(s["tf"]) - tf  # última vela completa según el dato, que llega tarde
    if bar.hour not in s["horas"] or now - H5 - (bar + tf) > pd.Timedelta("40min"):
        return None
    S.PIP.setdefault(s["pair"], s["pip"])
    f = S.build(s["pair"], m1, s["tf"], live=True)
    f = f[f["bar"] == bar]
    if f.empty:
        return None
    row = f.iloc[-1].copy()
    row["par_id"] = info["pairs"][s["pair"]]
    prob = float(info["model"].predict_proba(np.array([[row.get(c, np.nan) for c in info["feats"]]], dtype=float))[0, 1])
    if prob < info["th"][s["q"]]:
        return None
    return (1 if row["dir"] > 0 else -1), float(row["atr"]), float(row["close"]), bar + tf + H5, round(prob, 3)


def swing(k, now, cache):
    """Misma estrategia swing del bot (ruptura de 55 velas, stop 1.5 ATR, objetivo 2R) en Bitcoin."""
    from .data import download, drop_open_candle, resample_ohlc
    from .strategy import add_indicators, latest_signal
    s = TIPOS[k]
    if s["tf"] == "4h":
        df = resample_ohlc(download(s["yf"], "1h", "300d"), "4h")
    else:
        df = download(s["yf"], "1d", "5y")
    info = latest_signal(add_indicators(drop_open_candle(df, s["tf"], now)))
    end = pd.Timestamp(info["time"]) + pd.Timedelta(s["tf"])
    if not info["signal"] or now - end > pd.Timedelta("1h"):
        return None
    return info["signal"], abs(info["entry"] - info["sl"]), info["entry"], end, None


def evaluate(log, bars):
    """bars: velas por par (hora UTC). Entra en la primera vela tras el aviso; si el precio abre más allá del stop, sale ahí."""
    for a in log:
        if a.get("resultado") or a["pair"] not in bars:
            continue
        s, df = TIPOS[a["tipo"]], bars[a["pair"]]
        w = df[df.index >= pd.Timestamp(a["enviada"])]
        if w.empty:
            continue
        a.setdefault("entry", float(w["open"].iloc[0]))
        n, tf = (16 if s["tf"] in ("15min", "1h") else 30), s["tf"]
        velas = df[df.index >= pd.Timestamp(a["vela_fin"])].index.floor(tf).unique()
        full = len(velas) > n
        if full:
            w = w[w.index < velas[n]]
        if w.empty:
            continue
        d, e, r = a["side"], a["entry"], a["dist"]
        o, best, worst = (w["open"] - e) * d / r, (w["high" if d == 1 else "low"] - e) * d / r, (w["low" if d == 1 else "high"] - e) * d / r
        sl, tp = np.flatnonzero(worst.to_numpy() <= -1), np.flatnonzero(best.to_numpy() >= s["m"])
        i, j = (sl[0] if len(sl) else 10**9), (tp[0] if len(tp) else 10**9)
        if i <= j and i < 10**9:
            res, R, x = "SL", min(-1.0, float(o.iloc[i])), i
        elif j < 10**9:
            res, R, x = "TP", s["m"], j
        elif full:
            res, R, x = "Tiempo", float((w["close"].iloc[-1] - e) * d / r), len(w) - 1
        else:
            continue
        dias = (w.index[x] - w.index[0]).total_seconds() / 86400
        a["resultado"], a["R"], a["cerrada"] = res, round(R - (s["costo"] + s["swap"] * dias / 365) * e / r, 2), str(w.index[x])
        publish_result(f"{a['pair']} (en prueba)", d, res, a["R"], a.get("canal_id"))


def btc_bars(now):
    """Velas de 5m (60 días) y 1h antes, en UTC."""
    from .setups_live import _yf
    h, m5 = _yf("BTC-USD", "1h", "300d"), _yf("BTC-USD", "5m", "60d")
    df = pd.concat([h[h.index < m5.index[0]], m5]) if len(m5) else h
    return df[~df.index.duplicated()].sort_index()


def run(send, now=None, mxn=19.5):
    now = now or pd.Timestamp.now(tz="UTC")
    log, bars, m1s, cache = [a for a in _load(LOG, []) if "tipo" in a], {}, {}, {}
    for k, s in TIPOS.items():
        try:
            if s["pair"] == "Bitcoin":
                if any(a["tipo"] == k and not a.get("resultado") for a in log):
                    continue  # una a la vez, como en la prueba
                sig = swing(k, now, cache)
            else:
                if s["yf"] not in m1s:
                    m1s[s["yf"]] = minute_data(s["yf"], now)
                    if len(m1s[s["yf"]]):
                        x = m1s[s["yf"]]
                        print(f"[pruebas] {s['pair']}: último dato hace {(now - H5 - x.index[-1]).total_seconds() / 60:.0f} min")
                        bars[s["pair"]] = x.set_axis(x.index + H5)
                if m1s[s["yf"]].empty:
                    continue
                sig = intradia(k, m1s[s["yf"]], now, cache)
            if not sig:
                continue
            side, dist, ref, end, prob = sig
            if any(a["tipo"] == k and a["vela_fin"] == str(end) for a in log):
                continue
            text, clave = message(k, side, dist, ref, end, log, mxn), f"{k}.{end:%m%d%H%M}"
            mid = send(text, [[{"text": "📲 Entré", "callback_data": f"g|e|P|{s['cod'].replace('/', '')}|{clave}"}]])
            if mid:
                log.append({"tipo": k, "pair": s["pair"], "side": side, "dist": dist, "ref": ref, "prob": prob, "vela_fin": str(end),
                            "enviada": str(now.ceil("min")), "msg_id": mid, "clave": clave, "m": s["m"],
                            "grupo": GESTOR[k][0], "T": GESTOR[k][1], "canal_id": publish_signal(text)})
        except Exception as exc:
            print(f"[aviso] prueba {k} falló: {type(exc).__name__}")
    if any(a["pair"] == "Bitcoin" and not a.get("resultado") for a in log):
        try:
            bars["Bitcoin"] = btc_bars(now)
        except Exception as exc:
            print(f"[aviso] velas de Bitcoin: {type(exc).__name__}")
    evaluate(log, bars)
    for k, s in TIPOS.items():
        done = [a for a in log if a["tipo"] == k and a.get("resultado")]
        if len(done) >= META and not any(a.get("avisado") for a in done):
            r = np.array([a["R"] for a in done])
            if send(f"🧪 {s['pair']} {NOMBRE[s['tf']]}: ya van {len(r)} señales cerradas\nAcierto {100 * (r > 0).mean():.0f}% (histórico {s['acierto']}%)\n"
                    f"{r.mean():+.2f}R por operación (histórico {s['R']:+.2f}R) · total {r.sum():+.1f}R"):
                done[-1]["avisado"] = True
    LOG.write_text(json.dumps(log[-1000:], indent=2))
