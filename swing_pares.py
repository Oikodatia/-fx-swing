"""¿Qué pares nuevos convienen para el swing 4h? Misma estrategia, mismos parámetros, 2010-2024 (HistData).

Los parámetros del swing se eligieron con datos de Yahoo (2024-2026), así que 2010-2024 es fuera de muestra.
Se prueban los 6 pares nuevos y, como referencia, los 5 actuales.
Pasa un par nuevo si: R promedio > 0, factor >= 1.2, gana en >= 2/3 de los años y p < 0.05/6 (corrección por 6 pares).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

import patron2_study as P
from fx import config
from fx.backtest import costs, run_backtest, stats
from fx.data import resample_ohlc
from fx.strategy import add_indicators

ACTUALES = {"EUR/USD": "eurusd", "GBP/USD": "gbpusd", "USD/JPY": "usdjpy", "EUR/JPY": "eurjpy", "XAU/USD": "xauusd"}
NUEVOS = {"GBP/JPY": "gbpjpy", "AUD/JPY": "audjpy", "AUD/USD": "audusd", "USD/CAD": "usdcad", "USD/CHF": "usdchf",
          "EUR/GBP": "eurgbp"}
config.SPREAD.update({"GBP/JPY": 0.030, "AUD/JPY": 0.022, "AUD/USD": 0.00018, "USD/CAD": 0.00022, "USD/CHF": 0.00020,
                      "EUR/GBP": 0.00018})
config.SWAP_PER_DAY.update({"GBP/JPY": 0.015, "AUD/JPY": 0.010, "AUD/USD": 0.00006, "USD/CAD": 0.00008,
                            "USD/CHF": 0.00006, "EUR/GBP": 0.00006})
OUT = P.ROOT / "data" / "swing_pares.md"
YEARS = range(2010, 2025)


def pval(r):
    r = np.asarray(r, float)
    if len(r) < 3 or r.std() == 0:
        return 1.0
    return float(1 - norm.cdf(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))))


def main() -> int:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else P.ROOT / "raw"
    rows = []
    for grupo, pares in (("Nuevo", NUEVOS), ("Actual", ACTUALES)):
        for pair, inst in pares.items():
            m1 = P.hd_1m(inst, raw)
            m1.index = m1.index + pd.Timedelta(hours=5)  # HistData (Nueva York sin horario de verano) -> UTC
            h1 = m1.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
            h1.columns = ["Open", "High", "Low", "Close"]
            df = add_indicators(resample_ohlc(h1, config.STRATEGY["timeframe"]))
            t = run_backtest(df, **costs(pair))
            t = t[pd.to_datetime(t["entrada_fecha"]).dt.year.between(2010, 2024)]
            s = stats(t)
            yr = t.groupby(pd.to_datetime(t["entrada_fecha"]).dt.year)["R"].sum()
            rows.append({"grupo": grupo, "par": pair, "ops": s.get("operaciones", 0), "acierto": s.get("acierto_pct", 0),
                         "R": s.get("R_promedio", 0), "Rtot": s.get("R_total", 0), "pf": s.get("factor_beneficio") or 0,
                         "dd": s.get("peor_caida_R", 0), "pos": int((yr > 0).sum()), "anios": int(len(yr)),
                         "p": pval(t["R"]), "yr": {y: yr.get(y, np.nan) for y in YEARS},
                         "r22_24": float(t[pd.to_datetime(t["entrada_fecha"]).dt.year >= 2022]["R"].sum())})
            print(pair, s, flush=True)
            del m1
    L = ["# Swing 4h: ¿qué pares agregar? (2010–2024, fuera de muestra)", "",
         "Misma estrategia y parámetros que el swing actual (ruptura 55 velas, stop 1.5 ATR, objetivo 2R), "
         "con spread, deslizamiento y swap. Pasa un par nuevo si gana en promedio, factor ≥ 1.2, gana en ≥ 2/3 de los años "
         "y la probabilidad de suerte es < 0.8% (corregida por probar 6 pares).", "",
         "| Grupo | Par | Ops | Acierto | R prom | R total | Factor | Peor caída (R) | Años + | Suerte | R 2022–24 | ¿Pasa? |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    ok = []
    for r in sorted(rows, key=lambda x: (x["grupo"] != "Nuevo", -x["R"])):
        passed = r["grupo"] == "Nuevo" and r["R"] > 0 and r["pf"] >= 1.2 and r["pos"] >= 2 / 3 * r["anios"] and r["p"] < 0.05 / 6
        if passed:
            ok.append(r["par"])
        mark = "✅" if passed else ("–" if r["grupo"] == "Actual" else "❌")
        L.append(f"| {r['grupo']} | {r['par']} | {r['ops']} | {r['acierto']}% | {r['R']:+.3f} | {r['Rtot']:+.1f} | {r['pf']} | "
                 f"{r['dd']} | {r['pos']}/{r['anios']} | {r['p']:.1%} | {r['r22_24']:+.1f} | {mark} |")
    L += ["", "## R por año", "", "| Par | " + " | ".join(str(y) for y in YEARS) + " |", "|---|" + "---|" * len(YEARS)]
    for r in rows:
        L.append(f"| {r['par']} | " + " | ".join("–" if np.isnan(v) else f"{v:+.1f}" for v in r["yr"].values()) + " |")
    L += ["", "## Conclusión", ("**Agregar al swing:** " + ", ".join(ok)) if ok else "**Ningún par nuevo pasa el filtro.**"]
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
