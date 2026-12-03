"""¿Existe un patrón común en las pocas entradas intradía que sí ganan?

Diseño (fijado antes de ver resultados):
  - Entradas candidatas: TODOS los cruces del estocástico 14-3-3 (compra y venta) en 15m, 30m y 1h, 5 pares, 2022-2024.
  - Salida fija: stop = 1 ATR, objetivo = 1 ATR (variante: 1.5 ATR), cierre a 16 velas. Costos de cuenta estándar.
  - Para cada entrada se mide el contexto (solo con información disponible en ese momento): tendencia en 4h y diaria,
    fuerza de tendencia (ADX), volatilidad, horario, día, estocástico, RSI, distancia a EMAs, vela de la señal, etc.
  - Entrenamiento: ene-2022 a jun-2023. Calibración del umbral (top 10% y top 5%): jul-dic 2023.
    Prueba bloqueada: 2024 (el modelo nunca la ve antes).
  - Además, un árbol de decisión pequeño (profundidad 3) da el "patrón" en reglas legibles.
  - Éxito: en 2024, el grupo selecto gana después de costos (R promedio > 0, factor >= 1.10, >= 100 ops, suerte < 5%).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.tree import DecisionTreeRegressor, export_text

HD_URL = "https://huggingface.co/datasets/elthariel/histdata_fx_1m/resolve/main"
INST = {"EUR/USD": "eurusd", "GBP/USD": "gbpusd", "USD/JPY": "usdjpy", "EUR/JPY": "eurjpy", "XAU/USD": "xauusd"}
COST = {"EUR/USD": 0.00015, "GBP/USD": 0.00019, "USD/JPY": 0.018, "EUR/JPY": 0.023, "XAU/USD": 0.50}
PIP = {"EUR/USD": 0.0001, "GBP/USD": 0.0001, "USD/JPY": 0.01, "EUR/JPY": 0.01, "XAU/USD": 0.1}
MXN_PIP = {"EUR/USD": 1.95, "GBP/USD": 1.95, "USD/JPY": 1.25, "EUR/JPY": 1.25, "XAU/USD": 1.95}  # 0.01 lote
TFS = ("15min", "30min", "1h")
MAX_BARS = 16
TRAIN_END, CAL_END = pd.Timestamp("2023-07-01", tz="UTC"), pd.Timestamp("2024-01-01", tz="UTC")
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "patron.md"
RNG = np.random.default_rng(3)


def hd_1m(inst: str, raw: Path) -> pd.DataFrame:
    path = raw / f"{inst}.parquet"
    if not path.exists():
        raw.mkdir(parents=True, exist_ok=True)
        print("bajando", inst, flush=True)
        with requests.get(f"{HD_URL}/{inst}/ticks.parquet", stream=True, timeout=300) as r:
            r.raise_for_status()
            with open(path, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    f.write(chunk)
    df = pd.read_parquet(path)
    df.columns = [c.lower() for c in df.columns]
    df.index = pd.to_datetime(df["ts"], utc=True)
    df = df[["open", "high", "low", "close"]].astype(float).sort_index()
    return df[df.index >= pd.Timestamp("2021-10-01", tz="UTC")]


def rs(df, tf):
    return df.resample(tf).agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def atr(d, n=14):
    tr = pd.concat([d["high"] - d["low"], (d["high"] - d["close"].shift()).abs(), (d["low"] - d["close"].shift()).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False).mean()


def htf_trend(m1: pd.DataFrame, tf: str, idx: pd.DatetimeIndex) -> pd.Series:
    """Tendencia de temporalidad mayor (EMA50 vs EMA200 de la vela CERRADA anterior), alineada a idx."""
    h = rs(m1, tf)
    t = np.sign(ema(h["close"], 50) - ema(h["close"], 200))
    t.index = t.index + pd.Timedelta(tf)  # disponible cuando la vela ya cerró
    return t.reindex(idx, method="ffill")


def features_and_labels(pair: str, m1: pd.DataFrame, tf: str) -> pd.DataFrame:
    d = rs(m1, tf)
    c, h, l = d["close"], d["high"], d["low"]
    a = atr(d)
    lo14, hi14 = l.rolling(14).min(), h.rolling(14).max()
    k = (100 * (c - lo14) / (hi14 - lo14)).rolling(3).mean()
    kd = k.rolling(3).mean()
    up = (k > kd) & (k.shift() <= kd.shift())
    dn = (k < kd) & (k.shift() >= kd.shift())
    sig = np.where(up, 1, np.where(dn, -1, 0))
    delta = c.diff()
    g, ls = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(), (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = 100 - 100 / (1 + g / ls.replace(0, np.nan))
    pdm = h.diff().where((h.diff() > -l.diff()) & (h.diff() > 0), 0.0)
    ndm = (-l.diff()).where((-l.diff() > h.diff()) & (-l.diff() > 0), 0.0)
    pdi = 100 * pdm.ewm(alpha=1 / 14, adjust=False).mean() / a
    ndi = 100 * ndm.ewm(alpha=1 / 14, adjust=False).mean() / a
    adx = (100 * (pdi - ndi).abs() / (pdi + ndi)).ewm(alpha=1 / 14, adjust=False).mean()
    e3, e6, e50, e200 = ema(c, 3), ema(c, 6), ema(c, 50), ema(c, 200)
    mid, sd = c.rolling(20).mean(), c.rolling(20).std()
    t4, td = htf_trend(m1, "4h", d.index), htf_trend(m1, "1D", d.index)
    day = rs(m1, "1D")
    pdh = day["high"].shift(1).reindex(d.index.floor("D")).to_numpy()
    pdl = day["low"].shift(1).reindex(d.index.floor("D")).to_numpy()

    idx = np.where(sig != 0)[0]
    idx = idx[(idx > 250) & (idx < len(d) - 1)]
    s = sig[idx]
    feat = pd.DataFrame({
        "t": d.index[idx + 1],
        "dir": s,
        "hora": d.index[idx].hour,
        "dia": d.index[idx].dayofweek,
        "k": k.to_numpy()[idx],
        "k_alineado": np.where(s == 1, k.to_numpy()[idx], 100 - k.to_numpy()[idx]),  # bajo = sobreventa a favor
        "rsi_alineado": np.where(s == 1, rsi.to_numpy()[idx], 100 - rsi.to_numpy()[idx]),
        "adx": adx.to_numpy()[idx],
        "di_alineado": (s * (pdi - ndi).to_numpy()[idx]),
        "atr_rel": (a / c).to_numpy()[idx] * 1e4,
        "atr_pct": a.rolling(200).rank(pct=True).to_numpy()[idx],
        "emas_alineadas": s * (np.sign(e3 - e6) + np.sign(e6 - e50) + np.sign(e50 - e200)).to_numpy()[idx],
        "dist_e50": s * ((c - e50) / a).to_numpy()[idx],
        "pend_e50": s * ((e50 - e50.shift(5)) / a).to_numpy()[idx],
        "tend_4h": s * t4.to_numpy()[idx],
        "tend_diaria": s * td.to_numpy()[idx],
        "bb_pos": s * ((c - mid) / (2 * sd)).to_numpy()[idx],
        "vela_a_favor": s * np.sign(c - d["open"]).to_numpy()[idx],
        "cuerpo_rango": ((c - d["open"]).abs() / (h - l)).to_numpy()[idx],
        "dist_max_ayer": ((pdh[idx] - c.to_numpy()[idx]) / a.to_numpy()[idx]),
        "dist_min_ayer": ((c.to_numpy()[idx] - pdl[idx]) / a.to_numpy()[idx]),
    })
    # resultado (stop 1 ATR; objetivo 1 y 1.5 ATR)
    o, hh, ll, cc, aa = d["open"].to_numpy(), h.to_numpy(), l.to_numpy(), c.to_numpy(), a.to_numpy()
    for m, col in ((1.0, "R1"), (1.5, "R15")):
        out = np.empty(len(idx))
        for n, (i, sd_) in enumerate(zip(idx, s)):
            e, risk = i + 1, aa[i]
            ent = o[e]
            sl, tp = ent - sd_ * risk, ent + sd_ * m * risk
            r, j = None, e
            for j in range(e, min(len(d), e + MAX_BARS)):
                if (ll[j] <= sl) if sd_ == 1 else (hh[j] >= sl):
                    r = -1.0
                    break
                if (hh[j] >= tp) if sd_ == 1 else (ll[j] <= tp):
                    r = m
                    break
            if r is None:
                r = (cc[j] - ent) * sd_ / risk
            out[n] = r - COST[pair] / risk
        feat[col] = out
    feat["pips_riesgo"] = aa[idx] / PIP[pair]
    feat["pair"], feat["tf"] = pair, tf
    return feat.dropna()


def stats(r) -> dict:
    r = np.asarray(r, float)
    if len(r) < 2:
        return {"n": len(r), "win": 0, "avg": 0, "pf": 0, "p": 1.0}
    loss = -r[r <= 0].sum()
    means = np.array([RNG.choice(r, len(r)).mean() for _ in range(3000)])
    return {"n": len(r), "win": round(100 * (r > 0).mean(), 1), "avg": round(r.mean(), 3),
            "pf": round(r[r > 0].sum() / loss, 2) if loss > 0 else 9.99, "p": float((means <= 0).mean())}


FEATS = ["dir", "hora", "dia", "k", "k_alineado", "rsi_alineado", "adx", "di_alineado", "atr_rel", "atr_pct",
         "emas_alineadas", "dist_e50", "pend_e50", "tend_4h", "tend_diaria", "bb_pos", "vela_a_favor",
         "cuerpo_rango", "dist_max_ayer", "dist_min_ayer", "par_id"]


def main() -> int:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "raw"
    frames = []
    for pair, inst in INST.items():
        m1 = hd_1m(inst, raw)
        for tf in TFS:
            f = features_and_labels(pair, m1, tf)
            frames.append(f)
            print(pair, tf, len(f), "entradas", flush=True)
        del m1
    df = pd.concat(frames, ignore_index=True)
    df = df[df["t"] >= pd.Timestamp("2022-01-01", tz="UTC")]
    df["par_id"] = df["pair"].astype("category").cat.codes
    tr, ca, te = df[df["t"] < TRAIN_END], df[(df["t"] >= TRAIN_END) & (df["t"] < CAL_END)], df[df["t"] >= CAL_END]
    days_te = max((te["t"].max() - te["t"].min()).days * 5 / 7, 1)

    L = ["# ¿Hay un patrón en las pocas entradas intradía que sí ganan?", "",
         f"{len(df):,} entradas candidatas (todos los cruces del estocástico en 15m/30m/1h, 5 pares, 2022–2024), "
         "con costos de cuenta estándar. El modelo aprende con ene-2022 a jun-2023, fija su umbral con jul–dic 2023 "
         "y se prueba en 2024, que nunca vio.", ""]
    ok_any = False
    for tf in TFS + ("todas",):
        for col, lab in (("R1", "objetivo 1 ATR"), ("R15", "objetivo 1.5 ATR")):
            sel = (lambda x: x) if tf == "todas" else (lambda x, tf=tf: x[x["tf"] == tf])
            a, b, c_ = sel(tr), sel(ca), sel(te)
            if len(a) < 500 or len(c_) < 200:
                continue
            X = lambda x: x[FEATS].to_numpy()
            y = (a[col] > 0).astype(int)
            model = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=15,
                                                   min_samples_leaf=200, l2_regularization=1.0, random_state=0)
            model.fit(X(a), y)
            pb, pt = model.predict_proba(X(b))[:, 1], model.predict_proba(X(c_))[:, 1]
            base = stats(c_[col])
            L += [f"## {tf} · stop 1 ATR · {lab}", "",
                  "| Grupo (en 2024) | Operaciones | Por día | Acierto | R promedio | Factor | Suerte | Pesos/op (0.01 lote) |",
                  "|---|---|---|---|---|---|---|---|"]
            peso = (c_["pips_riesgo"] * c_["pair"].map(MXN_PIP)).to_numpy()
            L.append(f"| Todas las entradas | {base['n']} | {base['n'] / days_te:.1f} | {base['win']}% | {base['avg']:+} | {base['pf']} | {base['p']:.0%} | "
                     f"{np.mean(c_[col].to_numpy() * peso):+.1f} |")
            for q in (0.90, 0.95, 0.99, 0.995, 0.998):
                thr = np.quantile(pb, q)
                mask = pt >= thr
                s = stats(c_[col].to_numpy()[mask])
                ok = s["avg"] > 0 and s["pf"] >= 1.10 and s["n"] >= 100 and s["p"] < 0.05
                ok_any |= ok
                L.append(f"| Top {round((1 - q) * 100, 1):g}% del modelo | {s['n']} | {s['n'] / days_te:.1f} | {s['win']}% | {s['avg']:+} | {s['pf']} | "
                         f"{s['p']:.0%} | {np.mean(c_[col].to_numpy()[mask] * peso[mask]) if mask.any() else 0:+.1f} | {'✅' if ok else ''}")
            # patrón legible: árbol pequeño sobre el R
            tree = DecisionTreeRegressor(max_depth=3, min_samples_leaf=max(300, len(a) // 50), random_state=0)
            tree.fit(a[FEATS], a[col])
            leaf_tr, leaf_te = tree.apply(a[FEATS]), tree.apply(c_[FEATS])
            best_leaf = pd.Series(a[col].to_numpy()).groupby(leaf_tr).mean().idxmax()
            s_tr = stats(a[col].to_numpy()[leaf_tr == best_leaf])
            s_te = stats(c_[col].to_numpy()[leaf_te == best_leaf])
            L += ["", f"Mejor patrón del árbol: en entrenamiento {s_tr['n']} ops, acierto {s_tr['win']}%, R {s_tr['avg']:+}; "
                      f"**en 2024: {s_te['n']} ops, acierto {s_te['win']}%, R {s_te['avg']:+}, factor {s_te['pf']}**.", "",
                  "```", export_text(tree, feature_names=FEATS, decimals=2)[:1800], "```", ""]
            print(tf, col, "listo", flush=True)
    L += ["## Conclusión",
          "**Sí hay un grupo selecto que gana en datos nuevos (ver ✅).**" if ok_any else
          "**No apareció un patrón que gane en datos nuevos.** El modelo puede subir un poco el acierto, "
          "pero el grupo selecto no supera los costos en 2024."]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
