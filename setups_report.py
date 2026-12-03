"""Une las celdas de setups_study.py y aplica el filtro estricto (FDR por pruebas múltiples + estabilidad por año)."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
D = ROOT / "data" / "setups"
OUT = ROOT / "data" / "setups.md"


def bh(p):
    p = np.asarray(p, float)
    n = len(p)
    o = np.argsort(p)
    q = p[o] * n / np.arange(1, n + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(n)
    out[o] = np.minimum(q, 1)
    return out


def table(d):
    L = ["| Marco | Objetivo | Filtro | Par | Sesión | Ops | Ops/mes | Acierto | R prom | Factor | Pesos/op (0.01) | Años + | 2024 | q |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in d.iterrows():
        y24 = "–" if pd.isna(r["r2024"]) else f"{r['r2024']:+.2f}"
        L.append(f"| {r['tf']} | {r['objetivo']} | {r['filtro']} | {r['par']} | {r['sesion']} | {r['ops']} | {r['ops_mes']} | "
                 f"{r['acierto']}% | {r['R']:+.3f} | {r['factor']} | {r['pesos_op']:+.1f} | {r['anios_pos']}/{r['anios']} | {y24} | {r['q']:.3f} |")
    return L


def main() -> int:
    d = pd.concat([pd.read_csv(f) for f in sorted(D.glob("celdas_*.csv"))], ignore_index=True)
    d = d[d["ops"] >= 30].copy()
    d["q"] = bh(d["p"])
    ok = d[(d["R"] > 0) & (d["factor"] >= 1.2) & (d["anios"] >= 5) & (d["anios_pos"] >= 2 / 3 * d["anios"]) & (d["q"] < 0.10)]
    ok = ok.sort_values(["acierto", "R"], ascending=False)
    L = ["# Setups de alta probabilidad (2016–2024, cada año probado sin haberlo visto)", "",
         f"{len(d):,} combinaciones evaluadas (marco × objetivo × filtro × par × sesión, mínimo 30 operaciones). "
         "Pasa solo si: gana después de costos, factor ≥ 1.2, gana en ≥ 2/3 de los años y sobrevive la corrección por "
         "pruebas múltiples (q < 0.10). Stop 1 ATR. Sesiones en hora de México.", "",
         f"## ✅ Pasan ({len(ok)})", ""]
    L += table(ok.head(60)) if len(ok) else ["Ninguna combinación pasa el filtro estricto."]
    near = d[(d["R"] > 0) & (d["anios"] >= 5)].sort_values("q").head(25)
    L += ["", "## Las 25 más cercanas (por evidencia estadística)", ""] + table(near)
    L += ["", "## Mejor por marco de tiempo (todas las combinaciones con ≥ 30 ops)", ""]
    best = d.sort_values("R", ascending=False).groupby("tf").head(3)
    L += table(best)
    L += ["", "q = probabilidad de falso positivo después de corregir por todas las combinaciones probadas (menor es mejor).",
          "Años + = años con ganancia / años con al menos 3 operaciones."]
    OUT.write_text("\n".join(L) + "\n")
    d.sort_values("q").to_csv(D / "todas.csv", index=False)
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
