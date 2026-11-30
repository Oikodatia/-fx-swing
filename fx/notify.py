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
        + (f"⚠️ Noticia fuerte próxima: {news_note}\n" if news_note else "")
        + "Revisa el precio actual en tu plataforma antes de entrar."
    )


def send_telegram(text: str) -> bool:
    token = os.environ.get("TELEGRAM_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("[aviso] Falta TELEGRAM_TOKEN o TELEGRAM_CHAT_ID; mensaje no enviado:\n" + text)
        return False
    resp = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": text},
        timeout=20,
    )
    if not resp.ok:
        print(f"[error] Telegram respondió {resp.status_code}: {resp.text}")
    return resp.ok
