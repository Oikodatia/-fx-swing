"""Inicio con botones (sin escribir): Entré → lote → confirmar entrada → tarjeta de gestión.

Los botones mandan datos cortos (callback_data, máx. 64 bytes):
  g|e|SRC|PAR|CLAVE                         alerta → pide lote            (SRC: S swing, I intradía)
  g|l|SRC|PAR|CLAVE|UID|LOTE                lote elegido → confirmar entrada
  g|a|SRC|PAR|CLAVE|UID|LOTE|ENTRADA|PASO   ajustar entrada (PASO: m2 m1 p1 p2)
  g|c|SRC|PAR|CLAVE|UID|LOTE|ENTRADA        confirmar → se registra y nace la tarjeta
  g|n|UID|PAR / g|s|UID|PAR|DIR             nueva operación sin alerta: par → compra/venta → lote (SRC N)
  g|m|ID|SL  /  g|x|ID                      en la tarjeta: ya moví el SL / ya la cerré
Para "Nueva operación" la CLAVE es "DIR:DISTANCIA_SL".
"""
import json
import os
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

from . import config

ORO = Path(__file__).resolve().parent.parent / "data" / "oro.json"  # diferencia futuro − contado
LOTS = tuple(f"{n / 100:.2f}" for n in range(1, 11))
LOT_STEP = {"l1": -1, "l2": 1, "l3": 10}  # en centésimas de lote
PAIRS = ["EUR/USD", "GBP/USD", "USD/JPY", "EUR/JPY", "XAU/USD", "EUR/GBP", "USD/CHF", "AUD/USD", "GBP/JPY"]
_CACHE = {}


# ---------------- Telegram ----------------
def tg(method, **body):
    token = os.environ.get("TELEGRAM_TOKEN")
    if not token:
        print(f"[flow] sin token: {method} {body.get('text', '')[:80]}")
        return {}
    try:
        return requests.post(f"https://api.telegram.org/bot{token}/{method}", json=body, timeout=15).json()
    except Exception as exc:
        print(f"[flow] {method} falló: {exc}")
        return {}


def chat():
    return os.environ.get("TELEGRAM_CHAT_ID")


def kb(rows):
    return {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in rows]}


def send(text, rows=None, reply_to=None):
    body = {"chat_id": chat(), "text": text}
    if rows:
        body["reply_markup"] = kb(rows)
    if reply_to:
        body["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    return (tg("sendMessage", **body).get("result") or {}).get("message_id")


def edit(msg_id, text, rows=None):
    body = {"chat_id": chat(), "message_id": msg_id, "text": text}
    body["reply_markup"] = kb(rows) if rows else {"inline_keyboard": []}
    r = tg("editMessageText", **body)
    return bool(r.get("ok")) or "not modified" in str(r.get("description", ""))


def answer(cb_id, text=""):
    if cb_id:
        tg("answerCallbackQuery", callback_query_id=cb_id, text=text[:190])


# ---------------- precios ----------------
def p6(pair):
    return pair.replace("/", "")


def from6(s):
    return f"{s[:3]}/{s[3:]}"


def name(pair):
    return config.PRUEBA.get(pair, pair)


def dec(pair):
    if pair in config.PRUEBA:
        return 3 if pair.startswith("BRN") else 1
    return 2 if pair.startswith("XAU") else 3 if "JPY" in pair else 5


def steps(pair):
    if pair in config.PRUEBA:
        return (0.10, 0.01) if pair.startswith("BRN") else (100.0, 10.0)
    return (10.0, 1.0) if pair.startswith("XAU") else (0.10, 0.01) if "JPY" in pair else (0.0010, 0.0001)


def fmt(pair, x):
    return f"{x:,.{dec(pair)}f}"


def _swissquote(pair):
    j = requests.get(f"https://forex-data-feed.swissquote.com/public-quotes/bboquotes/instrument/{pair}", timeout=10).json()
    q = j[0]["spreadProfilePrices"][-1]
    return (q["bid"] + q["ask"]) / 2


def _goldapi(pair):
    if not pair.startswith("XAU"):
        return None
    return float(requests.get("https://api.gold-api.com/price/XAU", timeout=10).json()["price"])


def _stooq(pair):
    txt = requests.get(f"https://stooq.com/q/l/?s={p6(pair).lower()}&f=sd2t2ohlc&h&e=csv", timeout=10).text
    v = pd.read_csv(StringIO(txt))["Close"].iloc[0]
    return float(v) if pd.notna(v) else None


def spot(pair):
    """Precio de contado (como en FxPro): prueba tres fuentes en orden; None si ninguna responde."""
    if pair in config.APROX:
        return None
    key = ("spot", pair)
    if key in _CACHE:
        return _CACHE[key]
    val = None
    for src in (_swissquote, _goldapi, _stooq):
        try:
            v = src(pair)
            if v and v > 0:
                val = v
                break
        except Exception as exc:
            print(f"[flow] {src.__name__[1:]} falló: {type(exc).__name__}")
    _CACHE[key] = val
    return val


def yahoo_last(pair):
    key = ("yf", pair)
    if key in _CACHE:
        return _CACHE[key]
    val = None
    try:
        import yfinance as yf
        sym = config.PAIRS.get(pair) or config.EXTRA_YF.get(pair)
        raw = yf.download(sym, period="1d", interval="1m", progress=False, auto_adjust=False, threads=False)
        if raw is not None and not raw.empty:
            if isinstance(raw.columns, pd.MultiIndex):
                raw.columns = raw.columns.get_level_values(0)
            val = float(raw["Close"].dropna().iloc[-1])
    except Exception as exc:
        print(f"[flow] yahoo {pair}: {exc}")
    _CACHE[key] = val
    return val


def usdmxn():
    if "mxn" not in _CACHE:
        v = yahoo_last_sym("MXN=X")
        _CACHE["mxn"] = v if v and 10 < v < 40 else 18.0
    return _CACHE["mxn"]


def yahoo_last_sym(sym):
    try:
        import yfinance as yf
        raw = yf.download(sym, period="5d", interval="1h", progress=False, auto_adjust=False, threads=False)
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        return float(raw["Close"].dropna().iloc[-1])
    except Exception:
        return None


def update_gold_offset(now=None):
    """Mide futuro − contado comparando el mismo minuto (Yahoo trae el futuro con retraso) y guarda la mediana de 3 h."""
    now = now or pd.Timestamp.now(tz="UTC")
    try:
        d = json.loads(ORO.read_text())
    except Exception:
        d = {}
    samples = [x for x in d.get("samples", []) if now - pd.Timestamp(x[0]) < pd.Timedelta(hours=3)]
    s = spot("XAU/USD")
    if s:
        samples.append([now.floor("min").isoformat(), round(s, 2)])
    try:
        import yfinance as yf
        raw = yf.download("GC=F", period="1d", interval="1m", progress=False, auto_adjust=False, threads=False)
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        c = raw["Close"].astype(float).dropna()
        c.index = c.index.tz_localize("UTC") if c.index.tz is None else c.index.tz_convert("UTC")
        diffs = [float(c[t]) - p for t, p in ((pd.Timestamp(t), p) for t, p in samples) if t in c.index]
        diffs = [x for x in diffs if abs(x) < 80]
        if diffs:
            d["off"], d["t"] = round(float(pd.Series(diffs).median()), 2), now.isoformat()
    except Exception as exc:
        print(f"[flow] futuro del oro falló: {type(exc).__name__}")
    d["samples"] = samples
    ORO.write_text(json.dumps(d))


def gold_offset():
    """Diferencia entre el oro de Yahoo (futuros) y el de contado. 0 si no se puede medir."""
    try:
        d = json.loads(ORO.read_text())
        if pd.Timestamp.now(tz="UTC") - pd.Timestamp(d["t"]) < pd.Timedelta(days=5):
            return d["off"]
    except Exception:
        pass
    f, s = yahoo_last("XAU/USD"), spot("XAU/USD")
    return (f - s) if f and s else 0.0


def basis_nasdaq():
    """Futuro − índice de contado del Nasdaq: mediana de los últimos minutos que tienen en común. None si no se puede."""
    if "ndx" not in _CACHE:
        val = None
        try:
            import yfinance as yf
            c = {}
            for sym in ("NQ=F", "^NDX"):
                raw = yf.download(sym, period="5d", interval="5m", progress=False, auto_adjust=False, threads=False)
                if isinstance(raw.columns, pd.MultiIndex):
                    raw.columns = raw.columns.get_level_values(0)
                x = raw["Close"].astype(float).dropna()
                c[sym] = x.tz_localize("UTC") if x.index.tz is None else x.tz_convert("UTC")
            d = (c["NQ=F"] - c["^NDX"]).dropna().tail(36)
            if len(d) >= 6 and d.median() < 0.03 * c["^NDX"].iloc[-1]:
                val = float(d.median())
        except Exception as exc:
            print(f"[flow] base del Nasdaq: {type(exc).__name__}")
        _CACHE["ndx"] = val
    return _CACHE["ndx"]


def bars_prueba(op):
    """Velas de 5m desde que se registró la operación, en el precio del usuario. None si el dato aún no llega.
    Nasdaq: futuro menos su diferencia con el índice. Brent: se calibra con la entrada que escribió el usuario."""
    key = ("5m", op["pair"])
    if key not in _CACHE:
        import yfinance as yf
        raw = yf.download(config.EXTRA_YF[op["pair"]], period="60d", interval="5m", progress=False, auto_adjust=False, threads=False)
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = raw.columns.get_level_values(0)
        raw = raw[["High", "Low", "Close"]].astype(float).dropna()
        raw.index = raw.index.tz_localize("UTC") if raw.index.tz is None else raw.index.tz_convert("UTC")
        _CACHE[key] = raw
    df, t0 = _CACHE[key], pd.Timestamp(op["abierta"])
    after = df[df.index >= t0.floor("5min") + pd.Timedelta("5min")]  # solo velas completas después de entrar
    if after.empty:
        return None
    if op["pair"] in config.APROX:
        off = basis_nasdaq() if op["pair"].startswith("NAS") else None
        if off is None:
            off = op.get("offset")
        if off is None:
            before = df[df.index < after.index[0]]
            if before.empty or t0 - before.index[-1] > pd.Timedelta("15min"):
                return None
            off = float(before["Close"].iloc[-1]) - op["entry"]
        op["offset"] = round(off, 4)
        after = after - off
    return after


def price_now(pair):
    s = spot(pair)
    if s:
        return s
    y = yahoo_last(pair)
    if y and pair.startswith("XAU"):
        return y - gold_offset()
    return y


# ---------------- datos de la alerta ----------------
def alert_info(src, pair, key, alerts, setups):
    if src == "S":
        a = next((x for x in reversed(alerts) if p6(x["pair"]) == p6(pair) and x["time"][:13] == key), None)
        if not a:
            return None
        info = {"pair": a["pair"], "dir": int(a["signal"]), "entry": a["entry"], "sl": a["sl"], "tp": a["tp"],
                "grupo": "swing", "senal": {k: a[k] for k in ("pair", "time", "entry", "sl", "tp")}}
    elif src == "P":  # señal en prueba: el SL y el TP son distancias desde la entrada del usuario
        try:
            log = json.loads((ORO.parent / "observacion.json").read_text())
        except Exception:
            log = []
        s = next((x for x in reversed(log) if x.get("clave") == key), None)
        if not s:
            return None
        info = {"pair": pair, "dir": int(s["side"]), "dist": s["dist"], "m": s["m"], "grupo": s["grupo"], "T": s["T"],
                "setup_vela": s["vela_fin"], "senal": None}
    elif src == "I":
        s = next((x for x in reversed(setups) if p6(x["pair"]) == p6(pair) and str(x["vela"])[:16] == key), None)
        if not s:
            return None
        info = {"pair": s["pair"], "dir": int(s["side"]), "entry": s["entry"], "sl": s["sl"], "tp": s["tp"],
                "grupo": "intradia_1h" if s.get("setup", "").startswith("1h") else "intradia_15m",
                "setup_vela": s["vela"], "senal": None}
    else:  # N: nueva operación, clave = "DIR:DIST"
        d, dist = key.split(":")
        info = {"pair": pair, "dir": int(d), "dist": float(dist), "grupo": None, "senal": None}
    if pair.startswith("XAU") and src in ("S", "I"):
        off = gold_offset()  # las alertas del oro salen del futuro; se pasan a contado
        for k in ("entry", "sl", "tp"):
            info[k] -= off
        info["offset"] = off
    return info


def levels(info, entry):
    """SL y TP para la entrada del usuario: los de la alerta, o a partir de la distancia sugerida."""
    if "dist" in info:
        d, dist = info["dir"], info["dist"]
        return entry - d * dist, entry + d * info.get("m", 1.5) * dist
    return info["sl"], info["tp"]


def lot_rows(base):
    lots = [f"{n / 10:.2f}" for n in range(1, 11)] if "|NASUSD|" in base else LOTS  # Nasdaq: 0.01 lotes son centavos
    return [[(l, f"{base}|{l}") for l in row] for row in (lots[:5], lots[5:])] + \
        [[("✏️ Escribir otro lote", base.replace("g|l|", "g|k|"))]]


def confirm_text(info, who, lot, entry):
    pair, d = info["pair"], info["dir"]
    sl, tp = levels(info, entry)
    return (f"👤 {who} · {name(pair)} · {'COMPRA' if d == 1 else 'VENTA'} · {lot}\n"
            f"Entrada {fmt(pair, entry)} · SL {fmt(pair, sl)} · TP {fmt(pair, tp)}\n\n"
            + ("⚠️ Ese precio es aproximado: toca ✏️ y escribe tu entrada exacta de FxPro.\n" if pair in config.APROX else
               "¿Tu entrada o tu lote fueron distintos? Toca ✏️ y escríbelo exacto.\n") +
            f"Cuando todo esté bien, toca ✅ Correcto.")


def confirm_rows(src, pair, key, uid, lot, entry):
    base = f"{src}|{p6(pair)}|{key}|{uid}|{lot}|{entry:.{dec(pair)}f}"
    return [[("✏️ Escribir mi entrada exacta", f"g|w|{base}")],  # lo atiende el worker
            [("✏️ Escribir mi lote exacto", f"g|k|{base}")],
            [("✅ Correcto", f"g|c|{base}")]]


def suggested_dist(pair, h1):
    tr = (h1["High"] - h1["Low"]).tail(14).mean() if h1 is not None and len(h1) else None
    if not tr or tr != tr:
        return {"XAU/USD": 15.0}.get(pair, 0.30 if "JPY" in pair else 0.0030)
    return float(tr)


# ---------------- manejo de botones ----------------
def handle(c, ops, alerts, setups, now, register, h1_loader, close_op):
    """Procesa un botón 'g|…'. register(op, quien, when) registra; close_op(op, price) cierra."""
    parts = c["text"].split("|")
    act, cb, uid, who, mid = parts[1], c.get("cb_id"), str(c.get("uid", "")), c.get("quien", "?"), c.get("msg_id")
    try:
        if act == "e":
            _, _, src, pair6, key = parts
            pair = from6(pair6)
            if not alert_info(src, pair, key, alerts, setups):
                answer(cb, "No encontré esa alerta.")
                return
            answer(cb, "Elige tu lote")
            send(f"👤 {who} · {name(pair)}\n¿Con qué lote entraste?",
                 lot_rows(f"g|l|{src}|{pair6}|{key}|{uid}"), reply_to=mid)
        elif act == "n":
            _, _, owner, pair6 = parts
            if owner != uid:
                return answer(cb, "Este menú es de otra persona.")
            answer(cb)
            pair = from6(pair6)
            edit(mid, f"👤 {who} · {pair}\n¿Compra o venta?",
                 [[("🟢 Compra", f"g|s|{uid}|{pair6}|1"), ("🔴 Venta", f"g|s|{uid}|{pair6}|-1")]])
        elif act == "s":
            _, _, owner, pair6, d = parts
            if owner != uid:
                return answer(cb, "Este menú es de otra persona.")
            answer(cb)
            pair = from6(pair6)
            dist = suggested_dist(pair, h1_loader(config.PAIRS.get(pair) or config.EXTRA_YF.get(pair)))
            key = f"{d}:{dist:.{dec(pair)}f}"
            edit(mid, f"👤 {who} · {pair} · {'COMPRA' if d == '1' else 'VENTA'}\n¿Con qué lote entraste?",
                 lot_rows(f"g|l|N|{pair6}|{key}|{uid}"))
        elif act in ("l", "a", "c"):
            src, pair6, key, owner, lot = parts[2:7]
            if owner != uid:
                return answer(cb, "Esta operación es de otra persona.")
            pair = from6(pair6)
            info = alert_info(src, pair, key, alerts, setups)
            if not info:
                return answer(cb, "No encontré esa alerta.")
            if act == "l":
                entry = price_now(pair) or info.get("entry")
            else:
                entry = float(parts[7])
            if act == "a":
                big, small = steps(pair)
                if parts[8] in LOT_STEP:
                    lot = f"{min(9999, max(1, round(float(lot) * 100) + LOT_STEP[parts[8]])) / 100:.2f}"
                else:
                    entry += {"m2": -big, "m1": -small, "p1": small, "p2": big}[parts[8]]
            if act in ("l", "a"):
                answer(cb)
                edit(mid, confirm_text(info, who, lot, entry), confirm_rows(src, pair, key, uid, lot, entry))
                return
            if any(o.get("card_id") == mid for o in ops):  # doble toque en ✅: no se duplica
                return answer(cb, "Ya estaba registrada.")
            sl, tp = levels(info, entry)
            if (sl - entry) * info["dir"] >= 0 or (tp - entry) * info["dir"] <= 0:
                return answer(cb, "El SL o el TP quedan del lado equivocado de tu entrada. Ajústala.")
            op = {"pair": pair, "dir": info["dir"], "entry": round(entry, 5), "sl": round(sl, 5), "tp": round(tp, 5),
                  "lots": float(lot), "card_id": mid, "uid": uid}
            for k in ("grupo", "setup_vela", "offset", "T"):
                if info.get(k) is not None:
                    op[k] = info[k]
            register(op, who, now, info.get("senal"))
            answer(cb, "Registrada ✅")
            edit(mid, f"👤 {who} · {name(pair)} · {'COMPRA' if info['dir'] == 1 else 'VENTA'} · {lot}\n"
                      f"Entrada {fmt(pair, entry)} · SL {fmt(pair, sl)} · TP {fmt(pair, tp)}\n\n"
                      "✅ Registrada. " + ("Tu tarjeta de gestión aparece aquí en unos 15 minutos: el precio llega con retraso."
                                          if pair in config.APROX else "Preparando tu tarjeta de gestión…"))
        elif act in ("w", "k"):
            answer(cb, "Toca ✏️ otra vez, por favor.")
        elif act in ("m", "x"):
            op = next((o for o in ops if str(o.get("id")) == parts[2] and not o.get("resultado")), None)
            if not op:
                return answer(cb, "Esa operación ya está cerrada.")
            if str(op.get("uid", uid)) != uid:
                return answer(cb, "Esta operación es de otra persona.")
            if act == "m":
                op.setdefault("sl0", op["sl"])
                op["sl"] = float(parts[3])
                op.setdefault("avisos", {})["sl_movido"] = now.isoformat()
                answer(cb, f"Anotado: SL en {fmt(op['pair'], op['sl'])}")
            else:
                if op["pair"] in config.APROX:  # futuro menos la diferencia medida con el precio del usuario
                    y = yahoo_last(op["pair"])
                    price = y - op["offset"] if y and op.get("offset") is not None else None
                else:
                    price = price_now(op["pair"])
                if price is None:
                    return answer(cb, "No pude leer el precio; intenta en un minuto.")
                close_op(op, price, now)
                answer(cb, "Anotado: cerrada")
    except Exception as exc:
        print(f"[flow] botón {c.get('text')}: {exc}")
        answer(cb, "Hubo un error; intenta de nuevo.")


def new_menu(who, uid, reply_to=None):
    rows = [[(p, f"g|n|{uid}|{p6(p)}") for p in PAIRS[i:i + 3]] for i in range(0, len(PAIRS), 3)]
    send(f"👤 {who}\n➕ Nueva operación: ¿qué par?", rows, reply_to=reply_to)
