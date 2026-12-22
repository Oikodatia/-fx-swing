"""Modelo de la tarjeta del gestor: desde el punto donde va la operación, ¿qué tan probable es TP, cierre por
tiempo o stop, y cuánto vale cada opción (cerrar, seguir igual, mover el stop)?

Datos: las mismas operaciones de exits_study.py (swing 4h con camino de 1h; intradía 15m y 1h con camino de 5m),
2012-2024, HistData, con costos. Para cada operación se toman puntos intermedios y varios niveles de stop posibles,
y se simula qué habría pasado. Se entrena con 2012-2019 y se prueba en 2020-2024 (sin verlo):
  1. Calibración: ¿cuando dice 40% de TP, llega al TP ~40% de las veces?
  2. Política "mejor acción": en cada vela escoge cerrar / seguir / mover el stop según el modelo.
     Pasa si mejora a stop y objetivo fijos y a la regla anterior, con prueba pareada (p < 5%).
Guarda data/models/gestor.pkl y data/gestor.md.
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor

import exits_study as X
import patron2_study as P

OUT = P.ROOT / "data" / "gestor.md"
MODEL = P.ROOT / "data" / "models" / "gestor.pkl"
FEATS = ["cur", "mfe", "mae", "frac", "ema_d", "ema_s", "m", "atr_r", "stop", "gap"]
MARGIN = 0.05
CLASSES = ("TP", "tiempo", "SL")


def candidates(cur, mfe):
    c = np.stack([np.full_like(cur, -1.0), np.full_like(cur, -0.5), np.zeros_like(cur), cur - 0.5, cur - 1.0,
                  mfe - 1.5], axis=1)
    c = np.clip(c, -1.0, None)
    return c


def sim_from(F, A, C, m, k, s):
    """Desde la vela k (ya cerrada) con stop s y objetivo m: clase (0 TP, 1 tiempo, 2 stop) y R final."""
    Fw, Aw = F[:, k + 1:], A[:, k + 1:]
    T2 = Fw.shape[1]
    hs, ht = Aw <= s[:, None], Fw >= m[:, None]
    fs = np.where(hs.any(1), hs.argmax(1), T2)
    ft = np.where(ht.any(1), ht.argmax(1), T2)
    cls = np.where((fs <= ft) & (fs < T2), 2, np.where(ft < T2, 0, 1))
    R = np.where(cls == 2, s, np.where(cls == 0, m, C[:, -1]))
    return cls, R


def states(F, A, C, E, m, atr_r, every):
    n, T = F.shape
    mfe_all, mae_all = np.maximum.accumulate(F, axis=1), np.minimum.accumulate(A, axis=1)
    slope = np.sign(E - np.roll(E, 5, axis=1))
    hit = (A <= -1) | (F >= m[:, None])
    ex = np.where(hit.any(1), hit.argmax(1), T - 1)
    rows = []
    for k in range(1, T - 2, every):
        ok = np.where(k < ex)[0]
        if not len(ok):
            continue
        cur, mfe = C[ok, k], mfe_all[ok, k]
        cand = candidates(cur, mfe)
        for j in range(cand.shape[1]):
            s = cand[:, j]
            valid = s < cur - 0.1
            if not valid.any():
                continue
            ii, sv = ok[valid], s[valid]
            cls, R = sim_from(F[ii], A[ii], C[ii], m[ii], k, sv)
            rows.append(pd.DataFrame({"i": ii, "k": k, "cur": C[ii, k], "mfe": mfe_all[ii, k], "mae": mae_all[ii, k],
                                      "frac": k / T, "ema_d": E[ii, k], "ema_s": slope[ii, k], "m": m[ii],
                                      "atr_r": atr_r[ii], "stop": sv, "gap": C[ii, k] - sv, "cls": cls, "R": R}))
    return pd.concat(rows, ignore_index=True)


def fit(st):
    Xm = st[FEATS].to_numpy()
    clf = HistGradientBoostingClassifier(max_iter=200, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=300,
                                         random_state=0).fit(Xm, st["cls"].to_numpy())
    reg = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=300,
                                        random_state=0).fit(Xm, st["R"].to_numpy())
    return clf, reg


def policy(F, A, C, E, m, atr_r, cost, reg, every=1):
    """En cada vela: cerrar, seguir con el stop actual o apretar el stop, lo que el modelo diga que vale más."""
    n, T = F.shape
    stop = np.full(n, -1.0)
    out = np.full(n, np.nan)
    mfe = np.full(n, -np.inf)
    mae = np.full(n, np.inf)
    slope = np.sign(E - np.roll(E, 5, axis=1))
    actions = {"cerrar": 0, "mover": 0}
    for k in range(T):
        op = np.isnan(out)
        hs = op & (A[:, k] <= stop)
        out[hs] = stop[hs]
        op &= ~hs
        ht = op & (F[:, k] >= m)
        out[ht] = m[ht]
        op &= ~ht
        mfe, mae = np.maximum(mfe, F[:, k]), np.minimum(mae, A[:, k])
        if k < 1 or k >= T - 2 or k % every or not op.any():
            continue
        ii = np.where(op)[0]
        cur = C[ii, k]
        base = np.column_stack([cur, mfe[ii], mae[ii], np.full(len(ii), k / T), E[ii, k], slope[ii, k], m[ii], atr_r[ii]])
        keep = reg.predict(np.column_stack([base, stop[ii], cur - stop[ii]]))
        best, best_s = keep.copy(), stop[ii].copy()
        cand = candidates(cur, mfe[ii])
        for j in range(cand.shape[1]):
            s = cand[:, j]
            ok = (s > stop[ii] + 0.05) & (s < cur - 0.1)
            if not ok.any():
                continue
            v = np.full(len(ii), -np.inf)
            v[ok] = reg.predict(np.column_stack([base[ok], s[ok], cur[ok] - s[ok]]))
            better = v > best
            best, best_s = np.where(better, v, best), np.where(better, s, best_s)
        close = (cur > best + MARGIN) & (cur > keep + MARGIN)
        move = ~close & (best > keep + MARGIN) & (best_s > stop[ii])
        out[ii[close]] = cur[close]
        stop[ii[move]] = best_s[move]
        actions["cerrar"] += int(close.sum())
        actions["mover"] += int(move.sum())
    last = np.isnan(out)
    out[last] = C[last, -1]
    return out - cost, actions


def pval(d):
    d = np.asarray(d, float)
    if len(d) < 3 or d.std() == 0:
        return 1.0
    return float(1 - norm.cdf(d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))))


def describe(r):
    loss = -r[r <= 0].sum()
    return f"{len(r)} ops · acierto {100 * (r > 0).mean():.1f}% · R prom {r.mean():+.3f} · factor {r[r > 0].sum() / loss:.2f}"


def main() -> int:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else P.ROOT / "raw"
    old = None
    if X.MODEL.exists():
        with open(X.MODEL, "rb") as fh:
            old = pickle.load(fh)["models"]
    intra = X.intra_trades(raw)
    groups = [("swing", X.swing_trades(raw), 1), ("intradia_15m", [r for r in intra if r["tf"] == "15min"], 1),
              ("intradia_1h", [r for r in intra if r["tf"] == "1h"], 2)]
    del intra
    titles = {"swing": "Swing 4h", "intradia_15m": "Intradía 15m", "intradia_1h": "Intradía 1h"}
    L = ["# Tarjeta del gestor: probabilidades y mejor acción (prueba 2020–2024, sin haberla visto)", "",
         "El modelo aprende con 2012–2019 qué pasa desde cada punto de una operación (con distintos niveles de stop) "
         "y se prueba en 2020–2024. Política: en cada vela elige cerrar, seguir o apretar el stop, lo que valga más "
         f"según el modelo (con margen de {MARGIN}R).", ""]
    pack = {"feats": FEATS, "classes": CLASSES, "margin": MARGIN, "models": {}}
    for name, rows, every in groups:
        F, A, C, E, m, cost, atr_r, y = X.stack(rows)
        tr, te = y <= 2019, y >= 2020
        stp = max(1, F.shape[1] // 12)
        st_tr = states(F[tr], A[tr], C[tr], E[tr], m[tr], atr_r[tr], stp)
        st_te = states(F[te], A[te], C[te], E[te], m[te], atr_r[te], stp)
        clf, reg = fit(st_tr)
        # 1) calibración en prueba
        pr = np.zeros((len(st_te), 3))
        pr[:, clf.classes_] = clf.predict_proba(st_te[FEATS].to_numpy())
        onehot = np.eye(3)[st_te["cls"].to_numpy()]
        brier = float(((pr - onehot) ** 2).sum(1).mean())
        base_p = np.bincount(st_tr["cls"], minlength=3) / len(st_tr)
        brier0 = float(((base_p - onehot) ** 2).sum(1).mean())
        bins = pd.cut(pr[:, 0], [0, .1, .2, .3, .4, .5, .6, .7, 1.0])
        cal = pd.DataFrame({"b": bins, "p": pr[:, 0], "y": onehot[:, 0]}).groupby("b", observed=True).agg(
            pred=("p", "mean"), real=("y", "mean"), n=("y", "size"))
        rmse = float(np.sqrt(((reg.predict(st_te[FEATS].to_numpy()) - st_te["R"]) ** 2).mean()))
        rmse0 = float(np.sqrt(((st_tr["R"].mean() - st_te["R"]) ** 2).mean()))
        # 2) política en prueba
        fixed = X.simulate(F[te], A[te], C[te], E[te], m[te], "fijo", {}, cost[te])
        pol, acts = policy(F[te], A[te], C[te], E[te], m[te], atr_r[te], cost[te], reg, every)
        if name == "swing":
            prev = X.simulate(F[te], A[te], C[te], E[te], m[te], "trail_libre", {"a": 1.0, "k": 1.5}, cost[te])
            prev_name = "regla anterior (stop que sigue al precio)"
        elif old and name in old:
            pred = X.predict_all(old[name], F[te], A[te], C[te], E[te], m[te], atr_r[te])
            prev = X.simulate(F[te], A[te], C[te], E[te], m[te], "modelo",
                              {"margin": 0.1 if name == "intradia_15m" else 0.25}, cost[te], pred)
            prev_name = "regla anterior (modelo seguir o cerrar)"
        else:
            prev, prev_name = fixed, "fijo"
        d_fix, d_prev = pol - fixed, pol - prev
        yrs = pd.Series(d_fix).groupby(y[te]).mean()
        passed = d_fix.mean() > 0 and pval(d_fix) < 0.05 and d_prev.mean() >= 0 and (yrs > 0).sum() >= 3
        L += [f"## {titles[name]}", "",
              f"**Calibración:** error de las probabilidades {brier:.3f} contra {brier0:.3f} sin modelo "
              f"({100 * (1 - brier / brier0):.0f}% mejor); error del valor esperado {rmse:.2f}R contra {rmse0:.2f}R.", "",
              "| Probabilidad de TP que da el modelo | Veces que llegó al TP | Casos |", "|---|---|---|"]
        for b, r in cal.iterrows():
            L.append(f"| {100 * r['pred']:.0f}% | {100 * r['real']:.0f}% | {int(r['n'])} |")
        L += ["", "| Manejo | Resultado 2020–2024 |", "|---|---|",
              f"| Stop y objetivo fijos | {describe(fixed)} |", f"| {prev_name.capitalize()} | {describe(prev)} |",
              f"| **Mejor acción del modelo** | **{describe(pol)}** |", "",
              f"Mejora contra fijo: {d_fix.mean():+.3f}R por operación (suerte {pval(d_fix):.1%}, mejora en "
              f"{int((yrs > 0).sum())}/{len(yrs)} años). Contra la regla anterior: {d_prev.mean():+.3f}R "
              f"(suerte {pval(d_prev):.1%}). Acciones sugeridas: {acts['mover']} veces mover el stop, "
              f"{acts['cerrar']} veces cerrar. → {'✅ pasa' if passed else '❌ no pasa'}", ""]
        # modelo final con todo
        st_all = states(F, A, C, E, m, atr_r, stp)
        clf_f, reg_f = fit(st_all)
        pack["models"][name] = {"clf": clf_f, "reg": reg_f, "politica_pasa": bool(passed),
                                "brier": brier, "brier0": brier0, "mejora_fijo": float(d_fix.mean()),
                                "mejora_anterior": float(d_prev.mean())}
        print(name, "listo", passed, flush=True)
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    with open(MODEL, "wb") as fh:
        pickle.dump(pack, fh)
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
