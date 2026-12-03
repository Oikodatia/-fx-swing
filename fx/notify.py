"""Envío de alertas al celular por Telegram (gratis)."""
import os

import requests

from . import config
from .risk import trade_money


def decimals(pair: str) -> int:
    if "XAU" in pair:
        return 2
    return 3 if "JPY" in pair else 4 if "MXN" in pair else 5


def format_alert(pair: str, info: dict, news_note: str = "") -> str:
    d = decimals(pair)
    side = "🟢 COMPRA" if info["signal"] == 1 else "🔴 VENTA"
    acc = config.ACCOUNT
    m = trade_money(pair, info["signal"], info["entry"], info["sl"], info["tp"], acc["capital"], acc["risk_pct"])
    return (
        f"{side} {pair}\n"
        f"Entrada: {info['entry']:.{d}f}\n"
        f"Stop: {info['sl']:.{d}f}\n"
        f"Objetivo: {info['tp']:.{d}f}\n"
        f"Lotaje sugerido: {m['lots']:.2f} lotes (cuenta ${acc['capital']:,.0f}, riesgo {acc['risk_pct']:g}%)\n"
        f"Si llega al objetivo: +${m['gain_tp']:,.2f} | Si toca el stop: -${abs(m['loss_sl']):,.2f}\n"
        f"Tendencia: {info['trend']} | RSI {info['rsi']:.0f}\n"
        f"Vela {config.STRATEGY['timeframe']} cerrada: {info['time'][:16].replace('T', ' ')} UTC\n"
        + (f"{news_note}\n" if news_note else "")
        + context_lines(pair, info)
        + "Revisa el precio actual en tu plataforma antes de entrar.\n\n"
        + "📝 ¿La tomaste? Regístrala para medir tus resultados:\n"
        + "• Con estos mismos precios: toca ✅ abajo.\n"
        + "• Con precios distintos: RESPONDE a este mensaje con tu entrada, stop, objetivo y lote, en ese orden.\n"
        + f"  Ejemplo: {info['entry']:.{d}f} {info['sl']:.{d}f} {info['tp']:.{d}f} {m['lots']:.2f}"
    )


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
    return [[{"text": "✅ La tomé con estos precios", "callback_data": f"t|{key}"}],
            [{"text": "✏️ Entré con otros precios", "callback_data": f"o|{key}"}]]
