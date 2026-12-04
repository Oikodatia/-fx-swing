"""Prueba del video (Alejandro Colom): rango de los primeros 15 minutos de la apertura y ruptura falsa.

Regla (como en el video):
  1. Se marca el máximo y el mínimo de los primeros 15 minutos tras la apertura (Nasdaq 9:30 Nueva York).
  2. Si una vela de 5m cierra FUERA del rango y luego otra vela de 5m cierra DE REGRESO dentro, se entra en contra
     de la ruptura al cierre de esa vela. Stop = extremo de la ruptura. Objetivo = el otro lado del rango.
  3. Una operación por día; si no toca stop ni objetivo, se cierra 4 horas después de la apertura.
  Variante: objetivo = 1R (misma distancia que el stop), para comparar.
Además se mide la frase "el precio vuelve a tocar el nivel el 90% de las veces": % de días en que, tras romper un
lado del rango, el precio vuelve a tocar ese nivel antes del cierre de la ventana.
Instrumentos: Nasdaq 100 y Forex (apertura de Nueva York 9:30 y de Londres 8:00). Costos de cuenta estándar.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

import patron2_study as P

INST = {"NAS100": "nsxusd", "EUR/USD": "eurusd", "GBP/USD": "gbpusd", "USD/JPY": "usdjpy", "EUR/JPY": "eurjpy",
        "XAU/USD": "xauusd", "EUR/GBP": "eurgbp"}
COST = {"NAS100": 2.0, "EUR/USD": 0.00015, "GBP/USD": 0.00019, "USD/JPY": 0.018, "EUR/JPY": 0.023, "XAU/USD": 0.50,
        "EUR/GBP": 0.00018}
SESSIONS = {"Nueva York 9:30": ("America/New_York", 9, 30), "Londres 8:00": ("Europe/London", 8, 0)}
WINDOW = pd.Timedelta(hours=4)
OUT = P.ROOT / "data" / "video_orb.md"


def pval(r):
    r = np.asarray(r, float)
    if len(r) < 3 or r.std() == 0:
        return 1.0
    return float(1 - norm.cdf(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))))


def run_day(b, hi, lo, cost):
    """b: velas de 5m después del rango (DataFrame). Devuelve (R_otro_lado, R_1R, retest) o None."""
    o, h, l, c = (b[k].to_numpy() for k in ("open", "high", "low", "close"))
    n = len(c)
    broke, ext, retest = 0, None, False
    for i in range(n):
        if broke == 0:
            if c[i] > hi:
                broke, ext = 1, h[i]
            elif c[i] < lo:
                broke, ext = -1, l[i]
            continue
        ext = max(ext, h[i]) if broke == 1 else min(ext, l[i])
        if (broke == 1 and l[i] <= hi) or (broke == -1 and h[i] >= lo):
            retest = True
        back_in = (broke == 1 and c[i] < hi) or (broke == -1 and c[i] > lo)
        if not back_in:
            continue
        side = -broke
        entry = c[i]
        stop = ext
        risk = abs(entry - stop)
        if risk <= 0:
            return None
        res = []
        for tp in ((lo if side == -1 else hi), entry + side * risk):
            r = None
            if (tp - entry) * side <= 0:
                res.append(None)
                continue
            for j in range(i + 1, n):
                if (h[j] >= stop) if side == -1 else (l[j] <= stop):
                    r = -1.0
                    break
                if (l[j] <= tp) if side == -1 else (h[j] >= tp):
                    r = (tp - entry) * side / risk
                    break
            if r is None:
                r = (c[-1] - entry) * side / risk
            res.append(r - cost / risk)
        return res[0], res[1], True
    return None if broke == 0 else (None, None, retest)


def main() -> int:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else P.ROOT / "raw"
    rows = []
    for name, inst in INST.items():
        try:
            m1 = P.hd_1m(inst, raw)
        except Exception as exc:
            print(name, "sin datos:", exc)
            continue
        m1.index = m1.index + pd.Timedelta(hours=5)  # HistData (UTC-5 fijo) -> UTC
        for sname, (tz, hh, mm) in SESSIONS.items():
            if name == "NAS100" and sname.startswith("Londres"):
                continue
            loc = m1.tz_convert(tz)
            m5 = loc.resample("5min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
            for day, g in m5.groupby(m5.index.date):
                t0 = pd.Timestamp(day).tz_localize(tz) + pd.Timedelta(hours=hh, minutes=mm)
                rng = g[(g.index >= t0) & (g.index < t0 + pd.Timedelta(minutes=15))]
                after = g[(g.index >= t0 + pd.Timedelta(minutes=15)) & (g.index < t0 + WINDOW)]
                if len(rng) < 3 or len(after) < 12:
                    continue
                hi, lo = rng["high"].max(), rng["low"].min()
                out = run_day(after, hi, lo, COST[name])
                rows.append({"inst": name, "ses": sname, "y": day.year, "broke": out is not None,
                             "retest": bool(out[2]) if out else False,
                             "R_rango": out[0] if out else None, "R_1R": out[1] if out else None})
        print(name, "listo", flush=True)
        del m1
    d = pd.DataFrame(rows)
    d = d[d["y"].between(2012, 2024)]
    L = ["# Prueba del video: rango de apertura de 15 minutos (2012–2024)", "",
         "Regla del video: marcar máximo y mínimo de los primeros 15 min; si el precio rompe un lado y una vela de 5m "
         "cierra de regreso dentro, entrar en contra con stop en el extremo de la ruptura y objetivo en el otro lado "
         "del rango (variante: objetivo 1R). Una operación por día, cierre a las 4 h. Con costos.", "",
         "| Instrumento | Apertura | Días | ¿Vuelve a tocar el nivel roto? | Ops | Acierto | R prom | Factor | Suerte | "
         "Años + | Últimos 4 años (2021–24): ops · acierto · R prom | Objetivo 1R: acierto · R prom |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for (inst, ses), g in d.groupby(["inst", "ses"]):
        broke = g[g["broke"]]
        r = g["R_rango"].dropna().to_numpy(dtype=float)
        r1 = g["R_1R"].dropna().to_numpy(dtype=float)
        if len(r) < 10:
            continue
        yr = g.dropna(subset=["R_rango"]).groupby("y")["R_rango"].mean()
        rec = g[(g["y"] >= 2021)]["R_rango"].dropna().to_numpy(dtype=float)
        loss = -r[r <= 0].sum()
        L.append(f"| {inst} | {ses} | {len(g)} | {100 * broke['retest'].mean():.0f}% | {len(r)} | {100 * (r > 0).mean():.0f}% | "
                 f"{r.mean():+.3f} | {r[r > 0].sum() / loss if loss else 0:.2f} | {pval(r):.0%} | {(yr > 0).sum()}/{len(yr)} | "
                 f"{len(rec)} · {100 * (rec > 0).mean() if len(rec) else 0:.0f}% · {rec.mean() if len(rec) else 0:+.3f} | "
                 f"{100 * (r1 > 0).mean():.0f}% · {r1.mean():+.3f} |")
    L += ["", "R prom = ganancia promedio por operación en unidades de riesgo (positivo = gana después de costos).",
          "Suerte = probabilidad de que el resultado positivo sea casualidad (menor es mejor)."]
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
