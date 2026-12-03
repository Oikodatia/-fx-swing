"""Validación de Turtle Soup con todo el historial guardado (data/candles, ~4.8 años) y costos reales.

Reglas para activarla, FIJADAS ANTES de ver resultados:
  1. Factor de beneficio >= 1.10 dentro de muestra (70% inicial) Y >= 1.10 fuera de muestra (30% final),
     con al menos 40 operaciones fuera de muestra.
  2. Walk-forward (elegir con el pasado, probar en el futuro, 6 bloques): factor de beneficio >= 1.05.
  3. Bootstrap: probabilidad de que la ganancia sea suerte < 5%.
Si pasa las 3, se guarda data/turtle_config.json con "activa": true. Si no, queda apagada.
"""
import itertools
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from fx import config, store
from fx.backtest import costs, run_backtest
from fx.data import resample_ohlc
from fx.strategy import add_indicators
from fx import turtle

OUT = Path(__file__).parent / "data"
RNG = np.random.default_rng(7)
SPLIT = 0.70
N_FOLDS = 6
MIN_IS = 60
TREND = len(sys.argv) > 1 and sys.argv[1] == "tendencia"   # versión a favor de la tendencia
SUF = "_tendencia" if TREND else ""


def pf(r) -> float | None:
    r = pd.Series(r, dtype=float)
    loss = -r[r <= 0].sum()
    return round(float(r[r > 0].sum() / loss), 2) if loss > 0 else None


def summ(r) -> dict:
    r = pd.Series(r, dtype=float)
    if r.empty:
        return {"n": 0, "acierto": None, "pf": None, "R_prom": None, "R_total": 0.0}
    return {"n": int(len(r)), "acierto": round(100 * float((r > 0).mean()), 1), "pf": pf(r),
            "R_prom": round(float(r.mean()), 3), "R_total": round(float(r.sum()), 1)}


def to_tf(h1: pd.DataFrame, tf: str) -> pd.DataFrame:
    if tf == "1h":
        return h1
    if tf == "4h":
        return resample_ohlc(h1, "4h")
    # día forex: de 22:00 a 22:00 UTC (cierre de Nueva York), sin fines de semana
    shifted = h1.copy()
    shifted.index = shifted.index + pd.Timedelta(hours=2)
    d = shifted.resample("1D").agg({"Open": "first", "High": "max", "Low": "min", "Close": "last"}).dropna()
    return d[d.index.dayofweek != 5]


def load() -> dict:
    data = {}
    for pair, sym in config.PAIRS.items():
        h1 = store.load_stored(sym)
        data[pair] = {tf: to_tf(h1, tf) for tf in ("1h", "4h", "1d")}
        print(pair, "velas 1h:", len(h1), "desde", h1.index[0].date())
    return data


def grid():
    for tf, confirm, tp_r, mb in itertools.product(("1h", "4h", "1d"), (False, True), (1.0, 1.5, 2.0, 3.0), (10, 20)):
        yield {"timeframe": tf, "lookback": 20, "min_age": 4, "confirm": confirm, "tp_r": tp_r, "max_bars": mb,
               "trend": TREND}


def run_variant(data: dict, p: dict) -> pd.DataFrame:
    rows = []
    for pair, frames in data.items():
        df = turtle.add_signals(frames[p["timeframe"]], p)
        t = turtle.backtest(df, p, **costs(pair))
        if not t.empty:
            t["pair"] = pair
            rows.append(t)
    if not rows:
        return pd.DataFrame(columns=["entrada_fecha", "R", "pair"])
    t = pd.concat(rows, ignore_index=True)
    t["entrada_fecha"] = pd.to_datetime(t["entrada_fecha"], utc=True)
    return t.sort_values("entrada_fecha").reset_index(drop=True)


def main() -> int:
    data = load()
    start = min(f["1h"].index[0] for f in data.values())
    end = max(f["1h"].index[-1] for f in data.values())
    cut = start + (end - start) * SPLIT
    edges = [start + (end - start) * k / N_FOLDS for k in range(N_FOLDS + 1)]

    variants, results = list(grid()), []
    for p in variants:
        t = run_variant(data, p)
        ins, oos = t[t["entrada_fecha"] < cut]["R"], t[t["entrada_fecha"] >= cut]["R"]
        results.append({"p": p, "t": t, "is": summ(ins), "oos": summ(oos), "all": summ(t["R"])})
        print(p, "IS", results[-1]["is"], "OOS", results[-1]["oos"], flush=True)

    # 1) elegir SOLO con datos dentro de muestra
    elig = [r for r in results if r["is"]["n"] >= MIN_IS]
    best = max(elig, key=lambda r: r["is"]["R_total"]) if elig else max(results, key=lambda r: r["is"]["R_total"])

    # 2) walk-forward
    wf_r, wf_rows = [], []
    for k in range(2, N_FOLDS + 1):
        lo, hi = edges[k - 1], edges[k]
        past = [(r, r["t"][r["t"]["entrada_fecha"] < lo]["R"]) for r in results]
        past = [(r, x) for r, x in past if len(x) >= 30] or [(r, r["t"][r["t"]["entrada_fecha"] < lo]["R"]) for r in results]
        pick = max(past, key=lambda z: z[1].sum())[0]
        fut = pick["t"][(pick["t"]["entrada_fecha"] >= lo) & (pick["t"]["entrada_fecha"] < hi)]["R"]
        wf_r.extend(fut.tolist())
        s = summ(fut)
        wf_rows.append(f"| {lo:%d/%m/%Y} – {hi:%d/%m/%Y} | {pick['p']['timeframe']} conf={pick['p']['confirm']} "
                       f"1:{pick['p']['tp_r']} {pick['p']['max_bars']}v | {s['n']} | {s['pf']} | {s['R_total']:+} |")
    wf = summ(wf_r)

    # 3) bootstrap del elegido
    r_all = best["t"]["R"].to_numpy()
    means = np.array([RNG.choice(r_all, len(r_all)).mean() for _ in range(10000)]) if len(r_all) else np.array([0.0])
    p_value = float((means <= 0).mean())

    ok1 = (best["is"]["pf"] or 0) >= 1.10 and (best["oos"]["pf"] or 0) >= 1.10 and best["oos"]["n"] >= 40
    ok2 = (wf["pf"] or 0) >= 1.05
    ok3 = p_value < 0.05
    activa = ok1 and ok2 and ok3

    # complemento: correlación mensual con la estrategia swing actual
    swing = []
    for pair, frames in data.items():
        st = run_backtest(add_indicators(frames["4h"]), **costs(pair))
        if not st.empty:
            swing.append(st)
    sw = pd.concat(swing) if swing else pd.DataFrame(columns=["entrada_fecha", "R"])
    sw_m = sw.set_index(pd.to_datetime(sw["entrada_fecha"], utc=True))["R"].resample("ME").sum()
    tu_m = best["t"].set_index("entrada_fecha")["R"].resample("ME").sum()
    both = pd.concat([sw_m, tu_m], axis=1, keys=["swing", "turtle"]).fillna(0)
    corr = round(float(both.corr().iloc[0, 1]), 2) if len(both) > 3 else None
    comb = both.sum(axis=1)
    worst_sw = round(float((both["swing"].cumsum() - both["swing"].cumsum().cummax()).min()), 1)
    worst_cb = round(float((comb.cumsum() - comb.cumsum().cummax()).min()), 1)

    bp = best["p"]
    L = [f"# Turtle Soup {'a favor de la tendencia (EMA 50/200)' if TREND else 'clásica'}: validación", "",
         f"Historia: {start:%d/%m/%Y} a {end:%d/%m/%Y}, {len(data)} pares, costos reales (spread + deslizamiento + swap).",
         f"Variantes probadas: {len(variants)} (1h/4h/1d, con y sin vela de confirmación, objetivo 1:1 a 1:3, cierre 10 o 20 velas).",
         "", "## Reglas fijadas antes de ver resultados",
         "1. Factor de beneficio ≥ 1.10 dentro y fuera de muestra (≥ 40 operaciones fuera).",
         "2. Walk-forward ≥ 1.05.", "3. Probabilidad de suerte < 5%.", "",
         "## Variante elegida (solo con el 70% inicial de los datos)",
         f"**{bp['timeframe']}**, barrido de {bp['lookback']} velas, confirmación={'sí' if bp['confirm'] else 'no'}, "
         f"objetivo 1:{bp['tp_r']}, cierre a {bp['max_bars']} velas.", "",
         "| Periodo | Operaciones | Acierto | Factor beneficio | R promedio | R total |", "|---|---|---|---|---|---|"]
    for name, s in (("Dentro de muestra", best["is"]), ("Fuera de muestra", best["oos"]), ("Todo", best["all"])):
        L.append(f"| {name} | {s['n']} | {s['acierto']}% | {s['pf']} | {s['R_prom']} | {s['R_total']:+} |")
    L += ["", "Por par (todo el periodo):", "", "| Par | Operaciones | Acierto | Factor beneficio | R total |", "|---|---|---|---|---|"]
    for pair, g in best["t"].groupby("pair"):
        s = summ(g["R"])
        L.append(f"| {pair} | {s['n']} | {s['acierto']}% | {s['pf']} | {s['R_total']:+} |")
    L += ["", "## Walk-forward", "", "| Bloque probado | Variante elegida con el pasado | Operaciones | Factor beneficio | R |",
          "|---|---|---|---|---|", *wf_rows, f"| **Total** | | {wf['n']} | **{wf['pf']}** | {wf['R_total']:+} |", "",
          f"Probabilidad de que la ganancia sea suerte (bootstrap): **{p_value:.1%}**", "",
          "## Como complemento de la estrategia swing",
          f"- Correlación mensual con swing: {corr} (cerca de 0 o negativa = se complementan).",
          f"- Peor caída mensual acumulada: solo swing {worst_sw}R; swing + Turtle Soup {worst_cb}R.", "",
          "## Mejor variante por temporalidad (informativo)", "",
          "| Temporalidad | Variante | Dentro | Fuera |", "|---|---|---|---|"]
    for tf in ("1h", "4h", "1d"):
        rr = [r for r in results if r["p"]["timeframe"] == tf and r["is"]["n"] >= 30]
        if rr:
            b = max(rr, key=lambda r: r["is"]["R_total"])
            L.append(f"| {tf} | conf={b['p']['confirm']} 1:{b['p']['tp_r']} {b['p']['max_bars']}v | "
                     f"PF {b['is']['pf']} ({b['is']['n']} ops) | PF {b['oos']['pf']} ({b['oos']['n']} ops) |")
    L += ["", "## Decisión",
          f"- Regla 1: {'✅' if ok1 else '❌'}  Regla 2: {'✅' if ok2 else '❌'}  Regla 3: {'✅' if ok3 else '❌'}",
          f"- **{'SE ACTIVA' if activa else 'NO SE ACTIVA'}**"]
    OUT.mkdir(exist_ok=True)
    (OUT / f"turtle{SUF}.md").write_text("\n".join(L) + "\n")
    (OUT / f"turtle{SUF}_config.json").write_text(json.dumps({"activa": activa, **bp}, indent=2))
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
