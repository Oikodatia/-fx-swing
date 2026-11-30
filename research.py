"""Validación estadística de la estrategia activa + evaluación de un filtro de machine learning.

1) Significancia (bootstrap): ¿la ganancia promedio por operación pudo ser suerte?
2) Monte Carlo: reordena las operaciones miles de veces para estimar caídas y rachas posibles.
3) Walk-forward: repite "elegir con el pasado, probar en el futuro" en varias ventanas.
4) Filtro ML (meta-etiquetado): un modelo aprende qué señales suelen ganar.
   Regla fijada ANTES de ver resultados: se activa solo si, fuera de muestra,
   mejora el factor de beneficio en >= 0.15, mejora el R promedio y conserva >= 40% de las señales.

Resultados: data/validacion.md (y data/ml_filter.pkl solo si el filtro se aprueba).
"""
import json
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from fx import config
from fx.backtest import run_backtest
from fx.data import download, resample_ohlc
from fx.strategy import add_indicators

OUT = Path(__file__).parent / "data"
RNG = np.random.default_rng(42)
P = config.STRATEGY
N_FOLDS = 6


# ---------------- utilidades ----------------
def pf(r: pd.Series):
    loss = -r[r <= 0].sum()
    return round(float(r[r > 0].sum() / loss), 2) if loss > 0 else None


def summary(r: pd.Series) -> dict:
    if len(r) == 0:
        return {"n": 0, "acierto": None, "pf": None, "R_prom": None, "R_total": 0.0}
    return {
        "n": int(len(r)),
        "acierto": round(100 * float((r > 0).mean()), 1),
        "pf": pf(r),
        "R_prom": round(float(r.mean()), 3),
        "R_total": round(float(r.sum()), 1),
    }


def max_drawdown(r: np.ndarray) -> float:
    cum = np.cumsum(r)
    return float((cum - np.maximum.accumulate(cum)).min())


def max_streak(r: np.ndarray) -> int:
    best = cur = 0
    for x in r:
        cur = cur + 1 if x <= 0 else 0
        best = max(best, cur)
    return best


def load_data(tf: str) -> dict:
    out = {}
    for pair, sym in config.PAIRS.items():
        interval, period = config.HISTORY[tf]
        raw = download(sym, interval, period)
        out[pair] = resample_ohlc(raw, "4h") if tf == "4h" else raw
    return out


# ---------------- 1-2) significancia y Monte Carlo ----------------
def bootstrap_and_mc(r: np.ndarray, n: int = 10000) -> dict:
    means = np.array([RNG.choice(r, len(r), replace=True).mean() for _ in range(n)])
    p_value = float((means <= 0).mean())
    ci = np.percentile(means, [2.5, 97.5])
    dds, streaks, finals = [], [], []
    for _ in range(5000):
        s = RNG.permutation(r)
        dds.append(max_drawdown(s))
        streaks.append(max_streak(s))
        # 1 año aproximado de operaciones, remuestreado con reemplazo
        year = RNG.choice(r, max(1, int(len(r) / 2)), replace=True)
        finals.append(float(np.prod(1 + year / 100) - 1) * 100)
    return {
        "p_value": round(p_value, 4),
        "ic95_R_prom": [round(float(ci[0]), 3), round(float(ci[1]), 3)],
        "dd_mediana_R": round(float(np.median(dds)), 1),
        "dd_peor5pct_R": round(float(np.percentile(dds, 5)), 1),
        "racha_mediana": int(np.median(streaks)),
        "racha_peor5pct": int(np.percentile(streaks, 95)),
        "año_rend_mediana_pct": round(float(np.median(finals)), 1),
        "año_rend_peor5pct_pct": round(float(np.percentile(finals, 5)), 1),
        "año_prob_perdida_pct": round(100 * float((np.array(finals) < 0).mean()), 1),
    }


# ---------------- 3) walk-forward ----------------
def wf_grid():
    import itertools

    for (rl, rs), sl, tp in itertools.product([(40, 60), (30, 70), (50, 50)], [1.0, 1.5, 2.0], [1.5, 2.0, 3.0]):
        yield {"timeframe": "4h", "family": "pullback", "rsi_long": rl, "rsi_short": rs, "sl_atr": sl, "tp_r": tp}
    for dc, sl, tp in itertools.product([20, 55], [1.0, 1.5, 2.0], [1.5, 2.0, 3.0]):
        yield {"timeframe": "4h", "family": "breakout", "donchian": dc, "sl_atr": sl, "tp_r": tp}


def walk_forward(data4h: dict) -> pd.DataFrame:
    trades = {}
    for k, v in enumerate(wf_grid()):
        parts = []
        for pair, df in data4h.items():
            t = run_backtest(add_indicators(df, v), v, spread=config.SPREAD.get(pair, 0.0))
            if not t.empty:
                parts.append(t[["entrada_fecha", "R"]])
        trades[k] = (v, pd.concat(parts).sort_values("entrada_fecha") if parts else pd.DataFrame(columns=["entrada_fecha", "R"]))
    active = []
    for pair, df in data4h.items():
        t = run_backtest(add_indicators(df, P), P, spread=config.SPREAD.get(pair, 0.0))
        active.append(t[["entrada_fecha", "R"]])
    active = pd.concat(active).sort_values("entrada_fecha")

    start = max(df.index[0] for df in data4h.values()) + pd.Timedelta(days=40)  # tras calentar EMA200
    end = min(df.index[-1] for df in data4h.values())
    edges = pd.date_range(start, end, periods=N_FOLDS + 1)
    rows = []
    for f in range(2, N_FOLDS):
        train_end, test_end = edges[f], edges[f + 1]
        best, best_pf = None, -1
        for k, (v, t) in trades.items():
            tr = t[t["entrada_fecha"] < train_end]["R"]
            if len(tr) >= 40 and (pf(tr) or 0) > best_pf:
                best, best_pf = k, pf(tr)
        v, t = trades[best]
        test = t[(t["entrada_fecha"] >= train_end) & (t["entrada_fecha"] < test_end)]["R"]
        act = active[(active["entrada_fecha"] >= train_end) & (active["entrada_fecha"] < test_end)]["R"]
        rows.append(
            {
                "ventana_prueba": f"{train_end:%Y-%m-%d} a {test_end:%Y-%m-%d}",
                "elegida_con_pasado": f"{v['family']} " + (f"{v.get('donchian')}" if v["family"] == "breakout" else f"RSI {v['rsi_long']}/{v['rsi_short']}") + f", stop {v['sl_atr']}, 1:{v['tp_r']:g}",
                "pf_pasado": best_pf,
                "pf_futuro": pf(test),
                "R_futuro": round(float(test.sum()), 1),
                "pf_estrategia_activa": pf(act),
                "R_estrategia_activa": round(float(act.sum()), 1),
            }
        )
    return pd.DataFrame(rows)


# ---------------- 4) filtro ML ----------------
FEATURES = [
    "dir", "vol_atr_pct", "vol_rank", "dist_ema_slow", "ema_gap", "rsi", "fuerza_ruptura",
    "ret5", "ret20", "hora", "dia", "pair_EURUSD", "pair_XAUUSD", "pair_USDJPY", "pair_GBPUSD",
]


def build_dataset(data: dict) -> pd.DataFrame:
    rows = []
    for pair, df0 in data.items():
        df = add_indicators(df0, P)
        hi = df["High"].rolling(P["donchian"]).max().shift()
        lo = df["Low"].rolling(P["donchian"]).min().shift()
        t = run_backtest(df, P, spread=config.SPREAD.get(pair, 0.0))
        for _, tr in t.iterrows():
            i = df.index.get_loc(tr["entrada_fecha"]) - 1  # vela de la señal
            row = df.iloc[i]
            a = row["atr"]
            d = 1 if tr["direccion"] == "Compra" else -1
            level = hi.iloc[i] if d == 1 else lo.iloc[i]
            feat = {
                "fecha": tr["entrada_fecha"],
                "pair": pair,
                "R": tr["R"],
                "gana": int(tr["R"] > 0),
                "dir": d,
                "vol_atr_pct": a / row["Close"] * 100,
                "vol_rank": float((df["atr"].iloc[max(0, i - 100): i + 1] <= a).mean()),
                "dist_ema_slow": d * (row["Close"] - row["ema_slow"]) / a,
                "ema_gap": d * (row["ema_fast"] - row["ema_slow"]) / a,
                "rsi": row["rsi"] if d == 1 else 100 - row["rsi"],
                "fuerza_ruptura": d * (row["Close"] - level) / a if np.isfinite(level) else 0.0,
                "ret5": d * (row["Close"] - df["Close"].iloc[max(0, i - 5)]) / a,
                "ret20": d * (row["Close"] - df["Close"].iloc[max(0, i - 20)]) / a,
                "hora": df.index[i].hour,
                "dia": df.index[i].dayofweek,
            }
            for p in ("EURUSD", "XAUUSD", "USDJPY", "GBPUSD"):
                feat[f"pair_{p}"] = int(pair.replace("/", "") == p)
            rows.append(feat)
    return pd.DataFrame(rows).sort_values("fecha").reset_index(drop=True)


def make_model():
    from sklearn.ensemble import GradientBoostingClassifier

    return GradientBoostingClassifier(n_estimators=150, max_depth=2, learning_rate=0.05, subsample=0.8, random_state=0)


def evaluate_ml(ds: pd.DataFrame) -> tuple[dict, pd.DataFrame]:
    """Walk-forward cronológico: entrena con el pasado, filtra el bloque siguiente."""
    n = len(ds)
    edges = np.linspace(0, n, N_FOLDS + 1).astype(int)
    kept, base, rows = [], [], []
    for f in range(2, N_FOLDS):
        train, test = ds.iloc[: edges[f]], ds.iloc[edges[f]: edges[f + 1]]
        m = make_model().fit(train[FEATURES], train["gana"])
        thr = train["gana"].mean()  # umbral sin ajustar: solo señales mejores que el promedio histórico
        prob = m.predict_proba(test[FEATURES])[:, 1]
        sel = test[prob >= thr]
        base.append(test["R"])
        kept.append(sel["R"])
        rows.append({"bloque": f, "señales": len(test), "pasan_filtro": len(sel), "pf_sin_filtro": pf(test["R"]), "pf_con_filtro": pf(sel["R"])})
    b, k = summary(pd.concat(base)), summary(pd.concat(kept))
    approved = (
        b["n"] > 0 and k["n"] >= 0.4 * b["n"]
        and k["pf"] is not None and b["pf"] is not None and k["pf"] >= b["pf"] + 0.15
        and k["R_prom"] > b["R_prom"]
    )
    return {"sin_filtro": b, "con_filtro": k, "aprobado": bool(approved)}, pd.DataFrame(rows)


# ---------------- reporte ----------------
def table(df: pd.DataFrame) -> list[str]:
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(r[c]) for c in cols) + " |" for _, r in df.iterrows()]
    return out


def main():
    data = load_data(P["timeframe"])
    all_r = []
    for pair, df in data.items():
        t = run_backtest(add_indicators(df, P), P, spread=config.SPREAD.get(pair, 0.0))
        all_r.append(t[["entrada_fecha", "R"]])
    r_df = pd.concat(all_r).sort_values("entrada_fecha")
    r = r_df["R"].to_numpy()

    md = ["# Validación estadística", "", f"Estrategia activa: `{json.dumps(P)}`", "",
          f"Operaciones en el historial: {len(r)} | {json.dumps(summary(r_df['R']), ensure_ascii=False)}", ""]

    mc = bootstrap_and_mc(r)
    md += ["## 1-2. Significancia y Monte Carlo (riesgo 1% por operación)", "", "```", json.dumps(mc, indent=2, ensure_ascii=False), "```", ""]

    if P["timeframe"] == "4h":
        wf = walk_forward(data)
        md += ["## 3. Walk-forward (elegir con el pasado, probar en el futuro)", ""] + table(wf) + [""]
        wf_sum = {
            "R_total_proceso": round(float(wf["R_futuro"].sum()), 1),
            "R_total_estrategia_activa": round(float(wf["R_estrategia_activa"].sum()), 1),
            "ventanas_positivas_activa": int((wf["R_estrategia_activa"] > 0).sum()),
            "ventanas": len(wf),
        }
        md += ["```", json.dumps(wf_sum, indent=2, ensure_ascii=False), "```", ""]

    ds = build_dataset(data)
    res, folds = evaluate_ml(ds)
    md += ["## 4. Filtro de machine learning (meta-etiquetado, walk-forward)", "",
           "Regla fijada antes: se activa solo si fuera de muestra mejora el factor de beneficio en >= 0.15, mejora el R promedio y conserva >= 40% de las señales.", ""]
    md += table(folds) + ["", "```", json.dumps(res, indent=2, ensure_ascii=False), "```", ""]
    md.append(f"**Decisión: {'APROBADO — se activa el filtro' if res['aprobado'] else 'NO APROBADO — el filtro se queda fuera'}**")

    OUT.mkdir(exist_ok=True)
    model_path = OUT / "ml_filter.pkl"
    if res["aprobado"]:
        final = make_model().fit(ds[FEATURES], ds["gana"])
        model_path.write_bytes(pickle.dumps({"model": final, "threshold": float(ds["gana"].mean()), "features": FEATURES}))
    elif model_path.exists():
        model_path.unlink()
    (OUT / "validacion.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
