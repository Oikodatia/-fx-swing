"""Revisión mensual automática de la estrategia.

Usa todo el historial acumulado (data/candles) y los resultados reales de las alertas.
NUNCA cambia la estrategia sola: solo manda un resumen a Telegram y, si se cumplen
las DOS condiciones, propone un cambio para que el usuario decida.

Reglas para proponer un cambio:
  1. Deterioro real: con >= 30 operaciones reales cerradas su factor de beneficio es < 1.1,
     o la estrategia actual tiene factor < 1.0 en el periodo reciente (fuera de muestra).
  2. Alternativa claramente mejor: su factor fuera de muestra supera al actual en >= 0.2
     y no es peor dentro de muestra.
"""
import json
from pathlib import Path

import pandas as pd

from fx import config, store
from fx.backtest import costs, run_backtest
from fx.notify import send_telegram
from fx.strategy import add_indicators
from optimize import grid, summarize

OUT = Path(__file__).parent / "data"
LAST_FILE = OUT / "revision_ultima.txt"
IS_FRACTION = 0.7
MIN_IS_TRADES = 60
MIN_LIVE_TRADES = 30


def evaluate(data: dict, v: dict) -> dict:
    is_r, oos_r = [], []
    for pair, raw in data.items():
        df = add_indicators(raw, v)
        cut = df.index[int(len(df) * IS_FRACTION)]
        t = run_backtest(df, v, **costs(pair))
        if t.empty:
            continue
        is_r.append(t.loc[t["entrada_fecha"] < cut, "R"])
        oos_r.append(t.loc[t["entrada_fecha"] >= cut, "R"])
    s_is = summarize(pd.concat(is_r) if is_r else pd.Series(dtype=float))
    s_oos = summarize(pd.concat(oos_r) if oos_r else pd.Series(dtype=float))
    return {"is": s_is, "oos": s_oos}


def name(v: dict) -> str:
    base = (f"pullback RSI {v.get('rsi_long')}/{v.get('rsi_short')}" if v["family"] == "pullback"
            else f"ruptura {v.get('donchian')} velas")
    return f"{v.get('timeframe', '4h')} {base}, stop {v['sl_atr']} ATR, 1:{v['tp_r']:g}"


def live_stats() -> dict:
    try:
        alerts = json.loads((OUT / "alerts.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        alerts = []
    r = pd.Series([a["R"] for a in alerts if a.get("resultado") and not a.get("bloqueada")], dtype=float)
    return summarize(r)


def is_due(now: pd.Timestamp) -> bool:
    """Toca revisión si no se ha hecho en el mes actual."""
    try:
        return LAST_FILE.read_text().strip() != f"{now:%Y-%m}"
    except FileNotFoundError:
        return True


def main(send: bool = True) -> dict:
    now = pd.Timestamp.now(tz="UTC")
    data = {pair: store.history(sym, config.STRATEGY["timeframe"]) for pair, sym in config.PAIRS.items()}
    n_bars = min(len(d) for d in data.values())
    since = min(d.index[0] for d in data.values())

    current = {**config.STRATEGY}
    cur = evaluate(data, current)
    best_v, best = None, None
    for v in grid():
        if v["timeframe"] != config.STRATEGY["timeframe"]:
            continue
        res = evaluate(data, {**config.STRATEGY, **v})
        if res["is"]["n"] < MIN_IS_TRADES or res["is"]["pf"] is None:
            continue
        if best is None or res["is"]["pf"] > best["is"]["pf"]:
            best_v, best = {**config.STRATEGY, **v}, res
    live = live_stats()

    cur_oos = cur["oos"]["pf"] or 0
    deterioro = (live["n"] >= MIN_LIVE_TRADES and (live["pf"] or 0) < 1.1) or cur_oos < 1.0
    keys = ("family", "donchian", "rsi_long", "rsi_short", "sl_atr", "tp_r")
    same = best_v is not None and all(best_v.get(k) == current.get(k) for k in keys)
    mejor = (best is not None and not same
             and (best["oos"]["pf"] or 0) >= cur_oos + 0.2
             and (best["is"]["pf"] or 0) >= (cur["is"]["pf"] or 0))
    proponer = deterioro and mejor

    live_txt = (f"{live['n']} cerradas, acierto {live['acierto']}%, factor {live['pf']}" if live["n"]
                else "aún no hay operaciones cerradas")
    if live["n"] and live["n"] < MIN_LIVE_TRADES:
        live_txt += f" (se necesitan {MIN_LIVE_TRADES} para juzgar)"
    lines = [
        f"📋 Revisión mensual — {now.tz_convert('America/Mexico_City'):%d/%m/%Y}",
        f"Historial: {n_bars} velas de {config.STRATEGY['timeframe']} desde {since:%d/%m/%Y}",
        f"Estrategia actual ({name(current)}): factor {cur['is']['pf']} antes / {cur['oos']['pf']} periodo reciente",
        f"Resultados reales: {live_txt}",
    ]
    if best_v is not None and not same:
        lines.append(f"Mejor alternativa: {name(best_v)} — factor {best['is']['pf']} antes / {best['oos']['pf']} periodo reciente")
    if proponer:
        lines.append("⚠️ PROPUESTA DE CAMBIO: la estrategia actual muestra deterioro y la alternativa es claramente mejor. "
                     "No se aplica sola: revísala y decide.")
    else:
        motivo = "no hay deterioro" if not deterioro else "ninguna alternativa es claramente mejor"
        lines.append(f"✅ Se mantiene la estrategia actual ({motivo}).")
    text = "\n".join(lines)
    print(text)

    rev_dir = OUT / "revisiones"
    rev_dir.mkdir(parents=True, exist_ok=True)
    (rev_dir / f"{now:%Y-%m}.md").write_text(
        "# " + lines[0] + "\n\n" + "\n\n".join(lines[1:]) + "\n\n```\n"
        + json.dumps({"actual": current, "eval_actual": cur, "alternativa": best_v, "eval_alternativa": best,
                      "reales": live, "deterioro": deterioro, "alternativa_mejor": mejor, "propuesta": proponer},
                     indent=2, ensure_ascii=False, default=str) + "\n```\n")
    LAST_FILE.write_text(f"{now:%Y-%m}")
    if send:
        send_telegram(text)
    return {"propuesta": proponer, "texto": text}


if __name__ == "__main__":
    main()
