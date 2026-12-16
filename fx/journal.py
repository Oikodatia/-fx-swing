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
import json
import os
import re
from pathlib import Path

import pandas as pd
import requests

from . import config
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
def fetch_commands(state: dict) -> list[dict]:
    token, chat = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return []
    try:
        r = requests.get(f"https://api.telegram.org/bot{token}/getUpdates",
                         params={"offset": state.get("offset", 0), "timeout": 0}, timeout=20)
        updates = r.json().get("result", [])
    except Exception as exc:
        print(f"[aviso] No se pudieron leer comandos de Telegram: {exc}")
        return []
    out = []
    for u in updates:
        state["offset"] = max(state.get("offset", 0), u["update_id"] + 1)
        cq = u.get("callback_query")
        if cq:  # toque en un botón de una alerta
            if str(cq.get("message", {}).get("chat", {}).get("id")) == str(chat):
                out.append({"kind": "boton", "text": cq.get("data", ""), "cb_id": cq["id"],
                            "date": pd.Timestamp(cq["message"]["date"], unit="s", tz="UTC"),
                            "quien": cq.get("from", {}).get("first_name", "?")})
            continue
        m = u.get("message") or u.get("edited_message") or {}
        text = (m.get("text") or "").strip()
        if str(m.get("chat", {}).get("id")) != str(chat):
            continue  # solo se acepta el grupo configurado
        reply = m.get("reply_to_message") or {}
        item = {"text": text, "date": pd.Timestamp(m["date"], unit="s", tz="UTC"),
                "quien": m.get("from", {}).get("first_name", "?")}
        if reply.get("from", {}).get("is_bot") and not text.startswith("/"):
            out.append({**item, "kind": "respuesta", "reply_id": reply.get("message_id")})
        elif text.startswith("/"):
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
    """Respuesta a una alerta: 'entrada stop objetivo lote' (lo que falte se toma de la alerta)."""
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
                free.append(v)
    for k in ("entry", "sl", "tp", "lots"):
        if k not in labeled and free:
            labeled[k] = free.pop(0)
    if not labeled:
        return None
    op = {"pair": alert["pair"], "dir": alert["signal"], "entry": labeled.get("entry", alert["entry"]),
          "sl": labeled.get("sl", alert["sl"]), "tp": labeled.get("tp", alert["tp"]),
          "lots": labeled.get("lots", alert.get("lots", 0.01))}
    d = op["dir"]
    if (op["sl"] - op["entry"]) * d >= 0 or (op["tp"] - op["entry"]) * d <= 0:
        return None
    return op


def parse_op(text: str) -> dict | None:
    words = re.split(r"[\s,]+", text.lower().replace("@", " @"))
    words = [w for w in words[1:] if not w.startswith("@")]
    d = 1 if any(w in ("compra", "buy", "long") for w in words) else -1 if any(w in ("venta", "sell", "short") for w in words) else 0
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
                free.append(v)
    for k in ("entry", "sl", "tp", "lots"):
        if k not in labeled and free:
            labeled[k] = free.pop(0)
    if not d or not pair or not all(k in labeled for k in ("entry", "sl", "tp")):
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
    op.update({"id": len(ops) + 1, "quien": quien, "abierta": when.isoformat()})
    op["gain_usd"] = round(pnl_usd(op["pair"], op["dir"], op["entry"], op["tp"], op["lots"]), 2)
    op["loss_usd"] = round(pnl_usd(op["pair"], op["dir"], op["entry"], op["sl"], op["lots"]), 2)
    op["senal"] = {k: sig[k] for k in ("pair", "time", "entry", "sl", "tp")} if sig else None
    ops.append(op)
    return op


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
    for c in fetch_commands(state):
        kind = c.get("kind", "comando")
        if kind == "boton":
            action, _, key = c["text"].partition("|")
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
            if not a:
                continue  # respuesta a otro mensaje del bot: se ignora
            op = parse_numbers(c["text"], a)
            if not op:
                if not re.search(r"\d", c["text"]):
                    continue  # comentario sin precios: se ignora
                send("No entendí tus precios. Responde a la alerta con: entrada stop objetivo lote (ejemplo: 1.08410 1.08602 1.08279 0.01)")
                continue
            register(op, ops, c["quien"], c["date"], a)
            send(describe_op(op))
            continue
        cmd = c["text"].split()[0].split("@")[0].lower()
        if cmd == "/op":
            op = parse_op(c["text"])
            if not op:
                send("No entendí la operación. Ejemplo: /op venta eurusd 1.08396 sl 1.08602 tp 1.08279 lote 0.01")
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
            target.update({"resultado": "Manual", "salida": price, "cerrada": c["date"].isoformat(), **close_fields(target, price)})
            send(f"🔒 Cerrada {target['pair']} en {price}: ${target['usd']:+,.2f} ({target['R']:+.2f}R)")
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
        try:
            res = evaluate(op, h1_loader(config.PAIRS.get(op["pair"]) or config.EXTRA_YF[op["pair"]]))
        except Exception as exc:
            print(f"[aviso] bitácora {op['pair']}: {exc}")
            continue
        if res:
            op.update(res)
            op.update(close_fields(op, res["salida"]))
            icon = "✅" if op["usd"] > 0 else "❌"
            send(f"{icon} Tu operación {op['pair']} ({op['quien']}) tocó {res['resultado'].lower()}: ${op['usd']:+,.2f} ({op['R']:+.2f}R)")

    # resumen de conducta cada 14 días
    last = pd.Timestamp(state.get("ultimo_resumen", "2000-01-01T00:00:00+00:00"))
    if ops and now - last >= REPORT_EVERY and now - pd.Timestamp(ops[0]["abierta"]) >= pd.Timedelta(days=7):
        send("🗓️ Resumen de 2 semanas\n" + summary(ops, alerts))
        state["ultimo_resumen"] = now.isoformat()

    _save(JOURNAL, ops)
    _save(STATE, state)
