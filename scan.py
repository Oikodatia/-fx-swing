"""Escáner: lo ejecuta GitHub Actions cada hora.

Revisa los pares, y si hay una señal nueva en la última vela cerrada,
manda alerta a Telegram y la guarda en data/alerts.json (historial para la app).
"""
import json
import os
import sys
from pathlib import Path

import pandas as pd

from fx import config, news
from fx.backtest import open_trade
from fx.data import drop_open_candle, load_pair
from fx.notify import format_alert, send_telegram
from fx.strategy import add_indicators, latest_signal

ALERTS_FILE = Path(__file__).parent / "data" / "alerts.json"
STATUS_FILE = Path(__file__).parent / "data" / "status.json"


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def main() -> int:
    if os.environ.get("PRUEBA", "").lower() == "true":
        ok = send_telegram("✅ Prueba: las alertas de Señales Forex Swing llegan a este chat.")
        print("Mensaje de prueba enviado" if ok else "No se pudo enviar el mensaje de prueba")
    alerts = load_json(ALERTS_FILE, [])
    sent_keys = {(a["pair"], a["time"]) for a in alerts}
    status, errors = {}, 0
    now = pd.Timestamp.now(tz="UTC")
    use_news = news.enabled()
    events = news.fetch_events() if use_news else None
    print(f"Filtro de noticias: {'ACTIVADO' if use_news else 'desactivado'}"
          + ("" if not use_news else f" ({'calendario no disponible' if events is None else str(len(events)) + ' noticias fuertes esta semana'})"))

    for pair, symbol in config.PAIRS.items():
        try:
            tf = config.STRATEGY["timeframe"]
            period = {"1h": "60d", "4h": "120d", "1d": "2y"}[tf]
            df = add_indicators(drop_open_candle(load_pair(symbol, period=period)))
            info = latest_signal(df)
        except Exception as exc:  # un par con error no detiene a los demás
            print(f"[error] {pair}: {exc}")
            errors += 1
            continue
        status[pair] = info
        print(f"{pair}: tendencia {info['trend']}, RSI {info['rsi']:.1f}, señal {info['signal']}")

        # igual que en la prueba histórica: no se abre otra operación si ya hay una abierta en el par
        info["en_operacion"] = open_trade(df) is not None
        if info["signal"] != 0 and info["en_operacion"]:
            print(f"   {pair}: señal ignorada, ya hay una operación abierta")
        if info["signal"] != 0 and not info["en_operacion"] and (pair, info["time"]) not in sent_keys:
            block = news.blocking(events, pair, now) if use_news else None
            if block is not None and not block.empty:
                print(f"   {pair}: señal bloqueada por noticia: {news.describe(block)}")
                alerts.append({"pair": pair, **info, "bloqueada": news.describe(block)})
            else:
                note = news.describe(news.upcoming(events, pair, now)) if use_news else ""
                send_telegram(format_alert(pair, info, note))
                alerts.append({"pair": pair, **info})
            sent_keys.add((pair, info["time"]))

    ALERTS_FILE.parent.mkdir(exist_ok=True)
    ALERTS_FILE.write_text(json.dumps(alerts[-500:], indent=2))
    STATUS_FILE.write_text(json.dumps(status, indent=2))
    return 1 if errors == len(config.PAIRS) else 0


if __name__ == "__main__":
    sys.exit(main())
