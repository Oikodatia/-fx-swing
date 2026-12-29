"""Mismo método intradía 🎯 (setups_study.py, sin cambiar nada del diseño) en índices, petróleo, plata e índice del dólar.

Cambios obligados: el costo va en % del precio (los índices se multiplicaron en 14 años) y, si el precio abre más allá
del stop, se sale a esa apertura. Año por año 2016-2024, cada año sin haberlo visto.
Uso: python nuevos_intradia.py <tf> <raw>   |   python nuevos_intradia.py reporte
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import patron2_study as P
import setups_study as S

# spread visto en FxPro el 29-dic-2026 (fracción del precio) x 1.5 por deslizamiento
NEW = {"Nasdaq 100": ("nsxusd", .000043, 2), "DAX": ("grxeur", .00016, 2), "Nikkei 225": ("jpxjpy", .000164, 4), "FTSE 100": ("ukxgbp", .00046, 2),
       "Euro Stoxx 50": ("etxeur", .00047, 1), "CAC 40": ("frxeur", .00207, 1), "Petróleo WTI": ("wtiusd", .00038, .02),
       "Petróleo Brent": ("bcousd", .00023, .02), "Plata": ("xagusd", .00051, .01), "Índice dólar": ("udxusd", .000094, .02)}
S.INST = {k: v[0] for k, v in NEW.items()}
S.COST = {k: v[1] * 1.5 for k, v in NEW.items()}
S.PIP = {k: v[2] for k, v in NEW.items()}
S.MXN_PIP = {k: 1.0 for k in NEW}
OUT = P.ROOT / "data"


def labels(o, h, l, c, a, idx, s, m, cost):
    out = np.empty(len(idx), np.float32)
    B = S.MAXB
    ow, hw, lw = (np.lib.stride_tricks.sliding_window_view(x, B) for x in (o, h, l))
    for st in range(0, len(idx), 200_000):
        ii, ss = idx[st:st + 200_000], s[st:st + 200_000].astype(float)
        ent, risk = o[ii + 1], a[ii]
        op, H, L = ((x[ii + 1] - ent[:, None]) * ss[:, None] / risk[:, None] for x in (ow, hw, lw))
        best, worst = np.maximum(H, L), np.minimum(H, L)
        hs, ht = worst <= -1, best >= m
        fs, ft = np.where(hs.any(1), hs.argmax(1), B), np.where(ht.any(1), ht.argmax(1), B)
        gap = np.minimum(-1.0, op[np.arange(len(ii)), np.minimum(fs, B - 1)])
        r = np.where(fs <= ft, np.where(fs < B, gap, (c[ii + B] - ent) * ss / risk), m)
        out[st:st + 200_000] = r - cost * ent / risk
    return out


S.labels = labels


def report():
    from setups_report import bh
    d = pd.concat([pd.read_csv(f) for f in sorted((OUT / "nuevos").glob("celdas_*.csv"))], ignore_index=True)
    d = d[d["ops"] >= 30].copy()
    d["q"] = bh(d["p"])
    ok = d[(d.R > 0) & (d.factor >= 1.2) & (d.anios >= 5) & (d.anios_pos >= 2 / 3 * d.anios) & (d.q < .10) & (d.rec_R > 0)].sort_values(["acierto", "R"], ascending=False)

    def tab(x):
        L = ["| Marco | Objetivo | Filtro | Instrumento | Sesión | Ops | Ops/mes | Acierto | R prom | Factor | Años + | Ops 21–24 | Acierto 21–24 | R 21–24 | q |", "|" + "---|" * 15]
        for _, r in x.iterrows():
            L.append(f"| {r.tf} | {r.objetivo} | {r.filtro} | {r.par} | {r.sesion} | {r.ops} | {r.ops_mes} | {r.acierto}% | {r.R:+.3f} | {r.factor} | {r.anios_pos}/{r.anios} | "
                     f"{r.rec_ops} | {r.rec_acierto}% | {r.rec_R} | {r.q:.3f} |")
        return L
    L = ["# Método intradía 🎯 en instrumentos nuevos", "", "```", __doc__.strip(), "```", "",
         f"{len(d)} combinaciones con >= 30 ops. Pasa si: factor >= 1.2, gana en >= 2/3 de los años, positivo en 2021–2024 y q < 0.10.", "",
         f"## Pasan ({len(ok)})", ""] + (tab(ok.head(60)) if len(ok) else ["Ninguna."])
    L += ["", "## Las 25 más cercanas", ""] + tab(d[(d.R > 0) & (d.anios >= 5)].sort_values("p").head(25))
    L += ["", "## Todas las sesiones, por instrumento (filtro top 0.2%)", ""] + tab(d[(d.sesion == "Todas") & (d.filtro == "top 0.2%")].sort_values(["tf", "objetivo", "R"], ascending=[True, True, False]))
    (OUT / "nuevos_intradia.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    if sys.argv[1] == "reporte":
        report()
    else:
        S.main()
