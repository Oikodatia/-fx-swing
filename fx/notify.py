"""Envío de alertas al celular por Telegram (gratis)."""
import hashlib
import os

import requests

from . import config
from .risk import trade_money


def decimals(pair: str) -> int:
    if pair in config.PRUEBA:
        return 3 if pair.startswith("BRN") else 1
    if "XAU" in pair:
        return 2
    return 3 if "JPY" in pair else 4 if "MXN" in pair else 5


def format_alert(pair: str, info: dict, news_note: str = "") -> str:
    d = decimals(pair)
    side = "🟢 COMPRA" if info["signal"] == 1 else "🔴 VENTA"
    return (
        f"{side} {pair}\n"
        f"Entrada: {info['entry']:.{d}f}\n"
        f"Stop: {info['sl']:.{d}f}\n"
        f"Objetivo: {info['tp']:.{d}f}\n"
        f"{tiers_block(pair, info)}"
        f"Tendencia: {info['trend']} | RSI {info['rsi']:.0f}\n"
        f"Vela {config.STRATEGY['timeframe']} cerrada: {info['time'][:16].replace('T', ' ')} UTC\n"
        + (f"{news_note}\n" if news_note else "")
        + context_lines(pair, info)
        + "Revisa el precio actual en tu plataforma antes de entrar.\n\n"
        + "📲 ¿Entraste? Toca el botón: eliges tu lote y te llega tu tarjeta de gestión."
    )


TIERS_MXN = (100, 1000, 5000)


def tiers_block(pair: str, info: dict) -> str:
    """Lote, pérdida y ganancia en pesos para cuentas de 100, 1,000 y 5,000 pesos."""
    fx = info.get("_usdmxn") or 19.5
    risk_pct = config.ACCOUNT["risk_pct"]
    lines = ["💰 Según tu saldo (pesos):"]
    for cap in TIERS_MXN:
        m = trade_money(pair, info["signal"], info["entry"], info["sl"], info["tp"], cap / fx, risk_pct)
        loss, gain = abs(m["loss_sl"]) * fx, m["gain_tp"] * fx
        pct = 100 * loss / cap
        if pct <= 2:
            tag = "✅"
        elif pct <= 5:
            tag = "⚠️ riesgo alto"
        else:
            tag = "❌ no conviene, arriesgas demasiado"
        lines.append(f"• ${cap:,} → {m['lots']:.2f} lotes: pierdes ${loss:,.0f} ({pct:.0f}% de tu cuenta) o ganas ${gain:,.0f}  {tag}")
    return "\n".join(lines) + "\n"


def context_lines(pair: str, info: dict) -> str:
    """Contexto para decidir con más certeza: historial del par, avisos de riesgo y precio límite de entrada."""
    d, s = decimals(pair), info["signal"]
    out = []
    h = info.get("_hist")
    if h and h.get("operaciones"):
        out.append(f"📊 Historial en {pair} (desde 2022): {h['operaciones']} ops, acierta {h['acierto_pct']:.0f}%, "
                   f"factor {h['factor_beneficio']}, {h['R_total']:+.0f}R")
    if (s == 1 and info["rsi"] >= 75) or (s == -1 and info["rsi"] <= 25):
        out.append(f"⚠️ Precio muy estirado (RSI {info['rsi']:.0f}): más riesgo de rebote en contra; considera la mitad del lote.")
    if pair == "USD/JPY" and s == 1 and info["entry"] >= 158:
        out.append("⚠️ USD/JPY en zona de posible intervención de Japón: puede caer de golpe.")
    risk = abs(info["entry"] - info["sl"])
    limit = info["entry"] + s * 0.2 * risk  # más allá, la relación baja de 1:1.5 con el mismo stop y objetivo
    out.append(f"⏱️ Si te llega tarde: entra solo si el precio no ha pasado de {limit:.{d}f}. Más allá ya no conviene.")
    return "".join(line + "\n" for line in out)


def send_telegram(text: str, buttons: list[list[dict]] | None = None) -> int | None:
    """Manda un mensaje (con botones opcionales). Devuelve el id del mensaje o None si falló."""
    token = os.environ.get("TELEGRAM_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("[aviso] Falta TELEGRAM_TOKEN o TELEGRAM_CHAT_ID; mensaje no enviado:\n" + text)
        return None
    body = {"chat_id": chat_id, "text": text}
    if buttons:
        body["reply_markup"] = {"inline_keyboard": buttons}
    resp = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json=body, timeout=20)
    if not resp.ok:
        print(f"[error] Telegram respondió {resp.status_code}: {resp.text}")
        return None
    return resp.json().get("result", {}).get("message_id")


def alert_buttons(pair: str, time: str) -> list[list[dict]]:
    key = f"{pair.replace('/', '')}|{time[:13]}"
    return [[{"text": "📲 Entré", "callback_data": f"g|e|S|{pair.replace('/', '')}|{time[:13]}"}]]


# ---------------- canal de suscriptores ----------------
_CANAL = []


def channel_id() -> str | None:
    """Id del canal conectado con /conectar (lo guarda el worker). None si no hay canal."""
    if not _CANAL:
        url, token = os.environ.get("WORKER_URL", "").strip().rstrip("/"), os.environ.get("TELEGRAM_TOKEN", "").strip()
        val = None
        if url and token:
            key = hashlib.sha256(f"botones-fx|{token}".encode()).hexdigest()
            for _ in range(2):
                try:
                    r = requests.get(f"{url}/canal", headers={"Authorization": f"Bearer {key}"}, timeout=15)
                    r.raise_for_status()
                    val = r.json().get("canal")
                    break
                except Exception as exc:
                    print(f"[canal] no se pudo consultar: {type(exc).__name__}")
        _CANAL.append(val)
    return _CANAL[0]


def _to_channel(text: str, reply_to=None) -> int | None:
    body = {"chat_id": channel_id(), "text": text}
    if reply_to:
        body["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
    try:
        r = requests.post(f"https://api.telegram.org/bot{os.environ['TELEGRAM_TOKEN']}/sendMessage", json=body, timeout=20).json()
        if not r.get("ok"):
            print(f"[canal] Telegram respondió: {r.get('description')}")
        return (r.get("result") or {}).get("message_id")
    except Exception as exc:
        print(f"[canal] no se pudo publicar: {type(exc).__name__}")
        return None


def publish_signal(text: str) -> int | None:
    """Copia de la señal para suscriptores: sin lo que solo funciona en el grupo (botón y tarjeta)."""
    if not channel_id():
        return None
    lines = [ln for ln in text.split("\n") if not ln.startswith("📲")]
    return _to_channel("\n".join(lines).strip() + "\n\n⚠️ Operar tiene riesgo; los datos históricos no garantizan resultados.")


def publish_result(pair: str, side: int, result: str, r: float, reply_to) -> None:
    """Resultado, gane o pierda, como respuesta a la señal publicada."""
    if not reply_to or not channel_id():
        return
    how = {"Stop": "tocó el stop", "SL": "tocó el stop", "Objetivo": "llegó al objetivo", "TP": "llegó al objetivo",
           "Tiempo": "cerró por tiempo"}.get(result, result)
    _to_channel(f"{'✅' if r > 0 else '❌'} RESULTADO · {pair} · {'COMPRA' if side > 0 else 'VENTA'}\n"
                f"{how[0].upper() + how[1:]}: {r:+.2f}R\n(1R = lo que arriesgaste en la operación)", reply_to)
