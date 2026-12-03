"""Entrena los modelos de los setups de alta probabilidad para usarlos en vivo.

Igual que la prueba walk-forward para el año siguiente: aprende con 2010-2023 y fija el umbral con 2024.
Guarda data/models/setups.pkl (modelos, umbrales, lista de variables, códigos de par).
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier

import patron2_study as P
import setups_study as S

OUT = P.ROOT / "data" / "models" / "setups.pkl"
# modelo -> (marco, objetivo)
MODELS = {"15min_R1": ("15min", "R1"), "15min_R15": ("15min", "R15"), "1h_R15": ("1h", "R15")}
QS = (0.99, 0.995, 0.998, 0.999)


def main() -> int:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else P.ROOT / "raw"
    data = {}
    for tf in sorted({v[0] for v in MODELS.values()}):
        frames = []
        for pair, inst in S.INST.items():
            frames.append(S.build(pair, P.hd_1m(inst, raw), tf))
            print(tf, pair, len(frames[-1]), flush=True)
        df = pd.concat(frames, ignore_index=True)
        df = df[df["t"] >= P.START].reset_index(drop=True)
        df["pair"] = df["pair"].astype("category")
        df["par_id"] = df["pair"].cat.codes.astype(np.float32)
        df["y"] = df["t"].dt.year
        data[tf] = df
    out = {"sklearn": sklearn.__version__, "models": {}}
    for name, (tf, col) in MODELS.items():
        df = data[tf]
        feats = [x for x in df.columns if x not in ("t", "pair", "y", "R1", "R15", "peso") and df[x].notna().any()]
        tr = np.where((df["y"] <= 2023).to_numpy())[0]
        if len(tr) > S.MAX_TRAIN:
            tr = np.sort(np.random.default_rng(0).choice(tr, S.MAX_TRAIN, replace=False))
        ca = np.where((df["y"] == 2024).to_numpy())[0]
        X = df[feats].to_numpy()
        m = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31,
                                           min_samples_leaf=500, l2_regularization=1.0, random_state=0)
        m.fit(X[tr], (df[col].to_numpy()[tr] > 0).astype(int))
        pb = m.predict_proba(X[ca])[:, 1]
        out["models"][name] = {"model": m, "feats": feats, "tf": tf, "col": col,
                               "th": {q: float(np.quantile(pb, q)) for q in QS},
                               "pairs": {p: i for i, p in enumerate(df["pair"].cat.categories)}}
        print(name, "umbrales", out["models"][name]["th"], flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "wb") as f:
        pickle.dump(out, f)
    print("guardado", OUT, OUT.stat().st_size)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
