"""Mensaje diario (8 am México): confirma que el sistema está activo y resume las señales de las últimas 24 h."""
import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
ALERTS = ROOT / "data" / "alerts.json"
SETUPS = ROOT / "data" / "setups_log.json"
STATE = ROOT / "data" / "heartbeat.json"
TZ = "America/Mexico_City"
HOUR = 8


def _load(p, default):
    try:
        return json.loads(p.read_text())
    except Exception:
        return default


def _fmt(t):
    return t.tz_convert(TZ).strftime("%d/%m %H:%M")


def summary(now):
    sig = []
    for a in _load(ALERTS, []):
        if a.get("bloqueada") or not a.get("time"):
            continue
        sig.append({"t": pd.Timestamp(a["time"]), "kind": "Swing", "pair": a["pair"],
                    "side": a.get("signal", 0), "res": a.get("resultado")})
    for a in _load(SETUPS, []):
        sig.append({"t": pd.Timestamp(a["entrada_t"]) + pd.Timedelta(hours=5), "kind": "🎯 Intradía", "pair": a["pair"],
                    "side": a.get("side", 0), "res": a.get("resultado")})
    sig.sort(key=lambda x: x["t"])
    day = [s for s in sig if s["t"] >= now - pd.Timedelta(hours=24)]
    lines = ["✅ Sistema activo · " + now.tz_convert(TZ).strftime("%d/%m/%Y"), ""]
    sw = sum(s["kind"] == "Swing" for s in day)
    it = len(day) - sw
    lines.append(f"Señales últimas 24 h: {len(day)} (swing {sw} · intradía {it})")
    for s in day:
        lines.append(f"• {s['kind']} {s['pair']} {'COMPRA' if s['side'] > 0 else 'VENTA'} · {_fmt(s['t'])}"
                     + (f" → {s['res']}" if s["res"] else ""))
    if not day and sig:
        s = sig[-1]
        lines.append(f"Última señal: {s['kind']} {s['pair']} {'COMPRA' if s['side'] > 0 else 'VENTA'} · {_fmt(s['t'])}")
    opened = [s for s in sig if s["kind"] == "Swing" and not s["res"]]
    if opened:
        lines.append("")
        lines.append("Swing abiertas: " + ", ".join(f"{s['pair']} {'↑' if s['side'] > 0 else '↓'}" for s in opened[-6:]))
    if not day:
        lines += ["", "Sin señales: ninguna cumplió los filtros. Es normal; el sistema sigue revisando cada 5 minutos."]
    return "\n".join(lines)


def run(send, now=None):
    now = now or pd.Timestamp.now(tz="UTC")
    local = now.tz_convert(TZ)
    state = _load(STATE, {})
    today = local.strftime("%Y-%m-%d")
    if local.hour < HOUR or state.get("last") == today:
        return
    send(summary(now))
    STATE.write_text(json.dumps({"last": today}))
