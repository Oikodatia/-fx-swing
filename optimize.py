"""Optimizador: prueba variantes de la estrategia y valida fuera de muestra.

- Cada variante usa los MISMOS parámetros en los 4 pares (más robusto que ajustar par por par).
- Se elige con el primer 70% de la historia (dentro de muestra).
- Se reporta el 30% final (fuera de muestra), que la selección nunca vio.
Resultados: data/optimizacion.md y data/optimizacion.csv
"""
import itertools
import json
from pathlib import Path

import pandas as pd

from fx import config
from fx.backtest import run_backtest
from fx.data import download, resample_ohlc
from fx.strategy import add_indicators

OUT = Path(__file__).parent / "data"
IS_FRACTION = 0.7
MIN_IS_TRADES = 60


def grid():
    for tf in ("1h", "4h", "1d"):
        for (rl, rs), sl, tp in itertools.product([(40, 60), (30, 70), (50, 50)], [1.0, 1.5, 2.0], [1.5, 2.0, 3.0]):
            yield {"timeframe": tf, "family": "pullback", "rsi_long": rl, "rsi_short": rs, "sl_atr": sl, "tp_r": tp}
        for dc, sl, tp in itertools.product([20, 55], [1.0, 1.5, 2.0], [1.5, 2.0, 3.0]):
            yield {"timeframe": tf, "family": "breakout", "donchian": dc, "sl_atr": sl, "tp_r": tp}


def summarize(r: pd.Series) -> dict:
    if r.empty:
        return {"n": 0, "acierto": None, "pf": None, "R": 0.0}
    wins, losses = r[r > 0].sum(), -r[r <= 0].sum()
    return {
        "n": int(len(r)),
        "acierto": round(100 * (r > 0).mean(), 1),
        "pf": round(wins / losses, 2) if losses > 0 else None,
        "R": round(float(r.sum()), 1),
    }


def load_all() -> dict:
    data = {}
    for pair, sym in config.PAIRS.items():
        h1 = download(sym, "1h", "730d")
        data[(pair, "1h")] = h1
        data[(pair, "4h")] = resample_ohlc(h1, "4h")
        data[(pair, "1d")] = download(sym, "1d", "10y")
        print(pair, {tf: len(data[(pair, tf)]) for tf in ("1h", "4h", "1d")})
    return data


def main():
    data = load_all()
    rows = []
    for v in grid():
        is_r, oos_r, per_pair = [], [], {}
        for pair in config.PAIRS:
            df = add_indicators(data[(pair, v["timeframe"])], v)
            cut = df.index[int(len(df) * IS_FRACTION)]
            tr = run_backtest(df, v, spread=config.SPREAD.get(pair, 0.0))
            if tr.empty:
                continue
            is_part = tr.loc[tr["entrada_fecha"] < cut, "R"]
            oos_part = tr.loc[tr["entrada_fecha"] >= cut, "R"]
            is_r.append(is_part)
            oos_r.append(oos_part)
            per_pair[pair] = summarize(oos_part)["pf"]
        s_is = summarize(pd.concat(is_r) if is_r else pd.Series(dtype=float))
        s_oos = summarize(pd.concat(oos_r) if oos_r else pd.Series(dtype=float))
        name = (
            f"{v['timeframe']} pullback RSI {v['rsi_long']}/{v['rsi_short']}"
            if v["family"] == "pullback"
            else f"{v['timeframe']} breakout {v['donchian']} velas"
        ) + f", stop {v['sl_atr']} ATR, 1:{v['tp_r']:g}"
        rows.append(
            {
                "variante": name,
                "params": json.dumps(v),
                **{f"is_{k}": x for k, x in s_is.items()},
                **{f"oos_{k}": x for k, x in s_oos.items()},
                **{f"oos_pf_{p}": x for p, x in per_pair.items()},
            }
        )

    res = pd.DataFrame(rows)
    res = res[res["is_n"] >= MIN_IS_TRADES].sort_values("is_pf", ascending=False)
    OUT.mkdir(exist_ok=True)
    res.to_csv(OUT / "optimizacion.csv", index=False)

    cols = ["variante", "is_n", "is_acierto", "is_pf", "oos_n", "oos_acierto", "oos_pf", "oos_R"] + [
        c for c in res.columns if c.startswith("oos_pf_")
    ]
    top = res[cols].head(15)
    md = ["# Resultados de optimización", "",
          "Elegidas por factor de beneficio DENTRO de muestra (70% inicial). Columnas oos_ = periodo final que la selección no vio.", "",
          "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in top.iterrows():
        md.append("| " + " | ".join(str(r[c]) for c in cols) + " |")
    (OUT / "optimizacion.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
