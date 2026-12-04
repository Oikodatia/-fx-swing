"""Búsqueda de setups de alta probabilidad: todas las herramientas, varios marcos de tiempo, 11 pares.

Uso: python setups_study.py <tf> <raw_dir>     (tf: 5min, 15min, 1h, 4h)

Diseño (fijado antes de ver resultados):
  - Entradas candidatas: vela donde dispara al menos un gatillo (estocástico, cruce EMA 3/6, ruptura de 20 velas,
    RSI saliendo de 30/70, regreso dentro de Bollinger, envolvente, pin bar). Entrada a la apertura de la vela siguiente.
  - Salida: stop 1 ATR; objetivo 1 ATR (R1) o 1.5 ATR (R15); cierre a 16 velas. Costos de cuenta estándar.
  - Contexto: indicadores, patrones de vela, hora/día/día del mes, tendencia en 2 marcos mayores, velas de 2 marcos menores,
    rango del día, números redondos.
  - Walk-forward anual 2016-2024: aprende con 2010..Y-2, fija umbral con Y-1, prueba en Y (nunca visto).
  - Salida: tabla de celdas (marco, objetivo, filtro, par, sesión) con operaciones, acierto, R, factor y p-valor.
    El reporte final (setups_report.py) corrige por pruebas múltiples (FDR) y exige ganancia en 2/3 de los años.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.ensemble import HistGradientBoostingClassifier

import patron2_study as P

INST = {"EUR/USD": "eurusd", "GBP/USD": "gbpusd", "USD/JPY": "usdjpy", "EUR/JPY": "eurjpy", "XAU/USD": "xauusd",
        "AUD/USD": "audusd", "USD/CAD": "usdcad", "USD/CHF": "usdchf", "GBP/JPY": "gbpjpy", "AUD/JPY": "audjpy",
        "EUR/GBP": "eurgbp"}
COST = {"EUR/USD": 0.00015, "GBP/USD": 0.00019, "USD/JPY": 0.018, "EUR/JPY": 0.023, "XAU/USD": 0.50,
        "AUD/USD": 0.00018, "USD/CAD": 0.00022, "USD/CHF": 0.00020, "GBP/JPY": 0.030, "AUD/JPY": 0.022,
        "EUR/GBP": 0.00018}
PIP = {p: (0.01 if "JPY" in p else 0.1 if p == "XAU/USD" else 0.0001) for p in INST}
MXN_PIP = {"EUR/USD": 1.95, "GBP/USD": 1.95, "USD/JPY": 1.25, "EUR/JPY": 1.25, "XAU/USD": 1.95, "AUD/USD": 1.95,
           "USD/CAD": 1.40, "USD/CHF": 2.40, "GBP/JPY": 1.25, "AUD/JPY": 1.25, "EUR/GBP": 2.50}  # 0.01 lote
HTF = {"5min": ("1h", "4h"), "15min": ("4h", "1D"), "1h": ("4h", "1D"), "4h": ("1D", "1W")}
SMALL = {"5min": ("1min",), "15min": ("1min", "5min"), "1h": ("5min", "15min"), "4h": ("15min", "1h")}
MAXB = 16
YEARS = range(2016, 2025)
QS = (0.99, 0.995, 0.998, 0.999)
MAX_TRAIN = 1_500_000
TRIG = ["g_estoc", "g_ema", "g_ruptura", "g_rsi", "g_bb", "g_envolvente", "g_pinbar"]
# Sesiones en hora del dato (Nueva York sin horario de verano). México = hora del dato - 1.
SES = [("Asia (17-02 MX)", (18, 19, 20, 21, 22, 23, 0, 1, 2)), ("Londres (02-07 MX)", (3, 4, 5, 6, 7)),
       ("Nueva York (07-12 MX)", (8, 9, 10, 11, 12)), ("Tarde (12-17 MX)", (13, 14, 15, 16, 17))]


def trend(m1, tf, idx):
    h = P.rs(m1, tf)
    fast, slow = (20, 50) if tf in ("1D", "1W") else (50, 200)
    t = np.sign(P.ema(h["close"], fast) - P.ema(h["close"], slow))
    t.index = t.index + (pd.Timedelta(0) if tf == "1W" else pd.Timedelta(tf))  # semanal: etiqueta = cierre
    t = t[~t.index.duplicated(keep="last")]
    t.index = t.index.astype("datetime64[ns, UTC]")
    left = pd.DataFrame({"t": pd.DatetimeIndex(idx).astype("datetime64[ns, UTC]")})
    return pd.merge_asof(left, t.rename("v").rename_axis("t").reset_index(), on="t")["v"].to_numpy()


def labels(o, h, l, c, a, idx, s, m, cost):
    out = np.empty(len(idx), np.float32)
    hw = np.lib.stride_tricks.sliding_window_view(h, MAXB)
    lw = np.lib.stride_tricks.sliding_window_view(l, MAXB)
    for st in range(0, len(idx), 200_000):
        ii, ss = idx[st:st + 200_000], s[st:st + 200_000]
        ent, risk = o[ii + 1], a[ii]
        H, L = hw[ii + 1], lw[ii + 1]
        sl, tp = ent - ss * risk, ent + ss * m * risk
        hit_sl = np.where(ss[:, None] == 1, L <= sl[:, None], H >= sl[:, None])
        hit_tp = np.where(ss[:, None] == 1, H >= tp[:, None], L <= tp[:, None])
        f_sl = np.where(hit_sl.any(1), hit_sl.argmax(1), MAXB)
        f_tp = np.where(hit_tp.any(1), hit_tp.argmax(1), MAXB)
        r = np.where(f_sl <= f_tp, np.where(f_sl < MAXB, -1.0, (c[ii + MAXB] - ent) * ss / risk), m)
        out[st:st + 200_000] = r - cost / risk
    return out


def build(pair, m1, tf, live=False):
    d = P.rs(m1, tf)
    o, c, h, l = d["open"], d["close"], d["high"], d["low"]
    a = P.atr(d)
    lo14, hi14 = l.rolling(14).min(), h.rolling(14).max()
    k = (100 * (c - lo14) / (hi14 - lo14)).rolling(3).mean()
    kd = k.rolling(3).mean()
    dl = c.diff()
    g, ls = dl.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(), (-dl.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = 100 - 100 / (1 + g / ls.replace(0, np.nan))
    pdm = h.diff().where((h.diff() > -l.diff()) & (h.diff() > 0), 0.0)
    ndm = (-l.diff()).where((-l.diff() > h.diff()) & (-l.diff() > 0), 0.0)
    pdi, ndi = 100 * pdm.ewm(alpha=1 / 14, adjust=False).mean() / a, 100 * ndm.ewm(alpha=1 / 14, adjust=False).mean() / a
    adx = (100 * (pdi - ndi).abs() / (pdi + ndi)).ewm(alpha=1 / 14, adjust=False).mean()
    e3, e6, e20, e50, e200 = (P.ema(c, n) for n in (3, 6, 20, 50, 200))
    mid, sd = c.rolling(20).mean(), c.rolling(20).std()
    up_b, lo_b = mid + 2 * sd, mid - 2 * sd
    macd = P.ema(c, 12) - P.ema(c, 26)
    mh = macd - P.ema(macd, 9)
    body, rng = (c - o), (h - l).replace(0, np.nan)
    low_w, up_w = np.minimum(o, c) - l, h - np.maximum(o, c)

    def cross(x, y):
        return np.where((x > y) & (x.shift() <= y.shift()), 1, np.where((x < y) & (x.shift() >= y.shift()), -1, 0))

    trig = {
        "g_estoc": cross(k, kd),
        "g_ema": cross(e3, e6),
        "g_ruptura": np.where(c > h.shift().rolling(20).max(), 1, np.where(c < l.shift().rolling(20).min(), -1, 0)),
        "g_rsi": np.where((rsi > 30) & (rsi.shift() <= 30), 1, np.where((rsi < 70) & (rsi.shift() >= 70), -1, 0)),
        "g_bb": np.where((c > lo_b) & (c.shift() <= lo_b.shift()), 1, np.where((c < up_b) & (c.shift() >= up_b.shift()), -1, 0)),
        "g_envolvente": np.where((body > 0) & (body.shift() < 0) & (c >= o.shift()) & (o <= c.shift()), 1,
                                 np.where((body < 0) & (body.shift() > 0) & (c <= o.shift()) & (o >= c.shift()), -1, 0)),
        "g_pinbar": np.where((low_w > 2 * body.abs()) & (low_w > 0.6 * rng), 1,
                             np.where((up_w > 2 * body.abs()) & (up_w > 0.6 * rng), -1, 0)),
    }
    tot = sum(trig.values())
    sig = np.sign(tot)
    idx = np.where(sig != 0)[0]
    idx = idx[(idx > 250) & ((idx >= len(d) - 3) if live else (idx < len(d) - MAXB - 1))]
    s = sig[idx].astype(np.int8)
    day = d.index.floor("D")
    hd_, ld_ = h.groupby(day).cummax(), l.groupby(day).cummin()
    dday = P.rs(m1, "1D")
    pdh = dday["high"].shift(1).reindex(day).to_numpy()
    pdl = dday["low"].shift(1).reindex(day).to_numpy()
    A, C = a.to_numpy(), c.to_numpy()
    rd = 50 * PIP[pair] if pair != "XAU/USD" else 10.0
    ix = d.index[idx]
    v = lambda x: (x.to_numpy() if hasattr(x, "to_numpy") else x)[idx]
    f = {
        "t": d.index[idx] + pd.Timedelta(tf) if live else d.index[idx + 1], "dir": s, "hora": ix.hour, "dia": ix.dayofweek, "dia_mes": ix.day,
        **{n: s * trig[n][idx] for n in TRIG},
        "n_gatillos": s * tot[idx],
        "k_al": np.where(s == 1, v(k), 100 - v(k)), "rsi_al": np.where(s == 1, v(rsi), 100 - v(rsi)),
        "adx": v(adx), "di_al": s * v(pdi - ndi),
        "atr_rel": v(a / c) * 1e4, "atr_pct": v(a.rolling(200).rank(pct=True)),
        "emas_al": s * v(np.sign(e3 - e6) + np.sign(e6 - e20) + np.sign(e20 - e50) + np.sign(e50 - e200)),
        "dist_e50": s * v((c - e50) / a), "dist_e200": s * v((c - e200) / a), "pend_e50": s * v((e50 - e50.shift(5)) / a),
        "macd_al": s * v(mh / a), "bb_pos": s * v((c - mid) / (2 * sd)), "bb_ancho": v((4 * sd / a)),
        "vela_al": s * v(np.sign(body)), "cuerpo_rango": v(body.abs() / rng),
        "mecha_al": np.where(s == 1, v(low_w / rng), v(up_w / rng)),
        "ret1": s * v(c.diff() / a), "ret4": s * v(c.diff(4) / a), "ret16": s * v(c.diff(16) / a),
        "vol_rel": v(rng / rng.rolling(20).mean()),
        "pos_dia": np.where(s == 1, v((c - ld_) / (hd_ - ld_)), 1 - v((c - ld_) / (hd_ - ld_))),
        "dist_max_ayer": (pdh[idx] - C[idx]) / A[idx], "dist_min_ayer": (C[idx] - pdl[idx]) / A[idx],
        "dist_redondo": (C[idx] % rd) / rd,
    }
    for j, t_ in enumerate(HTF[tf]):
        f[f"tend{j + 1}"] = s * trend(m1, t_, ix)
    close_t = ix + pd.Timedelta(tf)
    for j in range(2):
        tag = f"s{j + 1}_"
        if j < len(SMALL[tf]):
            sf = P.small_tf(m1, SMALL[tf][j], close_t, SMALL[tf][j])
            f[tag + "emas"] = s * sf["emas"].to_numpy()
            f[tag + "k"] = np.where(s == 1, sf["k"].to_numpy(), 100 - sf["k"].to_numpy())
            f[tag + "kd"] = s * sf["kd"].to_numpy()
            f[tag + "pend"] = s * sf["pend"].to_numpy()
            f[tag + "rango"] = sf["rango"].to_numpy()
        else:
            for n in ("emas", "k", "kd", "pend", "rango"):
                f[tag + n] = np.full(len(idx), np.nan)
    df = pd.DataFrame(f)
    if live:
        df["atr"], df["close"], df["bar"] = A[idx], C[idx], ix
        df["pair"] = pair
        return df
    oo, hh, ll, cc = (x.to_numpy() for x in (o, h, l, c))
    df["R1"] = labels(oo, hh, ll, cc, A, idx, s, 1.0, COST[pair])
    df["R15"] = labels(oo, hh, ll, cc, A, idx, s, 1.5, COST[pair])
    df["peso"] = (A[idx] / PIP[pair] * MXN_PIP[pair]).astype(np.float32)
    df["pair"] = pair
    num = [x for x in df.columns if x not in ("t", "pair")]
    df[num] = df[num].astype(np.float32)
    return df[np.isfinite(df["R1"]) & np.isfinite(df["R15"])]


FEATS = None


def pval(r):
    if len(r) < 3 or r.std() == 0:
        return 1.0
    return float(1 - norm.cdf(r.mean() / (r.std(ddof=1) / np.sqrt(len(r)))))


def recent(gg):
    """Últimos 4 años con datos (2021-2024): operaciones, acierto, R promedio y pesos por operación."""
    g = gg[gg["y"] >= 2021]
    r = g["r"].to_numpy(dtype=float)
    if not len(r):
        return {"ops": 0, "acierto": None, "R": None, "pesos": None}
    return {"ops": len(r), "acierto": round(100 * (r > 0).mean(), 1), "R": round(r.mean(), 3),
            "pesos": round(float((r * g["peso"].to_numpy()).mean()), 2)}


def main() -> int:
    tf = sys.argv[1]
    raw = Path(sys.argv[2]) if len(sys.argv) > 2 else P.ROOT / "raw"
    frames = []
    for pair, inst in INST.items():
        m1 = P.hd_1m(inst, raw)
        frames.append(build(pair, m1, tf))
        print(tf, pair, len(frames[-1]), "entradas", flush=True)
        del m1
    df = pd.concat(frames, ignore_index=True)
    del frames
    df = df[df["t"] >= P.START].reset_index(drop=True)
    df["pair"] = df["pair"].astype("category")
    df["par_id"] = df["pair"].cat.codes.astype(np.float32)
    df["y"] = df["t"].dt.year
    feats = [x for x in df.columns if x not in ("t", "pair", "y", "R1", "R15", "peso") and df[x].notna().any()]
    hour = df["hora"].to_numpy()
    ses = np.full(len(df), "", dtype=object)
    for name, hrs in SES:
        ses[np.isin(hour, hrs)] = name
    df["ses"] = ses
    rng = np.random.default_rng(0)
    cells = []
    sel_rows = []
    X = df[feats].to_numpy()
    for col in ("R1", "R15"):
        for Y in YEARS:
            tr = np.where((df["y"] < Y - 1).to_numpy())[0]
            if len(tr) > MAX_TRAIN:
                tr = np.sort(rng.choice(tr, MAX_TRAIN, replace=False))
            ca = np.where((df["y"] == Y - 1).to_numpy())[0]
            te = np.where((df["y"] == Y).to_numpy())[0]
            if len(te) == 0:
                continue
            m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                                               min_samples_leaf=500, l2_regularization=1.0, random_state=0)
            m.fit(X[tr], (df[col].to_numpy()[tr] > 0).astype(int))
            pb, pt = m.predict_proba(X[ca])[:, 1], m.predict_proba(X[te])[:, 1]
            for q in QS:
                th = np.quantile(pb, q)
                keep = te[pt >= th]
                sel_rows.append(pd.DataFrame({"i": keep, "col": col, "q": q}))
            print(tf, col, Y, "listo", flush=True)
    sel = pd.concat(sel_rows, ignore_index=True)
    for (col, q), g in sel.groupby(["col", "q"]):
        sub = df.loc[g["i"].to_numpy(), ["pair", "ses", "y", col, "peso"]].rename(columns={col: "r"})
        groups = [("Todos", "Todas", sub)]
        for p_, gp in sub.groupby("pair", observed=True):
            groups.append((p_, "Todas", gp))
            for s_, gs in gp.groupby("ses"):
                groups.append((p_, s_, gs))
        for p_, s_, gg in groups:
            r = gg["r"].to_numpy(dtype=float)
            if len(r) < 10:
                continue
            yy = gg.groupby("y")["r"].agg(["mean", "size"])
            yy = yy[yy["size"] >= 3]
            loss = -r[r <= 0].sum()
            cells.append({"tf": tf, "objetivo": "1 ATR" if col == "R1" else "1.5 ATR", "filtro": f"top {round((1 - q) * 100, 2):g}%",
                          "par": p_, "sesion": s_, "ops": len(r), "ops_mes": round(len(r) / 108, 2),
                          "acierto": round(100 * (r > 0).mean(), 1), "R": round(r.mean(), 3),
                          "factor": round(r[r > 0].sum() / loss, 2) if loss > 0 else 9.99,
                          "pesos_op": round(float((r * gg["peso"].to_numpy()).mean()), 2),
                          "anios_pos": int((yy["mean"] > 0).sum()), "anios": int(len(yy)),
                          "r2024": round(float(gg.loc[gg["y"] == 2024, "r"].mean()), 3) if (gg["y"] == 2024).any() else None,
                          "p": pval(r),
                          **{f"rec_{k}": v for k, v in recent(gg).items()}})
    out = P.ROOT / "data" / "setups"
    out.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(cells).to_csv(out / f"celdas_{tf}.csv", index=False)
    print("celdas", len(cells))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
