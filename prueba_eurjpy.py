"""Prueba dura de EUR/JPY 15m (objetivo 1.5 ATR, Asia 17-02 MX, top 1%) y modelo del Nasdaq para observación.

Regla fijada antes de ver resultados. Se enciende si, tomando UNA operación a la vez:
  R > 0 y suerte por semana < 5% en 2016-2024; R > 0 en 2021-2024; supera a entrar al azar en el mismo horario y
  dirección; y sigue ganando con el spread 50% más caro.
Informativo: últimos 60 días de Yahoo con el modelo en vivo (nunca vistos).
Uso: python prueba_eurjpy.py eurjpy <raw>   |   python prueba_eurjpy.py nasdaq <raw>
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

import patron2_study as P
import setups_study as S

ASIA = (18, 19, 20, 21, 22, 23, 0, 1, 2)


def model():
    return HistGradientBoostingClassifier(max_iter=300, learning_rate=.05, max_leaf_nodes=31, min_samples_leaf=500, l2_regularization=1.0, random_state=0)


def p_week(g):
    from scipy.stats import t as tdist
    x = g.groupby(g["t"].dt.strftime("%G-%V"))["r"].sum().to_numpy(float)
    return 1.0 if len(x) < 8 or x.std() == 0 else float(tdist.sf(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))), len(x) - 1))


def one_at_a_time(g, hours=4):
    keep, end = [], pd.Timestamp("1900-01-01", tz="UTC")
    for i, t in zip(g.index, g["t"]):
        if t >= end:
            keep.append(i)
            end = t + pd.Timedelta(hours=hours)  # conservador: ventana completa
    return g.loc[keep]


def frames(tf, raw):
    fr = []
    for pair, inst in S.INST.items():
        fr.append(S.build(pair, P.hd_1m(inst, raw), tf))
        (raw / f"{inst}.parquet").unlink(missing_ok=True)
        print(tf, pair, len(fr[-1]), flush=True)
    df = pd.concat(fr, ignore_index=True)
    df = df[df["t"] >= P.START].reset_index(drop=True)
    df["pair"] = df["pair"].astype("category")
    df["par_id"] = df["pair"].cat.codes.astype(np.float32)
    df["y"] = df["t"].dt.year
    return df, [x for x in df.columns if x not in ("t", "pair", "y", "R1", "R15", "peso") and df[x].notna().any()]


def eurjpy(raw):
    PAIR = "EUR/JPY"
    df, feats = frames("15min", raw)
    df["costo"] = S.COST[PAIR] / (df["peso"] / S.MXN_PIP[PAIR] * S.PIP[PAIR])  # costo en R (válido para EUR/JPY)
    X, rng, sel = df[feats].to_numpy(), np.random.default_rng(0), {.99: [], .995: []}
    for Y in range(2016, 2025):
        tr = np.where((df.y < Y - 1).to_numpy())[0]
        if len(tr) > S.MAX_TRAIN:
            tr = np.sort(rng.choice(tr, S.MAX_TRAIN, replace=False))
        m = model().fit(X[tr], (df["R15"].to_numpy()[tr] > 0).astype(int))
        ca, te = np.where((df.y == Y - 1).to_numpy())[0], np.where(((df.y == Y) & (df.pair == PAIR)).to_numpy())[0]
        pc, pt = m.predict_proba(X[ca])[:, 1], m.predict_proba(X[te])[:, 1]
        for q in sel:
            sel[q].append(df.loc[te[pt >= np.quantile(pc, q)]])
        print(Y, flush=True)
    base = df[(df.pair == PAIR) & df.hora.isin(ASIA) & (df.y >= 2016)]
    L = ["# EUR/JPY 15m: prueba dura", "", "```", __doc__.strip(), "```", ""]
    hdr = ["| Caso | Ops | Ops/mes | Acierto | R prom | Factor | Azar mismo horario | Años + | Suerte (semana) |", "|" + "---|" * 9]

    def row(tag, g, months):
        w = (g.dir == 1).mean()
        b = base[base.t.between(g.t.min(), g.t.max())]
        az = w * b[b.dir == 1].R15.mean() + (1 - w) * b[b.dir == -1].R15.mean()
        neg, y = -g.r[g.r <= 0].sum(), g.groupby(g.t.dt.year).r.sum()
        return f"| {tag} | {len(g)} | {len(g) / months:.1f} | {100 * (g.r > 0).mean():.1f}% | {g.r.mean():+.3f} | {g.r[g.r > 0].sum() / neg:.2f} | {az:+.3f} | {(y > 0).sum()}/{len(y)} | {p_week(g):.2%} |", az
    ok = None
    for q, v in sel.items():
        g = pd.concat(v).sort_values("t")
        g = g[g.hora.isin(ASIA)].assign(r=lambda x: x.R15)
        u = one_at_a_time(g)
        r4 = u[u.y >= 2021]
        caro = u.assign(r=u.r - .5 * u.costo)
        L += [f"## top {100 * (1 - q):.1f}%", ""] + hdr
        for tag, x, mo in (("Todas las señales", g, 108), ("**Una a la vez**", u, 108), ("Una a la vez 2021–2024", r4, 47), ("Una a la vez, spread +50%", caro, 108),
                           ("…solo compras", u[u.dir == 1], 108), ("…solo ventas", u[u.dir == -1], 108)):
            t, az = row(tag, x, mo)
            L.append(t)
            if x is u:
                az_u = az
        yy = u.groupby("y").r.agg(["size", "sum"])
        L += ["", "Por año (una a la vez): " + ", ".join(f"{int(k)}: {a:.0f} ops {b:+.1f}R" for k, (a, b) in yy.iterrows())]
        hh = u.groupby("hora").r.agg(["size", "mean"])
        L += ["", "Por hora de México: " + ", ".join(f"{(int(k) - 1) % 24}h: {a:.0f} ops {b:+.2f}R" for k, (a, b) in hh.iterrows()), ""]
        good = u.r.mean() > 0 and p_week(u) < .05 and r4.r.mean() > 0 and u.r.mean() > az_u and caro.r.mean() > 0
        L += [f"**{'PASA' if good else 'NO PASA'}**", ""]
    try:
        from fx.setups_live import _yf
        info = pickle.load(open(P.ROOT / "data/models/setups.pkl", "rb"))["models"]["15min_R15"]
        h, m5 = _yf("EURJPY=X", "1h", "2y"), _yf("EURJPY=X", "5m", "60d")
        d = pd.concat([h[h.index < m5.index[0]], m5])
        d.index = d.index - pd.Timedelta(hours=5)
        x = S.build(PAIR, d, "15min")
        x = x[(x.t >= m5.index[0] - pd.Timedelta(hours=5) + pd.Timedelta(days=2)) & x.hora.isin(ASIA)].copy()
        x["par_id"] = info["pairs"][PAIR]
        for c in [c for c in info["feats"] if c.startswith("s1_")]:
            x[c] = np.nan  # sin velas de 1 minuto para 60 días
        pr = info["model"].predict_proba(x[info["feats"]].to_numpy(float))[:, 1]
        z = one_at_a_time(x[pr >= info["th"][.99]].assign(r=lambda a: a.R15))
        L += ["## Últimos 60 días, nunca vistos (modelo en vivo, sin velas de 1 minuto)", "",
              f"{len(z)} operaciones, acierto {100 * (z.r > 0).mean():.0f}%, R promedio {z.r.mean():+.3f}, total {z.r.sum():+.1f}R. Azar en el mismo horario: {x.R15.mean():+.3f}R." if len(z) else "Sin operaciones."]
    except Exception as exc:
        L += [f"Últimos 60 días: no se pudo ({exc!r})"]
    (P.ROOT / "data/prueba_eurjpy.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


def nasdaq(raw):
    import nuevos_intradia  # noqa: F401  (cambia los instrumentos y costos de S)
    df, feats = frames("1h", raw)
    X = df[feats].to_numpy()
    tr, ca = np.where((df.y <= 2023).to_numpy())[0], np.where((df.y == 2024).to_numpy())[0]
    m = model().fit(X[tr], (df["R1"].to_numpy()[tr] > 0).astype(int))
    pb = m.predict_proba(X[ca])[:, 1]
    pack = {"model": m, "feats": feats, "tf": "1h", "col": "R1", "th": {q: float(np.quantile(pb, q)) for q in (.99, .995)}, "pairs": {p: i for i, p in enumerate(df["pair"].cat.categories)}}
    with open(P.ROOT / "data/models/nasdaq.pkl", "wb") as f:
        pickle.dump(pack, f)
    print(pack["th"], pack["pairs"])


if __name__ == "__main__":
    r = Path(sys.argv[2])
    r.mkdir(exist_ok=True)
    {"eurjpy": eurjpy, "nasdaq": nasdaq}[sys.argv[1]](r)
