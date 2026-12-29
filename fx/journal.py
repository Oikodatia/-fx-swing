"""Bitácora de operaciones reales del usuario, registradas desde Telegram (gratis, sin contraseñas nuevas).

Registro desde el grupo de Telegram (el escáner lo lee cada 5 minutos):
  Botón "✅ La tomé con estos precios" debajo de cada alerta.
  Responder a la alerta con: entrada stop objetivo lote   (si tus precios fueron distintos)
  /op venta eurusd 1.08396 sl 1.08602 tp 1.08279 lote 0.01
  /op compra oro 2650.5 2640 2671 0.02        (sin etiquetas: entrada, stop, objetivo, lote)
  /cerrar eurusd 1.0830                       (si la cerraste a mano antes del stop u objetivo)
  /mis                                        (resumen de cómo vas, al momento)

El sistema sigue cada operación con velas de 1h hasta que toca stop u objetivo,
la compara contra la señal de la app (si la hubo) y cada 14 días manda un resumen de conducta.
"""
import hashlib
import json
import os
import re
from pathlib import Path

import pandas as pd
import requests

from . import config, flow
from .manager import final_card
from .notify import decimals
from .risk import pnl_usd

DATA = Path(__file__).resolve().parent.parent / "data"
JOURNAL = DATA / "journal.json"
STATE = DATA / "journal_state.json"
REPORT_EVERY = pd.Timedelta(days=14)

ALIASES = {"oro": "XAU/USD", "gold": "XAU/USD", "xau": "XAU/USD", "xauusd": "XAU/USD"}
for _p in list(config.PAIRS) + list(getattr(config, "EXTRA_YF", {})):
    ALIASES[_p.replace("/", "").lower()] = _p
    ALIASES[_p.lower()] = _p


def _load(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _save(path: Path, obj) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False))


# ---------------- leer Telegram ----------------
def read_updates(token: str, state: dict) -> list[dict]:
    """Con WORKER_URL lee la cola del worker (botones instantáneos); si no está listo, getUpdates como siempre.
    La clave con el worker se deriva del token del bot, así no hay que crear otra."""
    api = f"https://api.telegram.org/bot{token}"
    url = os.environ.get("WORKER_URL", "").strip().rstrip("/")
    if url:
        key = hashlib.sha256(f"botones-fx|{token.strip()}".encode()).hexdigest()
        mark = hashlib.sha256(f"{url}|v2".encode()).hexdigest()[:12]
        try:
            r = requests.get(f"{url}/updates", params={"after": state.get("seq", 0)}, timeout=20,
                             headers={"Authorization": f"Bearer {key}", "X-Chat-Id": os.environ["TELEGRAM_CHAT_ID"].strip()})
            r.raise_for_status()
            rows = r.json()["result"]
        except Exception as exc:
            print(f"[bot] worker no disponible: {type(exc).__name__}")
            if state.get("webhook"):
                return []  # los toques esperan en el worker hasta la siguiente corrida
            rows = None  # aún no está configurado: sigue el modo anterior
        if rows is not None:
            if state.get("webhook") != mark:
                w = requests.post(f"{api}/setWebhook", timeout=20, json={
                    "url": f"{url}/telegram", "secret_token": key, "allowed_updates": ["message", "callback_query", "channel_post"]}).json()
                print(f"[bot] webhook: {w.get('description')}")
                if w.get("ok"):
                    state["webhook"] = mark
            for row in rows:
                state["seq"] = max(state.get("seq", 0), row["seq"])
            return [row["update"] for row in rows]
    if state.get("webhook"):  # se quitó WORKER_URL: vuelve al modo anterior
        if requests.post(f"{api}/deleteWebhook", timeout=20).json().get("ok"):
            state.pop("webhook")
    r = requests.get(f"{api}/getUpdates", params={"offset": state.get("offset", 0), "timeout": 0}, timeout=20)
    return r.json().get("result", [])


def fetch_commands(state: dict) -> list[dict]:
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return []
    try:
        updates = read_updates(token, state)
    except Exception as exc:
        print(f"[aviso] No se pudieron leer comandos de Telegram: {type(exc).__name__}")
        return []
    out = []
    for u in updates:
        state["offset"] = max(state.get("offset", 0), u["update_id"] + 1)
        cq = u.get("callback_query")
        if cq:  # toque en un botón de una alerta
            if str(cq.get("message", {}).get("chat", {}).get("id")) == str(chat):
                out.append({"kind": "boton", "text": cq.get("data", ""), "cb_id": cq["id"],
                            "date": pd.Timestamp(cq["message"]["date"], unit="s", tz="UTC"),
                            "quien": cq.get("from", {}).get("first_name", "?"),
                            "uid": cq.get("from", {}).get("id"), "msg_id": cq["message"].get("message_id")})
            continue
        m = u.get("message") or u.get("edited_message") or {}
        text = (m.get("text") or "").strip()
        if str(m.get("chat", {}).get("id")) != str(chat):
            continue  # solo se acepta el grupo configurado
        reply = m.get("reply_to_message") or {}
        item = {"text": text, "date": pd.Timestamp(m["date"], unit="s", tz="UTC"),
                "quien": m.get("from", {}).get("first_name", "?"), "uid": m.get("from", {}).get("id"),
                "msg_id": m.get("message_id")}
        if reply.get("from", {}).get("is_bot") and not text.startswith("/"):
            out.append({**item, "kind": "respuesta", "reply_id": reply.get("message_id")})
        elif text.startswith("/") or re.match(r"(compr|vend|vent|buy|sell|cerr|nueva|➕)", text.lower()):
            out.append({**item, "kind": "comando"})
    return out


def answer_button(cb_id: str, text: str) -> None:
    token = os.environ.get("TELEGRAM_TOKEN")
    try:
        requests.post(f"https://api.telegram.org/bot{token}/answerCallbackQuery",
                      json={"callback_query_id": cb_id, "text": text[:190]}, timeout=10)
    except Exception:
        pass  # si ya expiró, no pasa nada: la confirmación llega como mensaje


def parse_numbers(text: str, alert: dict) -> dict | None:
    """Respuesta a una alerta: solo precios. Con 3 precios el orden no importa (entrada, stop y objetivo se deducen
    por la dirección de la alerta); un 4.º número chico es el lote. Con 1 precio: solo la entrada."""
    words = re.split(r"[\s,;]+", text.lower())
    labeled, free, key = {}, [], None
    for w in words:
        if w in ("sl", "stop"):
            key = "sl"
        elif w in ("tp", "objetivo", "obj"):
            key = "tp"
        elif w in ("lote", "lotes", "lot", "lots"):
            key = "lots"
        elif w in ("entrada", "entry", "en"):
            key = "entry"
        else:
            try:
                v = float(w)
            except ValueError:
                continue
            if key:
                labeled[key], key = v, None
            else:
                free.append((v, w))
    d = alert["signal"]
    if not any(k in labeled for k in ("entry", "sl", "tp")) and len(free) >= 3:
        if len(free) > 3:
            lot = next((x for x in free if x[0] < 10 and "." in x[1] and len(x[1].split(".")[1]) <= 2), None)
            if lot:
                free.remove(lot)
                labeled.setdefault("lots", lot[0])
        p = sorted(v for v, _ in free[:3])
        labeled.update(dict(zip(("sl", "entry", "tp") if d == 1 else ("tp", "entry", "sl"), p)))
        free = free[3:]
    for k in ("entry", "sl", "tp", "lots"):
        if k not in labeled and free:
            labeled[k] = free.pop(0)[0]
    if not labeled:
        return None
    op = {"pair": alert["pair"], "dir": d, "entry": labeled.get("entry", alert["entry"]),
          "sl": labeled.get("sl", alert["sl"]), "tp": labeled.get("tp", alert["tp"]),
          "lots": labeled.get("lots", alert.get("lots", 0.01))}
    if (op["sl"] - op["entry"]) * d >= 0 or (op["tp"] - op["entry"]) * d <= 0:
        return None
    return op


def parse_op(text: str) -> dict | None:
    """Registra una operación. Acepta el formato con etiquetas o solo números en cualquier orden:
      /op venta eurusd 1.08396 sl 1.08602 tp 1.08279 lote 0.01
      compré usdjpy 161.72 161.55 162.03 0.02   (stop y objetivo se deducen de compra/venta; lote opcional)"""
    t = text.lower().replace("@", " @")
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u")):
        t = t.replace(a, b)
    words = [w for w in re.split(r"[\s,;]+", t) if w and not w.startswith("@")]
    if words and words[0].startswith("/"):
        words = words[1:]
    d = (1 if any(w.startswith(("compr", "buy", "long")) for w in words)
         else -1 if any(w.startswith(("vend", "vent", "sell", "short")) for w in words) else 0)
    pair = next((ALIASES[w] for w in words if w in ALIASES), None)
    labeled, free, key = {}, [], None
    for w in words:
        if w in ("sl", "stop"):
            key = "sl"
        elif w in ("tp", "objetivo", "obj"):
            key = "tp"
        elif w in ("lote", "lotes", "lot", "lots"):
            key = "lots"
        elif w in ("entrada", "en", "entry"):
            key = "entry"
        else:
            try:
                v = float(w)
            except ValueError:
                continue
            if key:
                labeled[key] = v
                key = None
            else:
                free.append((v, w))
    if not d or not pair:
        return None
    if not any(k in labeled for k in ("entry", "sl", "tp")) and len(free) >= 3:
        if len(free) > 3:
            lot = next((x for x in free if x[0] < 10 and "." in x[1] and len(x[1].split(".")[1]) <= 2), None)
            if lot:
                free.remove(lot)
                labeled.setdefault("lots", lot[0])
        p = sorted(v for v, _ in free[:3])
        labeled.update(dict(zip(("sl", "entry", "tp") if d == 1 else ("tp", "entry", "sl"), p)))
        free = free[3:]
    for k in ("entry", "sl", "tp", "lots"):
        if k not in labeled and free:
            labeled[k] = free.pop(0)[0]
    if not all(k in labeled for k in ("entry", "sl", "tp")):
        return None
    labeled.setdefault("lots", 0.01)
    e, sl, tp = labeled["entry"], labeled["sl"], labeled["tp"]
    if (sl - e) * d >= 0 or (tp - e) * d <= 0:
        return None  # stop u objetivo del lado equivocado
    return {"pair": pair, "dir": d, **labeled}


def match_signal(op: dict, alerts: list[dict], when: pd.Timestamp) -> dict | None:
    """Señal enviada por la app en el mismo par y dirección durante las 24h previas."""
    tf = pd.Timedelta(config.STRATEGY["timeframe"])
    best = None
    for a in alerts:
        if a.get("bloqueada") or a.get("pair") != op["pair"] or a.get("signal") != op["dir"]:
            continue
        sent = pd.Timestamp(a["time"]) + tf
        if sent - pd.Timedelta(hours=1) <= when <= sent + pd.Timedelta(hours=24):
            best = a
    return best


def describe_op(op: dict) -> str:
    d = decimals(op["pair"])
    risk, reward = abs(op["entry"] - op["sl"]), abs(op["tp"] - op["entry"])
    rr = reward / risk
    lines = [f"📝 Registrada: {'COMPRA' if op['dir'] == 1 else 'VENTA'} {op['pair']} {op['lots']:.2f} lotes ({op['quien']})",
             f"Entrada {op['entry']:.{d}f} | Stop {op['sl']:.{d}f} | Objetivo {op['tp']:.{d}f}",
             f"Arriesgas ${abs(op['loss_usd']):,.2f} para ganar ${op['gain_usd']:,.2f} (relación 1:{rr:.2f})"]
    if rr < 1:
        lines.append(f"⚠️ Arriesgas más de lo que buscas ganar: necesitas acertar {100 / (1 + rr):.0f}% de las veces para no perder.")
    if op.get("senal"):
        s = op["senal"]
        diff = (op["entry"] - s["entry"]) * op["dir"] / abs(s["entry"] - s["sl"])
        lines.append(f"✅ Sigue la señal de la app ({s['time'][:16].replace('T', ' ')} UTC). "
                     + ("Entraste al precio sugerido." if abs(diff) < 0.01 else
                        f"Entraste {abs(diff):.2f}R {'peor' if diff > 0 else 'mejor'} que la entrada sugerida."))
        tol = 0.05 * abs(s["entry"] - s["sl"])
        if abs(op["sl"] - s["sl"]) > tol or abs(op["tp"] - s["tp"]) > tol:
            lines.append("ℹ️ Tu stop u objetivo son distintos a los sugeridos.")
    elif op.get("setup_vela"):
        lines.append("🎯 Sigue la señal intradía. Te aviso 🧭 cuándo conviene mover el stop o salir.")
    else:
        lines.append("ℹ️ Operación por tu cuenta (no hubo señal de la app en las últimas 24h).")
    return "\n".join(lines)


# ---------------- seguimiento ----------------
def evaluate(op: dict, h1: pd.DataFrame) -> dict | None:
    after = h1[h1.index >= pd.Timestamp(op["abierta"]).floor("h")]
    d, sl, tp = op["dir"], op["sl"], op["tp"]
    for ts, row in after.iterrows():
        if (row["Low"] <= sl) if d == 1 else (row["High"] >= sl):
            return {"resultado": "Stop", "salida": sl, "cerrada": (ts + pd.Timedelta("1h")).isoformat()}
        if (row["High"] >= tp) if d == 1 else (row["Low"] <= tp):
            return {"resultado": "Objetivo", "salida": tp, "cerrada": (ts + pd.Timedelta("1h")).isoformat()}
    return None


def evaluate_prueba(op: dict) -> dict | None:
    """Velas de 5m posteriores a la entrada. Donde el precio es aproximado, exige pasar el nivel por 10% del riesgo."""
    df = flow.bars_prueba(op)
    if df is None:
        return None
    d, sl, tp = op["dir"], op["sl"], op["tp"]
    x = 0.1 * abs(op["entry"] - op.get("sl0", op["sl"])) if op["pair"] in config.APROX else 0.0
    for ts, row in df.iterrows():
        end = {"cerrada": (ts + pd.Timedelta("5min")).isoformat()}
        if (row["Low"] <= sl - x) if d == 1 else (row["High"] >= sl + x):
            return {"resultado": "Stop", "salida": sl, **end}
        if (row["High"] >= tp + x) if d == 1 else (row["Low"] <= tp - x):
            return {"resultado": "Objetivo", "salida": tp, **end}
    return None


def close_fields(op: dict, exit_price: float) -> dict:
    risk = abs(op["entry"] - op.get("sl0", op["sl"]))
    return {"R": round((exit_price - op["entry"]) * op["dir"] / risk, 3),
            "usd": round(pnl_usd(op["pair"], op["dir"], op["entry"], exit_price, op["lots"]), 2)}


# ---------------- resumen de conducta ----------------
def summary(ops: list[dict], alerts: list[dict]) -> str:
    if not ops:
        return "📒 Bitácora vacía. Registra tus operaciones con /op (ejemplo: /op venta eurusd 1.08396 sl 1.08602 tp 1.08279 lote 0.01)."
    df = pd.DataFrame(ops)
    closed = df[df["resultado"].notna()] if "resultado" in df else df.iloc[0:0]
    lines = [f"📒 Tu bitácora: {len(df)} operaciones ({len(closed)} cerradas, {len(df) - len(closed)} abiertas)"]
    if len(closed):
        w = (closed["usd"] > 0).sum()
        lines.append(f"Ganadas {w} | Perdidas {len(closed) - w} | Resultado ${closed['usd'].sum():+,.2f} ({closed['R'].sum():+.1f}R)")
    sl_ref = df["sl0"].fillna(df["sl"]) if "sl0" in df else df["sl"]
    rr = (df["tp"] - df["entry"]).abs() / (df["entry"] - sl_ref).abs()
    lines.append(f"Relación riesgo/beneficio promedio que eliges: 1:{rr.mean():.2f} (la app usa 1:{config.STRATEGY['tp_r']:g})")
    seg = df[df["senal"].notna()] if "senal" in df else df.iloc[0:0]
    own = df[df["senal"].isna()] if "senal" in df else df
    for name, g in (("Siguiendo señales de la app", seg), ("Por tu cuenta", own)):
        gc = g[g["resultado"].notna()] if "resultado" in g else g.iloc[0:0]
        if len(g):
            txt = f"{len(g)} ops"
            if len(gc):
                txt += f", {100 * (gc['usd'] > 0).mean():.0f}% ganadas, {gc['R'].sum():+.1f}R"
            lines.append(f"• {name}: {txt}")
    if len(seg):
        slip = [(r["entry"] - r["senal"]["entry"]) * r["dir"] / abs(r["senal"]["entry"] - r["senal"]["sl"]) for _, r in seg.iterrows()]
        lines.append(f"Entrada promedio frente a la sugerida: {sum(slip) / len(slip):+.2f}R ({'peor' if sum(slip) > 0 else 'mejor o igual'})")
    taken = {(o["senal"]["pair"], o["senal"]["time"]) for o in ops if o.get("senal")}
    recent = [a for a in alerts if not a.get("bloqueada") and pd.Timestamp(a["time"]) >= pd.Timestamp(ops[0]["abierta"]) - pd.Timedelta(days=1)]
    if recent:
        skipped = [a for a in recent if (a["pair"], a["time"]) not in taken]
        sk_r = sum(a.get("R", 0) or 0 for a in skipped if a.get("resultado"))
        lines.append(f"Señales de la app desde tu primer registro: {len(recent)}, tomaste {len(recent) - len(skipped)}. "
                     f"Las que no tomaste dieron {sk_r:+.1f}R.")
    return "\n".join(lines)


# ---------------- ciclo principal (lo llama scan.py) ----------------
def register(op: dict, ops: list[dict], quien: str, when: pd.Timestamp, sig: dict | None) -> dict:
    op.setdefault("sl0", op["sl"])
    op.update({"id": max((o.get("id", 0) for o in ops), default=0) + 1, "quien": quien, "abierta": when.isoformat()})
    op["gain_usd"] = round(pnl_usd(op["pair"], op["dir"], op["entry"], op["tp"], op["lots"]), 2)
    op["loss_usd"] = round(pnl_usd(op["pair"], op["dir"], op["entry"], op["sl"], op["lots"]), 2)
    op["senal"] = {k: sig[k] for k in ("pair", "time", "entry", "sl", "tp")} if sig else None
    ops.append(op)
    return op


def close_now(op: dict, price: float, when, send) -> None:
    op.update({"resultado": "Manual", "salida": price, "cerrada": pd.Timestamp(when).isoformat(), **close_fields(op, price)})
    rate = flow.usdmxn()
    if not final_card(op, rate):
        send(f"🔒 Cerrada {op['pair']} en {price}: {op['usd'] * rate:+,.0f} pesos ({op['R']:+.2f}R)")


def find_alert(alerts: list[dict], key: str | None = None, msg_id=None) -> dict | None:
    for a in reversed(alerts):
        if a.get("bloqueada"):
            continue
        if msg_id is not None and a.get("msg_id") == msg_id:
            return a
        if key and f"{a['pair'].replace('/', '')}|{a['time'][:13]}" == key:
            return a
    return None


def run(alerts: list[dict], send, now: pd.Timestamp, h1_loader) -> None:
    state, ops = _load(STATE, {}), _load(JOURNAL, [])
    if state.get("menu") != 2:
        try:
            requests.post(f"https://api.telegram.org/bot{os.environ.get('TELEGRAM_TOKEN')}/setMyCommands", timeout=10, json={"commands": [
                {"command": "nueva", "description": "➕ Nueva operación con botones"},
                {"command": "op", "description": "Registrar: compra usdjpy 161.72 161.55 162.03"},
                {"command": "sl", "description": "Moví mi stop: /sl usdjpy 161.90"},
                {"command": "tp", "description": "Moví mi objetivo: /tp usdjpy 162.50"},
                {"command": "cerrar", "description": "La cerré: /cerrar usdjpy 161.95"},
                {"command": "mis", "description": "Cómo voy"}]})
            state["menu"] = 2
        except Exception:
            pass
    for c in fetch_commands(state):
        kind = c.get("kind", "comando")
        if kind == "boton" and c["text"].startswith("g|"):
            flow.handle(c, ops, alerts, _load(DATA / "setups_log.json", []), now,
                        lambda op, who, when, sig: register(op, ops, who, when, sig), h1_loader,
                        lambda op, price, when: close_now(op, price, when, send))
            continue
        if kind == "boton":
            action, _, key = c["text"].partition("|")
            if action == "st":
                pair_k, _, vela = key.partition("|")
                s = next((x for x in reversed(_load(DATA / "setups_log.json", []))
                          if x["pair"].replace("/", "") == pair_k and str(x["vela"])[:16] == vela), None)
                if not s:
                    answer_button(c["cb_id"], "No encontré esa alerta.")
                    continue
                if any(o.get("setup_vela") == s["vela"] and o["pair"] == s["pair"] and o["quien"] == c["quien"] for o in ops):
                    answer_button(c["cb_id"], "Ya estaba registrada.")
                    continue
                op = {"pair": s["pair"], "dir": s["side"], "entry": round(s["entry"], 5), "sl": round(s["sl"], 5),
                      "tp": round(s["tp"], 5), "lots": 0.01, "setup_vela": s["vela"],
                      "grupo": "intradia_1h" if s.get("setup", "").startswith("1h") else "intradia_15m"}
                register(op, ops, c["quien"], max(c["date"], now - pd.Timedelta(minutes=10)), None)
                answer_button(c["cb_id"], "Registrada ✅")
                send(describe_op(op))
                continue
            a = find_alert(alerts, key=key)
            if not a:
                answer_button(c["cb_id"], "No encontré esa alerta.")
                continue
            if action == "o":
                answer_button(c["cb_id"], "Responde a la alerta con tus precios.")
                d = decimals(a["pair"])
                send(f"✏️ {c['quien']}: para registrar {a['pair']} con tus precios, RESPONDE a la alerta "
                     f"(mantén presionado el mensaje → Responder) con entrada, stop, objetivo y lote, en ese orden.\n"
                     f"Ejemplo: {a['entry']:.{d}f} {a['sl']:.{d}f} {a['tp']:.{d}f} {a.get('lots', 0.01):.2f}\n"
                     f"Solo cambia los números que sean distintos.")
                continue
            if any(o.get("senal") and o["senal"]["time"] == a["time"] and o["senal"]["pair"] == a["pair"]
                   and o["quien"] == c["quien"] for o in ops):
                answer_button(c["cb_id"], "Ya estaba registrada.")
                continue
            op = {"pair": a["pair"], "dir": a["signal"], "entry": a["entry"], "sl": a["sl"], "tp": a["tp"],
                  "lots": a.get("lots", 0.01)}
            register(op, ops, c["quien"], max(c["date"], now - pd.Timedelta(minutes=10)), a)
            answer_button(c["cb_id"], "Registrada ✅")
            send(describe_op(op))
            continue
        if kind == "respuesta":
            a = find_alert(alerts, msg_id=c["reply_id"])
            extra = {}
            if not a:
                s = next((x for x in _load(DATA / "setups_log.json", []) if x.get("msg_id") == c["reply_id"]), None)
                if not s:
                    continue  # respuesta a otro mensaje del bot: se ignora
                a = {"pair": s["pair"], "signal": s["side"], "entry": round(s["entry"], 5), "sl": round(s["sl"], 5),
                     "tp": round(s["tp"], 5), "lots": 0.01}
                extra = {"setup_vela": s["vela"],
                         "grupo": "intradia_1h" if s.get("setup", "").startswith("1h") else "intradia_15m"}
            op = parse_numbers(c["text"], a)
            if not op:
                if not re.search(r"\d", c["text"]):
                    continue  # comentario sin precios: se ignora
                send("No entendí tus precios. Responde a la alerta solo con tus 3 precios (entrada, stop y objetivo, en cualquier orden). Ejemplo: 1.08410 1.08602 1.08279")
                continue
            op.update(extra)
            register(op, ops, c["quien"], c["date"], None if extra else a)
            send(describe_op(op))
            continue
        cmd = c["text"].split()[0].split("@")[0].lower()
        if not cmd.startswith("/"):
            cmd = "/cerrar" if cmd.startswith("cerr") else "/nueva" if cmd.startswith(("nueva", "➕")) else "/op"
        if cmd == "/nueva":
            flow.new_menu(c["quien"], c.get("uid", ""), reply_to=c.get("msg_id"))
            continue
        if cmd == "/op":
            op = parse_op(c["text"])
            if not op:
                send("No entendí la operación. Escríbela así (precios en cualquier orden, lote opcional):\ncompra usdjpy 161.72 161.55 162.03 0.02\n(entrada, stop y objetivo)")
                continue
            register(op, ops, c["quien"], c["date"], match_signal(op, alerts, c["date"]))
            send(describe_op(op))
        elif cmd == "/cerrar":
            words = c["text"].lower().split()[1:]
            pair = next((ALIASES[w] for w in words if w in ALIASES), None)
            price = next((float(w) for w in words if re.fullmatch(r"\d+(\.\d+)?", w)), None)
            target = next((o for o in reversed(ops) if o["pair"] == pair and not o.get("resultado")), None)
            if not target or price is None:
                send("Para cerrar a mano: /cerrar eurusd 1.0830 (par y precio de salida)")
                continue
            close_now(target, price, c["date"], send)
        elif cmd in ("/sl", "/tp"):
            words = c["text"].lower().split()[1:]
            pair = next((ALIASES[w] for w in words if w in ALIASES), None)
            price = next((float(w) for w in words if re.fullmatch(r"\d+(\.\d+)?", w)), None)
            target = next((o for o in reversed(ops) if o["pair"] == pair and not o.get("resultado")), None)
            if not target or price is None:
                send(f"Para mover tu {cmd[1:].upper()}: {cmd} usdjpy 161.90 (par y nuevo precio)")
                continue
            if cmd == "/sl":
                target.setdefault("sl0", target["sl"])
                target["sl"] = price
            else:
                target["tp"] = price
            send(f"✏️ {target['pair']}: {cmd[1:].upper()} actualizado a {price}. Sigo vigilando la operación.")
        elif cmd in ("/mis", "/bitacora", "/resumen"):
            send(summary(ops, alerts))

    # seguir operaciones abiertas
    for op in ops:
        if op.get("resultado"):
            continue
        if op["pair"] in config.PRUEBA:
            try:
                res = evaluate_prueba(op)
            except Exception as exc:
                print(f"[aviso] bitácora en prueba: {type(exc).__name__}")
                continue
            if res:
                op.update(res)
                op.update(close_fields(op, res["salida"]))
                final_card(op, flow.usdmxn())
                send(f"{'✅' if op['usd'] > 0 else '❌'} Tu operación en {flow.name(op['pair'])} ({op['quien']}) tocó {res['resultado'].lower()}: "
                     f"{op['usd'] * flow.usdmxn():+,.0f} pesos ({op['R']:+.2f}R)"
                     + ("\n⚠️ Precio aproximado: confírmalo en FxPro." if op["pair"] in config.APROX else ""))
            continue
        try:
            h1 = h1_loader(config.PAIRS.get(op["pair"]) or config.EXTRA_YF[op["pair"]])
            if op["pair"].startswith("XAU"):  # el oro de Yahoo es futuro; las ops se guardan en precio de contado
                off = flow.gold_offset() or op.get("offset", 0.0)
                h1 = h1.copy()
                h1[["Open", "High", "Low", "Close"]] = h1[["Open", "High", "Low", "Close"]] - off
            res = evaluate(op, h1)
        except Exception as exc:
            print(f"[aviso] bitácora {op['pair']}: {exc}")
            continue
        if res:
            op.update(res)
            op.update(close_fields(op, res["salida"]))
            icon = "✅" if op["usd"] > 0 else "❌"
            final_card(op, flow.usdmxn())
            send(f"{icon} Tu operación {op['pair']} ({op['quien']}) tocó {res['resultado'].lower()}: "
                 f"{op['usd'] * flow.usdmxn():+,.0f} pesos ({op['R']:+.2f}R)")

    # resumen de conducta cada 14 días
    last = pd.Timestamp(state.get("ultimo_resumen", "2000-01-01T00:00:00+00:00"))
    if ops and now - last >= REPORT_EVERY and now - pd.Timestamp(ops[0]["abierta"]) >= pd.Timedelta(days=7):
        send("🗓️ Resumen de 2 semanas\n" + summary(ops, alerts))
        state["ultimo_resumen"] = now.isoformat()

    _save(JOURNAL, ops)
    _save(STATE, state)
