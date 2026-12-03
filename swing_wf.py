"""Swing con validación año por año (walk-forward), 2013-2024, 5 pares actuales.

Cada año Y se elige la mejor variante (de las 135 del optimizador: 1h/4h/diario, pullback/ruptura, stops y objetivos)
usando solo años anteriores, y se prueba en Y sin haberlo visto. Mismos parámetros para los 5 pares (como en vivo).
Dos ventanas para elegir: creciente (desde 2010) y reciente (3 años previos).
Pasa si en 2013-2024: R promedio > 0, factor >= 1.15, suerte < 5% y gana en >= 2/3 de los años.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

import patron2_study as P
from fx import config
from fx.backtest import costs, run_backtest
from fx.data import resample_ohlc
from fx.strategy import add_indicators
from optimize import grid

PARES = {"EUR/USD": "eurusd", "GBP/USD": "gbpusd", "USD/JPY": "usdjpy", "EUR/JPY": "eurjpy", "XAU/USD": "xauusd"}
OUT = P.ROOT / "data" / "swing_wf.md"
YEARS = range(2013, 2025)
MIN_TRADES = 60


def name(v):
    base = (f"{v['timeframe']} pullback RSI {v['rsi_long']}/{v['rsi_short']}" if v["family"] == "pullback"
            else f"{v['timeframe']} ruptura {v['donchian']}")
    return base + f", stop {v['sl_atr']} ATR, 1:{v['tp_r']:g}"


def pval(r):
    r = np.asarray(r, float)
    if len(r) < 3 or r.std() == 0:
        return 1.0
    return float(1 - norm.cdf(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))))


def main() -> int:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else P.ROOT / "raw"
    bars = {}
    for pair, inst in PARES.items():
        m1 = P.hd_1m(inst, raw)
        m1.index = m1.index + pd.Timedelta(hours=5)  # -> UTC
        h1 = m1.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
        h1.columns = ["Open", "High", "Low", "Close"]
        bars[(pair, "1h")] = h1
        bars[(pair, "4h")] = resample_ohlc(h1, "4h")
        bars[(pair, "1d")] = resample_ohlc(h1, "1D")
        del m1
        print(pair, "listo", flush=True)
    variants = list(grid())
    trades = {}  # nombre -> DataFrame (año, R)
    for k, v in enumerate(variants):
        parts = []
        for pair in PARES:
            df = add_indicators(bars[(pair, v["timeframe"])], v)
            t = run_backtest(df, v, **costs(pair))
            if not t.empty:
                parts.append(pd.DataFrame({"y": pd.to_datetime(t["entrada_fecha"]).dt.year, "R": t["R"], "pair": pair}))
        trades[name(v)] = pd.concat(parts) if parts else pd.DataFrame(columns=["y", "R", "pair"])
        if k % 10 == 0:
            print("variante", k, "de", len(variants), flush=True)
    actual = name({**config.STRATEGY})
    L = ["# Swing con validación año por año (2013–2024)", "",
         "Cada año se elige la mejor de 135 variantes usando solo años anteriores y se prueba en ese año sin haberlo visto. "
         "Mismos parámetros para los 5 pares actuales, con spread, deslizamiento y swap.", ""]
    verdict = []
    for wname, win in (("creciente (desde 2010)", None), ("reciente (3 años previos)", 3)):
        L += [f"## Ventana {wname}", "", "| Año | Variante elegida | Ops | Acierto | R total | R prom |", "|---|---|---|---|---|---|"]
        oos = []
        for Y in YEARS:
            lo = 2010 if win is None else Y - win
            best, best_score = None, -np.inf
            for nm, t in trades.items():
                tr = t[(t["y"] >= lo) & (t["y"] < Y)]["R"]
                if len(tr) >= MIN_TRADES and tr.mean() > best_score:
                    best, best_score = nm, tr.mean()
            if best is None:
                L.append(f"| {Y} | (sin variante con {MIN_TRADES}+ ops) | 0 | – | – | – |")
                continue
            te = trades[best][trades[best]["y"] == Y]["R"]
            oos.append(pd.DataFrame({"y": Y, "R": te.to_numpy()}))
            L.append(f"| {Y} | {best} | {len(te)} | {100 * (te > 0).mean():.0f}% | {te.sum():+.1f} | {te.mean():+.3f} |")
        o = pd.concat(oos)
        r = o["R"].to_numpy()
        yr = o.groupby("y")["R"].sum()
        pf = r[r > 0].sum() / -r[r <= 0].sum()
        p = pval(r)
        ok = r.mean() > 0 and pf >= 1.15 and p < 0.05 and (yr > 0).sum() >= 2 / 3 * len(yr)
        if ok:
            verdict.append(wname)
        L += ["", f"**Total fuera de muestra:** {len(r)} ops, acierto {100 * (r > 0).mean():.1f}%, R prom {r.mean():+.3f}, "
              f"R total {r.sum():+.1f}, factor {pf:.2f}, suerte {p:.1%}, años ganadores {(yr > 0).sum()}/{len(yr)} → "
              f"{'✅ pasa' if ok else '❌ no pasa'}", ""]
    t = trades.get(actual)
    if t is not None:
        tt = t[t["y"].between(2013, 2024)]["R"]
        L += [f"Referencia — estrategia actual fija ({actual}), 2013–2024: {len(tt)} ops, R prom {tt.mean():+.3f}, "
              f"R total {tt.sum():+.1f}.", ""]
    best_all = sorted(((nm, x[x["y"].between(2013, 2024)]["R"]) for nm, x in trades.items()), key=lambda z: -z[1].mean())[:5]
    L += ["Las 5 mejores variantes en todo 2013–2024 (ojo: elegidas viendo el resultado, solo como referencia):", ""]
    L += [f"- {nm}: {len(x)} ops, R prom {x.mean():+.3f}, R total {x.sum():+.1f}" for nm, x in best_all]
    L += ["", "## Conclusión", ("**El swing pasa** con ventana " + " y ".join(verdict) + ".") if verdict else
          "**El swing no pasa:** elegir la mejor variante con el pasado no gana de forma consistente en los años siguientes."]
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
