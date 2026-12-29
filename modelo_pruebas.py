"""Modelo 15m para las señales en prueba (Nasdaq 100 tarde top 1%, Brent Asia top 0.2%; objetivo 1.5 ATR) y su prueba dura.

La prueba es informativa: una operación a la vez, 2021-2024, spread 50% más caro y últimos 60 días de Yahoo.
Uso: python modelo_pruebas.py <raw>   →  data/models/pruebas15.pkl y data/modelo_pruebas.md
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import nuevos_intradia  # noqa: F401  (cambia los instrumentos y costos de S)
import patron2_study as P
import setups_study as S
from prueba_eurjpy import ASIA, frames, model, one_at_a_time, p_week

CASOS = {"Nasdaq 100": ("NQ=F", .99, (13, 14, 15, 16, 17)), "Petróleo Brent": ("BZ=F", .998, ASIA)}


def main(raw):
    raw.mkdir(exist_ok=True)
    df, feats = frames("15min", raw)
    X, y, rng = df[feats].to_numpy(), (df["R15"].to_numpy() > 0).astype(int), np.random.default_rng(0)
    pares = {p: i for i, p in enumerate(df["pair"].cat.categories)}

    def fit(Y):  # aprende hasta Y-2, umbral con Y-1
        tr, ca = np.where((df.y < Y - 1).to_numpy())[0], np.where((df.y == Y - 1).to_numpy())[0]
        if len(tr) > S.MAX_TRAIN:
            tr = np.sort(rng.choice(tr, S.MAX_TRAIN, replace=False))
        m = model().fit(X[tr], y[tr])
        return m, m.predict_proba(X[ca])[:, 1]

    m, pc = fit(2025)
    pack = {"model": m, "feats": feats, "tf": "15min", "col": "R15", "th": {q: float(np.quantile(pc, q)) for q in (.99, .995, .998)}, "pairs": pares}
    with open(P.ROOT / "data/models/pruebas15.pkl", "wb") as f:
        pickle.dump(pack, f)
    print(pack["th"], pares, flush=True)

    sel = {p: [] for p in CASOS}
    for Y in range(2016, 2025):
        m, pc = fit(Y)
        for p, (_, q, hrs) in CASOS.items():
            te = np.where(((df.y == Y) & (df.pair == p) & df.hora.isin(hrs)).to_numpy())[0]
            if len(te):
                sel[p].append(df.loc[te[m.predict_proba(X[te])[:, 1] >= np.quantile(pc, q)]])
        print(Y, flush=True)

    def row(tag, r, g):
        yy = g.assign(r=r).groupby(g.t.dt.year).r.sum()
        neg = -r[r <= 0].sum()
        return f"| {tag} | {len(r)} | {100 * (r > 0).mean():.1f}% | {r.mean():+.3f} | {r[r > 0].sum() / neg:.2f} | {(yy > 0).sum()}/{len(yy)} | {p_week(g.assign(r=r)):.1%} |"

    L = ["# Señales en prueba 15m: prueba dura", "", "```", __doc__.strip(), "```", ""]
    for p, (yf, q, hrs) in CASOS.items():
        g = pd.concat(sel[p]).sort_values("t")
        u = one_at_a_time(g)
        extra = .5 * S.COST[p] / (u.atr_rel / 1e4)
        r4 = u[u.y >= 2021]
        L += [f"## {p}", "", "| Caso | Ops | Acierto | R prom | Factor | Años + | Suerte (semana) |", "|" + "---|" * 7, row("Todas", g.R15, g), row("**Una a la vez**", u.R15, u),
              row("Una a la vez 2021–2024", r4.R15, r4), row("Una a la vez, spread +50%", u.R15 - extra, u), ""]
        try:
            from fx.setups_live import _yf
            h, m5 = _yf(yf, "1h", "2y"), _yf(yf, "5m", "60d")
            d = pd.concat([h[h.index < m5.index[0]], m5])
            d.index = d.index - pd.Timedelta(hours=5)
            x = S.build(p, d, "15min")
            x = x[(x.t >= m5.index[0] - pd.Timedelta(hours=5) + pd.Timedelta(days=2)) & x.hora.isin(hrs)].copy()
            x["par_id"] = pares[p]
            for c in [c for c in feats if c.startswith("s1_")]:
                x[c] = np.nan
            z = x[pack["model"].predict_proba(x[feats].to_numpy(float))[:, 1] >= pack["th"][q]]
            L += [f"Últimos 60 días (nunca vistos): {len(z)} señales, acierto {100 * (z.R15 > 0).mean():.0f}%, {z.R15.mean():+.3f}R por operación; al azar en ese horario {x.R15.mean():+.3f}R." if len(z)
                  else f"Últimos 60 días: 0 señales de {len(x)} candidatas.", ""]
        except Exception as exc:
            L += [f"Últimos 60 días: no se pudo ({exc!r})", ""]
    (P.ROOT / "data/modelo_pruebas.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
