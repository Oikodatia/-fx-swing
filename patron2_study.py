"""Patrón 15m (versión 2): historia 2010-2024 y contexto de velas de 1 y 5 minutos.

Entrenamiento 2010-2019, calibración del umbral 2020-2021, prueba bloqueada 2022-2024 (3 años).
Se comparan dos modelos: solo contexto de 15m/4h/diario vs. el mismo + tendencia y momentum en 1m y 5m.
---
Versión 1:
¿Existe un patrón común en las pocas entradas intradía que sí ganan?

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
TFS = ("15min",)
MAX_BARS = 16
TRAIN_END, CAL_END = pd.Timestamp("2020-01-01", tz="UTC"), pd.Timestamp("2022-01-01", tz="UTC")
START = pd.Timestamp("2010-01-01", tz="UTC")
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "patron2.md"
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
    df = df[~df.index.duplicated(keep="last")]  # HistData trae algunos minutos repetidos (cambios de horario)
    return df[df.index >= START - pd.Timedelta(days=90)]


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


def small_tf(m1: pd.DataFrame, tf: str, at: pd.DatetimeIndex, step: str) -> pd.DataFrame:
    """Indicadores de una temporalidad chica (1m o 5m) en el momento 'at' (solo velas ya cerradas)."""
    x = m1 if tf == "1min" else rs(m1, tf)
    c, h, l = x["close"], x["high"], x["low"]
    a = atr(x)
    lo, hi = l.rolling(14).min(), h.rolling(14).max()
    k = (100 * (c - lo) / (hi - lo)).rolling(3).mean()
    f = pd.DataFrame({
        "emas": np.sign(ema(c, 3) - ema(c, 6)) + np.sign(ema(c, 6) - ema(c, 20)) + np.sign(ema(c, 20) - ema(c, 50)),
        "k": k,
        "kd": k - k.rolling(3).mean(),
        "pend": (c - c.shift(5)) / a,
        "rango": (h - l) / a,
    }, index=x.index)
    f.index = f.index + pd.Timedelta(step)  # disponible al cierre de esa vela
    f = f[~f.index.duplicated(keep="last")]
    out = pd.merge_asof(pd.DataFrame({"t": at}), f.rename_axis("t").reset_index(), on="t")  # 'at' ya viene ordenado
    return out.drop(columns="t").set_index(at)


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
    close_t = d.index[idx] + pd.Timedelta(tf)  # momento de decisión: cierre de la vela de 15m
    for small, step in (("1min", "1min"), ("5min", "5min")):
        sf = small_tf(m1, small, close_t, step)
        tag = small.replace("min", "m")
        feat[f"{tag}_emas"] = s * sf["emas"].to_numpy()
        feat[f"{tag}_k"] = np.where(s == 1, sf["k"].to_numpy(), 100 - sf["k"].to_numpy())
        feat[f"{tag}_kd"] = s * sf["kd"].to_numpy()
        feat[f"{tag}_pend"] = s * sf["pend"].to_numpy()
        feat[f"{tag}_rango"] = sf["rango"].to_numpy()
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
MTF = [f"{t}_{n}" for t in ("1m", "5m") for n in ("emas", "k", "kd", "pend", "rango")]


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
    df = df[df["t"] >= START]
    df["par_id"] = df["pair"].astype("category").cat.codes
    tr, ca, te = df[df["t"] < TRAIN_END], df[(df["t"] >= TRAIN_END) & (df["t"] < CAL_END)], df[df["t"] >= CAL_END]
    weeks = max((te["t"].max() - te["t"].min()).days / 7, 1)
    L = ["# Patrón 15m con historia larga y velas de 1m/5m", "",
         f"{len(df):,} entradas (cruces del estocástico en 15m, 5 pares, {df['t'].min():%Y}–{df['t'].max():%Y}). "
         f"Entrenamiento {tr['t'].min():%Y}–2019 ({len(tr):,}), calibración 2020–2021 ({len(ca):,}), "
         f"**prueba bloqueada 2022–2024 ({len(te):,})**. Costos de cuenta estándar.", ""]
    best_ok = []
    for col, lab in (("R15", "objetivo 1.5 ATR"), ("R1", "objetivo 1 ATR")):
        for name, feats in (("Solo 15m/4h/diario", FEATS), ("+ velas de 1m y 5m", FEATS + MTF)):
            model = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
                                                   min_samples_leaf=400, l2_regularization=1.0, random_state=0)
            model.fit(tr[feats].to_numpy(), (tr[col] > 0).astype(int))
            pb = model.predict_proba(ca[feats].to_numpy())[:, 1]
            pt = model.predict_proba(te[feats].to_numpy())[:, 1]
            peso = (te["pips_riesgo"] * te["pair"].map(MXN_PIP)).to_numpy()
            L += [f"## Stop 1 ATR · {lab} · {name}", "",
                  "| Grupo (2022–2024) | Ops | Por semana | Acierto | R prom | Factor | Suerte | Pesos/op (0.01) | 2022 | 2023 | 2024 |",
                  "|---|---|---|---|---|---|---|---|---|---|---|"]
            for q in (0.0, 0.90, 0.99, 0.995, 0.998):
                mask = pt >= (np.quantile(pb, q) if q else -1)
                r = te[col].to_numpy()[mask]
                s_ = stats(r)
                yrs = te["t"].dt.year.to_numpy()[mask]
                by = " | ".join(f"{r[yrs == y].mean():+.2f} ({(yrs == y).sum()})" if (yrs == y).any() else "–" for y in (2022, 2023, 2024))
                ok = s_["avg"] > 0 and s_["pf"] >= 1.10 and s_["n"] >= 100 and s_["p"] < 0.05 and all(
                    r[yrs == y].mean() > 0 for y in (2022, 2023, 2024) if (yrs == y).sum() >= 10)
                if ok:
                    best_ok.append(f"{lab} · {name} · top {round((1 - q) * 100, 1):g}%")
                g = "Todas" if not q else f"Top {round((1 - q) * 100, 1):g}%"
                L.append(f"| {g} | {s_['n']} | {s_['n'] / weeks:.1f} | {s_['win']}% | {s_['avg']:+} | {s_['pf']} | {s_['p']:.0%} | "
                         f"{np.mean(r * peso[mask]) if mask.any() else 0:+.1f} | {by} | {'✅' if ok else ''}")
            L.append("")
            print(col, name, "listo", flush=True)
    L += ["Columnas 2022/2023/2024: R promedio de ese año (número de operaciones).", "",
          "## Conclusión",
          ("**Pasan (ganan en los 3 años, con suficiente muestra):** " + "; ".join(best_ok)) if best_ok else
          "**Ningún grupo gana de forma consistente en 2022–2024.**"]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
