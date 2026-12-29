"""Prueba dura de lo único que pasó: Nasdaq 100, 1h, objetivo 1 ATR, tarde (12-17 MX).

1. Misma validación año por año 2016-2024, con el modelo original y con uno sin velas chicas (para poder usar Yahoo).
2. Datos nunca vistos: ene-2025 a dic-2026 (NQ=F de Yahoo). Entrena hasta 2023, umbral con 2024.
Se descuenta también el swap si cruza las 17:00 de Nueva York, se separan compras y ventas, se compara con TODAS las
entradas candidatas del mismo horario y dirección, y la suerte se mide por semana (las señales salen en racimo).
Uso: python nuevos_nasdaq.py <raw>
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t as tdist
from sklearn.ensemble import HistGradientBoostingClassifier

import nuevos_intradia as X
import patron2_study as P
import setups_study as S

NQ, TARDE = "Nasdaq 100", (13, 14, 15, 16, 17)
SMALLF = [f"s{j}_{n}" for j in (1, 2) for n in ("emas", "k", "kd", "pend", "rango")]
L = ["# Nasdaq 100 por la tarde: prueba dura", "", "```", __doc__.strip(), "```", ""]


def clean(d):
    j = (d["close"] / d["close"].shift() - 1).abs()
    return d[~((j > .12) & ((d["close"].shift(-1) / d["close"].shift() - 1).abs() < .04))]


def p_week(g):
    w = g.groupby(g["t"].dt.strftime("%G-%V"))["r"].agg(["sum", "size"])
    x = w["sum"].to_numpy(float)
    return 1.0 if len(x) < 8 or x.std() == 0 else float(tdist.sf(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))), len(x) - 1))


def rows(tag, g, base):
    out = []
    for name, d in (("Todas", 0), ("Compras", 1), ("Ventas", -1)):
        a, b = (g, base) if d == 0 else (g[g.dir == d], base[base.dir == d])
        if len(a) < 5:
            out.append(f"| {tag} | {name} | {len(a)} | – | – | – | – | – | – |")
            continue
        if d == 0:  # misma mezcla de compras y ventas
            w = (g.dir == 1).mean()
            br = w * base[base.dir == 1].r.mean() + (1 - w) * base[base.dir == -1].r.mean()
        else:
            br = b.r.mean()
        neg = -a.r[a.r <= 0].sum()
        y = a.groupby(a.t.dt.year).r.sum()
        out.append(f"| {tag} | {name} | {len(a)} | {100 * (a.r > 0).mean():.0f}% | {a.r.mean():+.3f} | {a.r[a.r > 0].sum() / neg if neg else 9.99:.2f} | {br:+.3f} | {(y > 0).sum()}/{len(y)} | {p_week(a):.1%} |")
    return out


def fit(df, feats, tr):
    m = HistGradientBoostingClassifier(max_iter=300, learning_rate=.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0, random_state=0)
    return m.fit(df.loc[tr, feats].to_numpy(), (df.loc[tr, "R1"] > 0).astype(int))


def net(df):
    """R neto con swap: noches cruzadas (17:00 NY) en hasta 16 velas, 5% anual. Conservador: cuenta la noche si la ventana la alcanza."""
    night = (df["hora"] >= 1).astype(float)  # 16 h desde la entrada casi siempre cruzan las 17:00
    return df["R1"] - night * (.05 / 365) / (df["atr_rel"] / 1e4)


def main():
    raw = Path(sys.argv[1])
    fr = []
    for k, inst in S.INST.items():
        fr.append(S.build(k, clean(P.hd_1m(inst, raw)), "1h"))
        (raw / f"{inst}.parquet").unlink(missing_ok=True)
        print(k, len(fr[-1]), flush=True)
    df = pd.concat(fr, ignore_index=True)
    df = df[df["t"] >= P.START].reset_index(drop=True)
    codes = {k: i for i, k in enumerate(sorted(S.INST))}
    df["par_id"] = df["pair"].map(codes).astype(np.float32)
    df["y"] = df["t"].dt.year
    df["r"] = net(df)
    # Yahoo 2025-2026 (UTC -> hora fija de Nueva York como HistData)
    import yfinance as yf
    y = yf.download("NQ=F", period="730d", interval="1h", auto_adjust=False, progress=False, threads=False)
    if isinstance(y.columns, pd.MultiIndex):
        y.columns = y.columns.get_level_values(0)
    y = y[["Open", "High", "Low", "Close"]].astype(float).dropna()
    y.columns = ["open", "high", "low", "close"]
    y.index = (pd.to_datetime(y.index, utc=True) - pd.Timedelta(hours=5))
    y = clean(y[~y.index.duplicated()])
    print("Yahoo", len(y), y.index[0], y.index[-1])
    S.SMALL = {**S.SMALL, "1h": ()}
    yf_ = S.build(NQ, y, "1h")
    yf_["par_id"], yf_["r"] = np.float32(codes[NQ]), net(yf_)
    yf_ = yf_[yf_["t"] >= pd.Timestamp("2025-01-01", tz="UTC")]
    allf = [c for c in df.columns if c not in ("t", "pair", "y", "R1", "R15", "peso", "r")]
    hdr = ["| Periodo | Dirección | Ops | Acierto | R prom | Factor | Azar mismo horario | Años + | Suerte (por semana) |", "|" + "---|" * 9]
    base = df[(df.pair == NQ) & df.hora.isin(TARDE)]
    for tag, feats in (("modelo original", allf), ("sin velas chicas", [f for f in allf if f not in SMALLF])):
        sel = {.99: [], .995: []}
        for Y in range(2016, 2025):
            m = fit(df, feats, df.index[df.y < Y - 1])
            pc, te = m.predict_proba(df.loc[df.y == Y - 1, feats].to_numpy())[:, 1], df[(df.y == Y) & (df.pair == NQ)]
            pt = m.predict_proba(te[feats].to_numpy())[:, 1]
            for q in sel:
                sel[q].append(te[pt >= np.quantile(pc, q)])
        for q, v in sel.items():
            g = pd.concat(v)
            g = g[g.hora.isin(TARDE)]
            L.extend([f"## {tag}, top {100 * (1 - q):.1f}%", ""] + hdr)
            L.extend(rows("2016–2024", g, base[base.y.between(2016, 2024)]) + rows("2021–2024", g[g.y >= 2021], base[base.y >= 2021]))
            L.append("")
            if q == .99:
                h = g.groupby("hora").r.agg(["size", "mean"])
                L.extend(["Por hora (México = hora − 1): " + ", ".join(f"{int(k) - 1}h: {int(a)} ops {b:+.2f}R" for k, (a, b) in h.iterrows()), ""])
    feats = [f for f in allf if f not in SMALLF]
    m = fit(df, feats, df.index[df.y < 2024])
    pc, pt = m.predict_proba(df.loc[df.y == 2024, feats].to_numpy())[:, 1], m.predict_proba(yf_[feats].to_numpy())[:, 1]
    L.extend(["## Datos nunca vistos: 2025–2026 (sin velas chicas)", ""] + hdr)
    b = yf_[yf_.hora.isin(TARDE)]
    for q in (.99, .995):
        th = np.quantile(pc, q)
        L.extend(rows(f"top {100 * (1 - q):.1f}% tarde", yf_[(pt >= th) & yf_.hora.isin(TARDE).to_numpy()], b))
        L.extend(rows(f"top {100 * (1 - q):.1f}% todo el día", yf_[pt >= th], yf_))
    (P.ROOT / "data" / "nuevos_nasdaq.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
