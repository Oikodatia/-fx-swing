"""Escáner: lo ejecuta GitHub Actions (cada 15 minutos vía cron-job.org).

0. Guarda las velas de 1h en data/candles (historial que crece con el tiempo).

1. Revisa los pares y, si hay una señal nueva en la última vela cerrada, manda alerta a Telegram.
2. Filtros: noticias fuertes y límite por correlación (misma apuesta contra/a favor del dólar).
3. Sigue cada alerta enviada hasta que toca stop u objetivo y guarda el resultado real
   en data/alerts.json (para comparar contra la prueba histórica en la app).
4. Una vez al mes corre review.py y manda el resumen a Telegram.
"""
import json
import os
import sys
from pathlib import Path

import pandas as pd

from fx import config, flow, journal, news, risk, store
from fx.backtest import run_backtest, stats
from fx.backtest import costs, open_trade
from fx.data import download, drop_open_candle, load_pair
from fx.notify import alert_buttons, format_alert, publish_result, publish_signal, send_telegram
from fx.strategy import add_indicators, latest_signal

ALERTS_FILE = Path(__file__).parent / "data" / "alerts.json"
STATUS_FILE = Path(__file__).parent / "data" / "status.json"


_MXN = []


def usd_mxn() -> float:
    """Tipo de cambio dólar/peso del día (para mostrar montos en pesos)."""
    if not _MXN:
        try:
            _MXN.append(float(download("MXN=X", "1d", "5d")["Close"].iloc[-1]))
        except Exception as exc:
            print(f"[aviso] tipo de cambio: {exc}")
            _MXN.append(19.5)
    return _MXN[0]


def load_json(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def usd_side(pair: str, direction: int) -> int:
    """+1 = apuesta a favor del dólar, -1 = en contra."""
    return config.USD_SIDE.get(pair, 0) * direction


def evaluate_alert(df: pd.DataFrame, a: dict, pair: str) -> dict | None:
    """Resultado real de una alerta enviada (None si sigue abierta)."""
    tf = pd.Timedelta(config.STRATEGY["timeframe"])
    entry_time = pd.Timestamp(a["time"]) + tf  # se entra al abrir la vela siguiente a la señal
    after = df[df.index >= entry_time]
    d, entry, sl, tp = a["signal"], a["entry"], a["sl"], a["tp"]
    risk = abs(entry - sl)
    if risk <= 0:
        return None
    exit_price = reason = exit_time = None
    for k, (ts, row) in enumerate(after.iterrows()):
        if k >= config.STRATEGY["max_bars"]:
            exit_price, reason, exit_time = after["Close"].iloc[k - 1], "Tiempo", after.index[k - 1] + tf
            break
        hit_sl = row["Low"] <= sl if d == 1 else row["High"] >= sl
        hit_tp = row["High"] >= tp if d == 1 else row["Low"] <= tp
        if hit_sl:
            exit_price, reason, exit_time = sl, "Stop", ts + tf
            break
        if hit_tp:
            exit_price, reason, exit_time = tp, "Objetivo", ts + tf
            break
    if exit_price is None:
        return None
    c = costs(pair)
    nights = (exit_time - entry_time).total_seconds() / 86400
    r = (exit_price - entry) * d / risk - c["spread"] / risk - c["swap_per_day"] * nights / risk
    return {"resultado": reason, "R": round(float(r), 3), "cerrada": exit_time.isoformat()}


def main() -> int:
    if os.environ.get("PRUEBA", "").lower() == "true":
        ok = send_telegram("✅ Prueba: las alertas de Señales Forex Swing llegan a este chat.")
        print("Mensaje de prueba enviado" if ok else "No se pudo enviar el mensaje de prueba")
    # Guardar velas para ir acumulando historial (1 vez al día por par)
    saved = store.update_all()
    print("Velas guardadas: " + ", ".join(f"{p} {n}" for p, n in saved.items()))

    alerts = load_json(ALERTS_FILE, [])
    sent_keys = {(a["pair"], a["time"]) for a in alerts}
    now = pd.Timestamp.now(tz="UTC")
    use_news = news.enabled()
    events = news.fetch_events() if use_news else None
    print(f"Filtro de noticias: {'ACTIVADO' if use_news else 'desactivado'}"
          + ("" if not use_news else f" ({'calendario no disponible' if events is None else str(len(events)) + ' noticias fuertes esta semana'})"))

    try:
        flow.update_gold_offset()
    except Exception as exc:
        print(f"[aviso] contado del oro: {exc}")

    # 1) Datos y estado de cada par
    frames, status, errors = {}, {}, 0
    tf = config.STRATEGY["timeframe"]
    period = {"1h": "60d", "4h": "120d", "1d": "2y"}[tf]
    for pair, symbol in config.PAIRS.items():
        try:
            df = add_indicators(drop_open_candle(load_pair(symbol, period=period)))
        except Exception as exc:  # un par con error no detiene a los demás
            print(f"[error] {pair}: {exc}")
            errors += 1
            continue
        if pair == "USD/JPY":
            risk.set_usdjpy(float(df["Close"].iloc[-1]))  # para pasar EUR/JPY a dólares
        info = latest_signal(df)
        abierta = open_trade(df)
        info["en_operacion"] = abierta is not None
        frames[pair] = df
        status[pair] = info
        status[pair]["_abierta_dir"] = (1 if abierta["direccion"] == "Compra" else -1) if abierta else 0
        print(f"{pair}: tendencia {info['trend']}, RSI {info['rsi']:.1f}, señal {info['signal']}, operación abierta: {info['en_operacion']}")

    # operaciones abiertas por lado del dólar (para el límite por correlación)
    open_sides = {p: usd_side(p, s["_abierta_dir"]) for p, s in status.items() if s["_abierta_dir"]}

    # 2) Señales nuevas
    for pair, info in status.items():
        if info["signal"] == 0 or (pair, info["time"]) in sent_keys:
            continue
        if info["en_operacion"]:
            print(f"   {pair}: señal ignorada, ya hay una operación abierta en el par")
            continue
        side = usd_side(pair, info["signal"])
        same = [p for p, s in open_sides.items() if s == side and p != pair]
        block = news.blocking(events, pair, now) if use_news else None
        record = {"pair": pair, **{k: v for k, v in info.items() if not k.startswith("_")}}
        if block is not None and not block.empty:
            record["bloqueada"] = f"noticia: {news.describe(block)}"
            print(f"   {pair}: señal bloqueada por noticia")
        elif side != 0 and len(same) >= config.MAX_SAME_USD_SIDE:
            record["bloqueada"] = f"correlación: ya hay {len(same)} operaciones con la misma apuesta al dólar ({', '.join(same)})"
            print(f"   {pair}: señal bloqueada por correlación con {same}")
        else:
            notes = []
            if use_news:
                up = news.describe(news.upcoming(events, pair, now))
                if up:
                    notes.append(f"⚠️ Noticia fuerte próxima: {up}")
            if same:
                notes.append(f"⚠️ Correlacionada con {', '.join(same)} (misma apuesta al dólar): considera usar la mitad del lotaje")
            info["_usdmxn"] = usd_mxn()
            try:  # historial del par para dar contexto en la alerta
                h4 = add_indicators(store.history(config.PAIRS[pair], config.STRATEGY["timeframe"]))
                info["_hist"] = stats(run_backtest(h4, **costs(pair)))
            except Exception as exc:
                print(f"[aviso] historial de {pair}: {exc}")
            pub = dict(info)
            if pair.startswith("XAU"):  # la señal sale del futuro: se publica en precio de contado, como en FxPro
                off = flow.gold_offset()
                for k in ("entry", "sl", "tp"):
                    pub[k] = info[k] - off
                if not off:
                    notes.append("⚠️ Oro: precios del futuro; en tu plataforma pueden estar unos dólares más abajo. Usa las distancias, no los precios exactos.")
            record["msg_id"] = send_telegram(format_alert(pair, pub, "\n".join(notes)), alert_buttons(pair, info["time"]))
            record["lots"] = 0.01
            try:
                record["canal_id"] = publish_signal(format_alert(pair, pub, "\n".join(notes)))
            except Exception as exc:
                print(f"[canal] {pair}: {exc}")
            open_sides[pair] = side
        alerts.append(record)
        sent_keys.add((pair, info["time"]))

    # 3) Resultados reales de alertas enviadas
    for a in alerts:
        if a.get("bloqueada") or a.get("resultado") or a["pair"] not in frames:
            continue
        res = evaluate_alert(frames[a["pair"]], a, a["pair"])
        if res:
            a.update(res)
            publish_result(a["pair"], a["signal"], res["resultado"], res["R"], a.get("canal_id"))
            print(f"   Resultado {a['pair']} {a['time'][:16]}: {res['resultado']} ({res['R']:+.2f} R)")

    ALERTS_FILE.parent.mkdir(exist_ok=True)
    ALERTS_FILE.write_text(json.dumps(alerts[-500:], indent=2))
    STATUS_FILE.write_text(json.dumps({p: {k: v for k, v in s.items() if not k.startswith("_")} for p, s in status.items()}, indent=2))

    # 4) Bitácora: comandos /op /cerrar /mis desde Telegram, seguimiento y resumen cada 14 días
    cache = {}

    def h1_loader(symbol):
        if symbol not in cache:
            cache[symbol] = store.history(symbol, "1h")
        return cache[symbol]

    try:
        journal.run(alerts, send_telegram, now, h1_loader)
    except Exception as exc:
        print(f"[aviso] La bitácora falló: {exc}")

    # 4b) Setups de alta probabilidad (prueba en demo)
    try:
        from fx import setups_live
        setups_live.run(send_telegram, now)
    except Exception as exc:
        print(f"[aviso] Setups falló: {exc}")
    try:  # señales en prueba: Nasdaq, Brent y Bitcoin
        from fx import observacion
        observacion.run(send_telegram, now, usd_mxn())
    except Exception as exc:
        print(f"[aviso] Observación falló: {type(exc).__name__}")

    # 4c) Mensaje diario de sistema activo (8 am México)
    try:
        from fx import heartbeat
        heartbeat.run(send_telegram, now)
    except Exception as exc:
        print(f"[aviso] Mensaje diario falló: {exc}")

    # 4d) Gestión de operaciones abiertas (cuándo mover el stop o cerrar)
    try:
        from fx import manager
        manager.run(send_telegram, now, usd_mxn())
    except Exception as exc:
        print(f"[aviso] Gestión falló: {exc}")

    # 5) Revisión mensual automática (o forzada con REVISION=true)
    import review
    if os.environ.get("REVISION", "").lower() == "true" or review.is_due(now):
        try:
            review.main()
        except Exception as exc:
            print(f"[aviso] La revisión mensual falló: {exc}")
    return 1 if errors == len(config.PAIRS) else 0


if __name__ == "__main__":
    sys.exit(main())
