"""¿Qué manejo de la operación abierta mejora el resultado frente a dejar stop y objetivo fijos?

Operaciones probadas (2012-2024, HistData, con costos):
  - Swing 4h: todas las señales de la estrategia actual en los 5 pares (camino de precio en velas de 1h).
  - Intradía: entradas candidatas de los 4 setups 🎯 (EUR/GBP y USD/JPY 15m objetivo 1 ATR, USD/CHF 15m y
    EUR/JPY 1h objetivo 1.5 ATR), muestra aleatoria (camino en velas de 5m).
Reglas (los parámetros se eligen con 2012-2019 y se prueban en 2020-2024, sin haberlos visto):
  fijo, stop a la entrada (BE), stop que sigue al precio (trailing), cierre parcial, salida por tiempo,
  salida por cambio de tendencia y un modelo que estima si conviene seguir o cerrar.
Pasa una regla si en 2020-2024 mejora el R promedio frente a "fijo" con prueba pareada (p < 5%).
"""
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.ensemble import HistGradientBoostingRegressor

import patron2_study as P
import setups_study as S
from fx import config
from fx.backtest import costs, run_backtest
from fx.data import resample_ohlc
from fx.strategy import add_indicators

OUT = P.ROOT / "data" / "salidas.md"
MODEL = P.ROOT / "data" / "models" / "exits.pkl"
RULES_OUT = P.ROOT / "data" / "salidas_reglas.json"
SWING = {"EUR/USD": "eurusd", "GBP/USD": "gbpusd", "USD/JPY": "usdjpy", "EUR/JPY": "eurjpy", "XAU/USD": "xauusd"}
INTRA = {"EUR/GBP": ("15min", 1.0), "USD/JPY": ("15min", 1.0), "USD/CHF": ("15min", 1.5), "EUR/JPY": ("1h", 1.5)}
N_INTRA = 12000
FEATS = ["cur", "mfe", "mae", "frac", "ema_d", "ema_s", "m", "atr_r"]


# ---------------- caminos de precio en unidades de riesgo ----------------
def path_units(bars, t0, d, entry, risk, T, ema_span):
    """Desde t0: máximos/mínimos/cierres a favor (en R) y distancia a la EMA, T velas."""
    pos = bars.index.searchsorted(t0)
    seg = bars.iloc[pos:pos + T]
    if len(seg) < T:
        return None
    h, l, c, e = (seg[k].to_numpy() for k in ("high", "low", "close", "ema"))
    fav = ((h - entry) if d == 1 else (entry - l)) / risk
    adv = ((l - entry) if d == 1 else (entry - h)) / risk
    cur = (c - entry) * d / risk
    ema_d = (c - e) * d / risk
    return fav, adv, cur, ema_d


def with_ema(df, span):
    df = df.copy()
    df["ema"] = df["close"].ewm(span=span, adjust=False).mean()
    df["slope"] = np.sign(df["ema"].diff(5))
    return df


# ---------------- simulación vectorizada ----------------
def simulate(F, A, C, E, m, rule, prm, cost, pred=None):
    """F,A,C,E: (n,T) a favor, en contra, cierre y distancia a EMA (en R). m: objetivo en R (n,).
    Devuelve R final por operación (incluye costo de entrada)."""
    n, T = F.shape
    stop = np.full(n, -1.0)
    tp = m.astype(float).copy()
    if rule == "trail_libre":
        tp[:] = np.inf
    out = np.full(n, np.nan)
    part = np.zeros(n)  # R ya asegurado por cierre parcial
    frac_open = np.ones(n)
    mfe = np.full(n, -np.inf)
    ema_prev = E[:, 0].copy()
    for k in range(T):
        open_ = np.isnan(out)
        if not open_.any():
            break
        hit_s = open_ & (A[:, k] <= stop)
        out[hit_s] = part[hit_s] + frac_open[hit_s] * stop[hit_s]
        open_ &= ~hit_s
        hit_t = open_ & (F[:, k] >= tp)
        out[hit_t] = part[hit_t] + frac_open[hit_t] * tp[hit_t]
        open_ &= ~hit_t
        mfe = np.maximum(mfe, F[:, k])
        cur = C[:, k]
        if rule == "be":
            stop = np.where(open_ & (mfe >= prm["x"]), np.maximum(stop, 0.0), stop)
        elif rule in ("trail", "trail_libre"):
            act = open_ & (mfe >= prm["a"])
            stop = np.where(act, np.maximum(stop, mfe - prm["k"]), stop)
        elif rule == "parcial":
            do = open_ & (frac_open == 1) & (mfe >= prm["x"])
            part[do] = 0.5 * prm["x"]
            frac_open[do] = 0.5
            stop = np.where(do, np.maximum(stop, 0.0), stop)
        elif rule == "tiempo":
            if k == int(prm["f"] * T):
                ex = open_ & (cur < prm["min"])
                out[ex] = cur[ex]
        elif rule == "tendencia":
            ex = open_ & (E[:, k] < 0) & (ema_prev >= 0) & (k >= 1)
            out[ex] = cur[ex]
        elif rule == "modelo":
            ex = open_ & (pred[:, k] < cur - prm["margin"]) & (k >= 1)
            out[ex] = cur[ex]
        ema_prev = E[:, k]
    last = np.isnan(out)
    out[last] = part[last] + frac_open[last] * C[last, -1]
    return out - cost


def base_states(F, A, C, E, m, atr_r, every):
    """Estados durante la operación con regla fija y su resultado final (para entrenar el modelo)."""
    n, T = F.shape
    final = simulate(F, A, C, E, m, "fijo", {}, np.zeros(n))
    # índice de salida con regla fija
    stop_hit = A <= -1
    tp_hit = F >= m[:, None]
    ex = np.where((stop_hit | tp_hit).any(1), np.argmax(stop_hit | tp_hit, axis=1), T - 1)
    rows = []
    mfe = np.maximum.accumulate(F, axis=1)
    mae = np.minimum.accumulate(A, axis=1)
    slope = np.sign(E - np.roll(E, 5, axis=1))
    for k in range(1, T - 1, every):
        ok = k < ex
        if not ok.any():
            continue
        rows.append(pd.DataFrame({"i": np.where(ok)[0], "k": k, "cur": C[ok, k], "mfe": mfe[ok, k], "mae": mae[ok, k],
                                  "frac": k / T, "ema_d": E[ok, k], "ema_s": slope[ok, k], "m": m[ok],
                                  "atr_r": atr_r[ok], "y": final[ok]}))
    return pd.concat(rows, ignore_index=True)


def predict_all(model, F, A, C, E, m, atr_r):
    n, T = F.shape
    mfe = np.maximum.accumulate(F, axis=1)
    mae = np.minimum.accumulate(A, axis=1)
    slope = np.sign(E - np.roll(E, 5, axis=1))
    pred = np.full((n, T), np.inf)
    for k in range(1, T):
        X = np.column_stack([C[:, k], mfe[:, k], mae[:, k], np.full(n, k / T), E[:, k], slope[:, k], m, atr_r])
        pred[:, k] = model.predict(X)
    return pred


# ---------------- construir operaciones ----------------
def swing_trades(raw):
    rows = []
    for pair, inst in SWING.items():
        m1 = P.hd_1m(inst, raw)
        m1.index = m1.index + pd.Timedelta(hours=5)
        h1 = m1.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
        del m1
        H = h1.rename(columns=str.capitalize)
        df = add_indicators(resample_ohlc(H, config.STRATEGY["timeframe"]))
        t = run_backtest(df, **costs(pair))
        bars = with_ema(h1, 80)
        c = costs(pair)
        for _, r in t.iterrows():
            d = 1 if r["direccion"] == "Compra" else -1
            risk = abs(r["entrada"] - r["stop"])
            pu = path_units(bars, r["entrada_fecha"], d, r["entrada"], risk, config.STRATEGY["max_bars"] * 4, 80)
            if pu is None:
                continue
            rows.append({"pair": pair, "y": r["entrada_fecha"].year, "m": config.STRATEGY["tp_r"],
                         "cost": (c["spread"] + c["swap_per_day"] * 2) / risk, "atr_r": risk / r["entrada"] * 1e4,
                         "F": pu[0], "A": pu[1], "C": pu[2], "E": pu[3]})
        print("swing", pair, len(t), flush=True)
    return rows


def intra_trades(raw):
    rows = []
    rng = np.random.default_rng(0)
    for pair, (tf, mult) in INTRA.items():
        m1 = P.hd_1m(S.INST[pair], raw)
        f = S.build(pair, m1, tf)
        f = f[f["t"].dt.year >= 2012]
        f = f.iloc[np.sort(rng.choice(len(f), min(N_INTRA, len(f)), replace=False))]
        m5 = m1.resample("5min").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
        del m1
        span = 60 if tf == "15min" else 240
        bars = with_ema(m5, span)
        T = 48 if tf == "15min" else 192
        for _, r in f.iterrows():
            pos = bars.index.searchsorted(r["t"])
            if pos >= len(bars):
                continue
            entry = bars["open"].iloc[pos]
            risk = float(r["peso"]) / S.MXN_PIP[pair] * S.PIP[pair]
            if not np.isfinite(risk) or risk <= 0:
                continue
            pu = path_units(bars, r["t"], int(r["dir"]), entry, risk, T, span)
            if pu is None:
                continue
            rows.append({"pair": pair, "tf": tf, "y": r["t"].year, "m": mult, "cost": S.COST[pair] / risk,
                         "atr_r": risk / entry * 1e4, "F": pu[0], "A": pu[1], "C": pu[2], "E": pu[3]})
        print("intradía", pair, len(f), flush=True)
    return rows


# ---------------- evaluación ----------------
GRID = {
    "fijo": [{}],
    "be": [{"x": x} for x in (0.5, 0.75, 1.0)],
    "trail": [{"a": a, "k": k} for a in (0.5, 1.0) for k in (0.5, 0.75, 1.0)],
    "trail_libre": [{"a": a, "k": k} for a in (1.0,) for k in (0.75, 1.0, 1.5)],
    "parcial": [{"x": x} for x in (0.5, 1.0)],
    "tiempo": [{"f": f, "min": mn} for f in (0.33, 0.5) for mn in (0.0, 0.25)],
    "tendencia": [{}],
    "modelo": [{"margin": mg} for mg in (0.0, 0.1, 0.25)],
}
NAMES = {"fijo": "Stop y objetivo fijos (actual)", "be": "Mover stop a la entrada", "trail": "Stop que sigue al precio",
         "trail_libre": "Stop que sigue al precio, sin objetivo", "parcial": "Cerrar mitad y stop a la entrada",
         "tiempo": "Salir si no avanza a tiempo", "tendencia": "Salir si la tendencia se voltea",
         "modelo": "Modelo: ¿seguir o cerrar?"}


def stack(rows, T=None):
    F = np.vstack([r["F"] for r in rows])
    return (F, np.vstack([r["A"] for r in rows]), np.vstack([r["C"] for r in rows]), np.vstack([r["E"] for r in rows]),
            np.array([r["m"] for r in rows], float), np.array([r["cost"] for r in rows]),
            np.array([r["atr_r"] for r in rows]), np.array([r["y"] for r in rows]))


def describe(r):
    loss = -r[r <= 0].sum()
    cum = np.cumsum(r)
    return {"ops": len(r), "acierto": round(100 * (r > 0).mean(), 1), "R": round(float(r.mean()), 3),
            "Rtot": round(float(r.sum()), 1), "pf": round(float(r[r > 0].sum() / loss), 2) if loss else 0,
            "dd": round(float((cum - np.maximum.accumulate(cum)).min()), 1)}


def evaluate(name, rows):
    F, A, C, E, m, cost, atr_r, y = stack(rows)
    tr, te = y <= 2019, y >= 2020
    # modelo: entrenar con 2012-2019
    st = base_states(F[tr], A[tr], C[tr], E[tr], m[tr], atr_r[tr], every=max(1, F.shape[1] // 12))
    model = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=200,
                                          random_state=0).fit(st[FEATS].to_numpy(), st["y"].to_numpy())
    pred_tr = predict_all(model, F[tr], A[tr], C[tr], E[tr], m[tr], atr_r[tr])
    pred_te = predict_all(model, F[te], A[te], C[te], E[te], m[te], atr_r[te])
    base_tr = simulate(F[tr], A[tr], C[tr], E[tr], m[tr], "fijo", {}, cost[tr])
    base_te = simulate(F[te], A[te], C[te], E[te], m[te], "fijo", {}, cost[te])
    res = []
    for rule, grid in GRID.items():
        best, best_score = None, -np.inf
        for prm in grid:
            r = simulate(F[tr], A[tr], C[tr], E[tr], m[tr], rule, prm, cost[tr], pred_tr if rule == "modelo" else None)
            if r.mean() > best_score:
                best, best_score = prm, r.mean()
        r_te = simulate(F[te], A[te], C[te], E[te], m[te], rule, best, cost[te], pred_te if rule == "modelo" else None)
        diff = r_te - base_te
        p = 1.0 if rule == "fijo" or diff.std() == 0 else float(1 - norm.cdf(diff.mean() / (diff.std(ddof=1) / np.sqrt(len(diff)))))
        yrs = pd.Series(diff).groupby(y[te]).mean()
        res.append({"regla": rule, "prm": best, "train_R": round(best_score, 3), "train_base": round(float(base_tr.mean()), 3),
                    **describe(r_te), "mejora": round(float(diff.mean()), 3), "p": p,
                    "anios_mejor": f"{int((yrs > 0).sum())}/{len(yrs)}",
                    "pasa": rule != "fijo" and diff.mean() > 0 and p < 0.05 and (yrs > 0).sum() >= 3})
        print(name, rule, best, res[-1]["R"], res[-1]["mejora"], flush=True)
    # modelo final con todo el periodo (para usar en vivo)
    st_all = base_states(F, A, C, E, m, atr_r, every=max(1, F.shape[1] // 12))
    final = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=200,
                                          random_state=0).fit(st_all[FEATS].to_numpy(), st_all["y"].to_numpy())
    return res, final, len(rows), int(tr.sum()), int(te.sum())


def fmt_prm(rule, p):
    if rule == "be":
        return f"al ir +{p['x']}R"
    if rule in ("trail", "trail_libre"):
        return f"desde +{p['a']}R, a {p['k']}R del máximo"
    if rule == "parcial":
        return f"en +{p['x']}R"
    if rule == "tiempo":
        return f"a {int(p['f'] * 100)}% del tiempo si va < {p['min']}R"
    if rule == "modelo":
        return f"margen {p['margin']}R"
    return ""


def main() -> int:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else P.ROOT / "raw"
    L = ["# Manejo de la operación abierta: ¿qué mejora el resultado? (fuera de muestra 2020–2024)", "",
         "Parámetros elegidos con 2012–2019; la tabla muestra 2020–2024 sin haberlos visto. Con spread y swap. "
         "Pasa una regla si mejora el R promedio frente a stop y objetivo fijos (prueba pareada p < 5%) "
         "y mejora en al menos 3 de 5 años.", ""]
    models, rules_ok = {}, {}
    intra = intra_trades(raw)
    groups = [("swing", swing_trades(raw)), ("intradia_15m", [r for r in intra if r["tf"] == "15min"]),
              ("intradia_1h", [r for r in intra if r["tf"] == "1h"])]
    del intra
    titles = {"swing": "Swing 4h", "intradia_15m": "Intradía 🎯 15m (EUR/GBP, USD/JPY, USD/CHF)",
              "intradia_1h": "Intradía 🎯 1h (EUR/JPY)"}
    for name, rows in groups:
        res, model, n, ntr, nte = evaluate(name, rows)
        models[name] = model
        rules_ok[name] = [{"regla": r["regla"], "prm": r["prm"], "mejora": r["mejora"]} for r in res if r["pasa"]]
        L += [f"## {titles[name]} ({nte} operaciones de prueba; {ntr} para elegir)", "",
              "| Regla | Parámetro | Ops | Acierto | R prom | R total | Factor | Peor caída | Mejora vs fijo | Suerte | Años mejor | ¿Pasa? |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in sorted(res, key=lambda x: -x["R"]):
            L.append(f"| {NAMES[r['regla']]} | {fmt_prm(r['regla'], r['prm'])} | {r['ops']} | {r['acierto']}% | {r['R']:+.3f} | "
                     f"{r['Rtot']:+.1f} | {r['pf']} | {r['dd']} | {r['mejora']:+.3f}R | {r['p']:.0%} | {r['anios_mejor']} | "
                     f"{'✅' if r['pasa'] else ('–' if r['regla'] == 'fijo' else '❌')} |")
        L.append("")
    L += ["## Conclusión", ""]
    for name in titles:
        ok = sorted(rules_ok[name], key=lambda x: -x["mejora"])
        L.append(f"- **{titles[name]}:** " +
                 (", ".join(f"{NAMES[o['regla']]} ({fmt_prm(o['regla'], o['prm'])}, {o['mejora']:+.3f}R por operación)" for o in ok)
                  if ok else "ninguna regla mejora a stop y objetivo fijos."))
    OUT.write_text("\n".join(L) + "\n")
    RULES_OUT.write_text(json.dumps(rules_ok, indent=2, ensure_ascii=False))
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    with open(MODEL, "wb") as fh:
        pickle.dump({"models": models, "feats": FEATS}, fh)
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
