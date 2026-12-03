"""Patrón 15m con reentrenamiento anual (walk-forward), 2016-2024.

Para cada año Y: el modelo aprende con años anteriores, fija su umbral con el año Y-1 y se prueba en Y
(sin ver Y). Dos ventanas de aprendizaje: 'creciente' (desde 2010) y 'reciente' (solo los 3 años previos).
Usa el contexto de 15m/4h/diario + velas de 1m y 5m. Objetivo 1.5 ATR, stop 1 ATR, costos de cuenta estándar.

Éxito (fijado antes): en el total 2016-2024, R promedio > 0, factor >= 1.10, suerte < 5%,
y ganancia en al menos 2 de cada 3 años con operaciones.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

import patron2_study as P

OUT = Path(__file__).resolve().parent / "data" / "patron3.md"
YEARS = range(2016, 2025)
QS = (0.99, 0.995, 0.998)
COL = "R15"


def main() -> int:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else P.ROOT / "raw"
    frames = []
    for pair, inst in P.INST.items():
        m1 = P.hd_1m(inst, raw)
        f = P.features_and_labels(pair, m1, "15min")
        frames.append(f)
        print(pair, len(f), "entradas", flush=True)
        del m1
    df = pd.concat(frames, ignore_index=True)
    df = df[df["t"] >= P.START].reset_index(drop=True)
    df["par_id"] = df["pair"].astype("category").cat.codes
    df["y"] = df["t"].dt.year
    feats = P.FEATS + P.MTF
    peso_all = (df["pips_riesgo"] * df["pair"].map(P.MXN_PIP)).to_numpy()

    L = ["# Patrón 15m con reentrenamiento anual (2016–2024)", "",
         "Cada año se prueba con un modelo que nunca vio ese año: aprende con años anteriores y fija su umbral con el año previo. "
         "Objetivo 1.5 ATR, stop 1 ATR, con velas de 1m/5m, costos de cuenta estándar.", ""]
    verdict = []
    PARES = []
    for win_name, win in (("creciente (desde 2010)", None), ("reciente (3 años previos)", 3)):
        rows = {q: [] for q in QS}
        selall = {q: [] for q in QS}
        for Y in YEARS:
            lo = P.START.year if win is None else Y - 1 - win
            tr = df[(df["y"] >= lo) & (df["y"] < Y - 1)]
            ca, te = df[df["y"] == Y - 1], df[df["y"] == Y]
            if len(tr) < 5000 or te.empty:
                continue
            m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
                                               min_samples_leaf=300, l2_regularization=1.0, random_state=0)
            m.fit(tr[feats].to_numpy(), (tr[COL] > 0).astype(int))
            pb, pt = m.predict_proba(ca[feats].to_numpy())[:, 1], m.predict_proba(te[feats].to_numpy())[:, 1]
            for q in QS:
                mask = pt >= np.quantile(pb, q)
                sel = te[mask]
                selall[q].append(sel[["pair", "hora", "y", COL]].assign(peso=peso_all[sel.index] if len(sel) else []))
                rows[q].append((Y, sel[COL].to_numpy(), peso_all[sel.index] if len(sel) else np.array([])))
            print(win_name, Y, "listo", flush=True)
        L += [f"## Ventana {win_name}", "",
              "| Grupo | " + " | ".join(str(y) for y in YEARS) + " | Total | Acierto | Factor | Suerte | Pesos/op (0.01) | ¿Pasa? |",
              "|---|" + "---|" * (len(YEARS) + 6)]
        for q in QS:
            per = {Y: r for Y, r, _ in rows[q]}
            allr = np.concatenate([r for _, r, _ in rows[q]]) if rows[q] else np.array([])
            allp = np.concatenate([p for _, _, p in rows[q]]) if rows[q] else np.array([])
            s = P.stats(allr)
            yrs_ok = [per[Y].mean() > 0 for Y in per if len(per[Y]) >= 5]
            ok = s["avg"] > 0 and s["pf"] >= 1.10 and s["p"] < 0.05 and yrs_ok and sum(yrs_ok) >= 2 / 3 * len(yrs_ok)
            if ok:
                verdict.append(f"ventana {win_name}, top {round((1 - q) * 100, 1):g}%")
            cells = " | ".join(f"{per[Y].mean():+.2f} ({len(per[Y])})" if Y in per and len(per[Y]) else "–" for Y in YEARS)
            L.append(f"| Top {round((1 - q) * 100, 1):g}% | {cells} | **{s['avg']:+} ({s['n']})** | {s['win']}% | {s['pf']} | "
                     f"{s['p']:.0%} | {np.mean(allr * allp) if len(allr) else 0:+.1f} | {'✅' if ok else '❌'} |")
        L.append("")
        if win is None:
            P2 = ["# Por par: ventana creciente (reentrenada cada año, 2016–2024)", ""]
            for q in (0.998, 0.995):
                d = pd.concat(selall[q])
                P2 += [f"## Top {round((1 - q) * 100, 1):g}%", "",
                       "| Par | Ops | Ops/mes | Acierto | R prom | Factor | Suerte | Pesos/op (0.01) | Años +/total |", "|---|---|---|---|---|---|---|---|---|"]
                for pr, g in d.groupby("pair"):
                    s2 = P.stats(g[COL].to_numpy())
                    yy = g.groupby("y")[COL].mean()
                    P2.append(f"| {pr} | {s2['n']} | {s2['n'] / 108:.1f} | {s2['win']}% | {s2['avg']:+} | {s2['pf']} | {s2['p']:.0%} | "
                              f"{(g[COL] * g['peso']).mean():+.1f} | {(yy > 0).sum()}/{len(yy)} |")
                P2 += ["", "Por hora (hora del dato = Nueva York sin horario de verano; México = esa hora − 1):", "", "| Hora dato | Ops | Acierto | R prom |", "|---|---|---|---|"]
                for h, g in d.groupby("hora"):
                    if len(g) >= 15:
                        s2 = P.stats(g[COL].to_numpy())
                        P2.append(f"| {h} | {s2['n']} | {s2['win']}% | {s2['avg']:+} |")
                P2.append("")
            PARES = P2
    L += ["Celdas: R promedio por operación en ese año (número de operaciones). Positivo = ganó después de costos.", "",
          "## Conclusión",
          ("**Pasa:** " + "; ".join(verdict) + ". El patrón se sostiene si el modelo se reentrena cada año.") if verdict else
          "**No pasa.** Ni reentrenando cada año el patrón gana de forma consistente."]
    L += [""] + PARES
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
