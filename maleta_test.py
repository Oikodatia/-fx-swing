"""Prueba de la estrategia MALETA (scalping 5 y 15 min) con datos de 1 minuto de HistData 2022-2024.

Reglas (como las usa el usuario en TradingView):
  VENTA: EMAs en orden bajista (rápida < media < lenta) y el precio debajo de la lenta;
         el estocástico (14,3,3) estaba arriba de la zona alta y %K cruza hacia abajo a %D.
  COMPRA: al revés (zona baja = 100 - zona alta).
  Entrada: apertura de la vela siguiente. Objetivo y stop fijos en pips. Cierre por tiempo: 12 velas.
  Costos: spread + deslizamiento de una cuenta estándar. Si stop y objetivo caen en la misma vela, cuenta como pérdida.

Reglas para darla por buena, FIJADAS ANTES de ver resultados:
  - Se elige la mejor variante SOLO con 2022-2023 y se prueba en 2024 (datos que no se usaron para elegir).
  - En 2024: ganancia promedio > 0 pips después de costos, factor de beneficio >= 1.10, >= 200 operaciones,
    y probabilidad de suerte (bootstrap) < 5%.
"""
import itertools
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests

HD_URL = "https://huggingface.co/datasets/elthariel/histdata_fx_1m/resolve/main"
PAIRS = {"EUR/USD": "eurusd", "GBP/USD": "gbpusd", "USD/JPY": "usdjpy", "EUR/JPY": "eurjpy"}
PIP = {"EUR/USD": 0.0001, "GBP/USD": 0.0001, "USD/JPY": 0.01, "EUR/JPY": 0.01}
COST_PIPS = {"EUR/USD": 1.5, "GBP/USD": 1.9, "USD/JPY": 1.8, "EUR/JPY": 2.3}   # spread + deslizamiento
MXN_PER_PIP_001 = {"EUR/USD": 1.95, "GBP/USD": 1.95, "USD/JPY": 1.25, "EUR/JPY": 1.25}  # 0.01 lote, aprox
START, SPLIT = pd.Timestamp("2022-01-01", tz="UTC"), pd.Timestamp("2024-01-01", tz="UTC")
MAX_BARS = 12
EMA_FAST, EMA_MID = 3, 6          # EMAs del indicador "EMA's Maleta JN WZM" del usuario: 3, 6 y 50
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "maleta.md"
RNG = np.random.default_rng(11)


def get_1m(inst: str, raw: Path, download: bool) -> pd.DataFrame:
    path = raw / f"{inst}.parquet"
    if download and not path.exists():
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
    return df[df.index >= START]


def resample(df: pd.DataFrame, tf: str) -> pd.DataFrame:
    return df.resample(tf).agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()


def indicators(df: pd.DataFrame, slow: int) -> pd.DataFrame:
    d = df.copy()
    c = d["close"]
    d["ef"] = c.ewm(span=EMA_FAST, adjust=False).mean()
    d["em"] = c.ewm(span=EMA_MID, adjust=False).mean()
    d["es"] = c.ewm(span=slow, adjust=False).mean()
    lo, hi = d["low"].rolling(14).min(), d["high"].rolling(14).max()
    k = (100 * (c - lo) / (hi - lo)).rolling(3).mean()
    d["k"], d["d"] = k, k.rolling(3).mean()
    return d


def signals(d: pd.DataFrame, zone, session: bool, trend: bool = True) -> np.ndarray:
    """Cruce del estocástico: %K cruza hacia arriba a %D = compra; hacia abajo = venta.
    zone=None: cruce en cualquier nivel. trend=True: además exige EMAs alineadas."""
    k, dd = d["k"], d["d"]
    cross_dn = (k < dd) & (k.shift() >= dd.shift())
    cross_up = (k > dd) & (k.shift() <= dd.shift())
    if zone is not None:
        cross_dn &= k.shift().rolling(3).max() >= zone
        cross_up &= k.shift().rolling(3).min() <= 100 - zone
    if trend:
        cross_dn &= (d["ef"] < d["em"]) & (d["em"] < d["es"]) & (d["close"] < d["es"])
        cross_up &= (d["ef"] > d["em"]) & (d["em"] > d["es"]) & (d["close"] > d["es"])
    sig = np.where(cross_dn, -1, np.where(cross_up, 1, 0))
    if session:  # solo Londres y Nueva York (07:00-17:00 UTC)
        h = d.index.hour
        sig = np.where((h >= 7) & (h < 17), sig, 0)
    sig[:250] = 0
    return sig


def backtest(d: pd.DataFrame, sig: np.ndarray, pip: float, tp: float, sl: float, cost: float) -> pd.DataFrame:
    o, h, l, c = (d[x].to_numpy() for x in ("open", "high", "low", "close"))
    idx, n = d.index, len(d)
    out, i = [], 0
    while i < n - 1:
        s = sig[i]
        if s == 0:
            i += 1
            continue
        e = i + 1
        entry = o[e]
        tp_p, sl_p = entry + s * tp * pip, entry - s * sl * pip
        res, j = None, e
        for j in range(e, min(n, e + MAX_BARS)):
            if (l[j] <= sl_p) if s == 1 else (h[j] >= sl_p):
                res = -sl
                break
            if (h[j] >= tp_p) if s == 1 else (l[j] <= tp_p):
                res = tp
                break
        if res is None:
            res = (c[j] - entry) * s / pip
        out.append((idx[e], s, res - cost))
        i = j + 1
    return pd.DataFrame(out, columns=["t", "dir", "pips"])


def summ(p: pd.Series) -> dict:
    if p.empty:
        return {"n": 0, "win": 0, "avg": 0, "pf": 0, "tot": 0}
    loss = -p[p <= 0].sum()
    return {"n": len(p), "win": round(100 * (p > 0).mean(), 1), "avg": round(p.mean(), 2),
            "pf": round(p[p > 0].sum() / loss, 2) if loss > 0 else 9.99, "tot": round(p.sum(), 0)}


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    raw = Path(args[0]) if args else ROOT / "raw"
    download = "--sin-descarga" not in sys.argv
    data = {}
    for pair, inst in PAIRS.items():
        m1 = get_1m(inst, raw, download)
        data[pair] = {tf: resample(m1, tf) for tf in ("5min", "15min")}
        print(pair, len(m1), "velas 1m", m1.index[0].date(), "a", m1.index[-1].date(), flush=True)
        del m1

    grid = list(itertools.product(("5min", "15min"), (50,), (80, 70, None), ((5, 5), (10, 10), (10, 5), (5, 10)), (False, True), (True, False)))
    cache, results = {}, []
    for tf, slow, zone, (tp, sl), sess, trend in grid:
        rows = []
        for pair in PAIRS:
            key = (pair, tf, slow)
            if key not in cache:
                cache[key] = indicators(data[pair][tf], slow)
            d = cache[key]
            t = backtest(d, signals(d, zone, sess, trend), PIP[pair], tp, sl, COST_PIPS[pair])
            t["pair"] = pair
            rows.append(t)
        t = pd.concat(rows, ignore_index=True)
        ins, oos = t[t["t"] < SPLIT], t[t["t"] >= SPLIT]
        results.append({"tf": tf, "slow": slow, "zone": zone, "tp": tp, "sl": sl, "sess": sess, "trend": trend, "t": t,
                        "is": summ(ins["pips"]), "oos": summ(oos["pips"])})
        r = results[-1]
        print(tf, slow, zone, tp, sl, sess, trend, "IS", r["is"], "OOS", r["oos"], flush=True)

    elig = [r for r in results if r["is"]["n"] >= 300]
    best = max(elig or results, key=lambda r: r["is"]["tot"])
    oos = best["t"][best["t"]["t"] >= SPLIT]
    p = oos["pips"].to_numpy()
    means = np.array([RNG.choice(p, len(p)).mean() for _ in range(5000)]) if len(p) else np.array([0.0])
    pval = float((means <= 0).mean())
    o = best["oos"]
    ok = o["avg"] > 0 and o["pf"] >= 1.10 and o["n"] >= 200 and pval < 0.05
    n_pos_is = sum(r["is"]["avg"] > 0 for r in results)
    n_pos_oos = sum(r["oos"]["avg"] > 0 for r in results)
    days = max((oos["t"].max() - oos["t"].min()).days, 1) if len(oos) else 1

    zone_txt = "en cualquier nivel" if best["zone"] is None else f"desde zona {best['zone']}/{100 - best['zone']}"
    L = ["# MALETA (scalping 5 y 15 min): prueba con datos reales", "",
         f"Datos de 1 minuto 2022–2024, {len(PAIRS)} pares, costos de cuenta estándar "
         f"(EUR/USD {COST_PIPS['EUR/USD']} pips por operación). {len(grid)} variantes probadas.", "",
         "## Mejor variante (elegida solo con 2022–2023)",
         f"**{best['tf']}**, cruce del estocástico 14-3-3 "
         f"{zone_txt}, "
         f"{'con' if best['trend'] else 'sin'} filtro de EMAs {EMA_FAST}/{EMA_MID}/{best['slow']}, "
         f"objetivo {best['tp']} pips, stop {best['sl']} pips, {'solo Londres/NY' if best['sess'] else 'todo el día'}.", "",
         "| Periodo | Operaciones | Acierto | Pips promedio (con costos) | Factor beneficio | Pips totales |",
         "|---|---|---|---|---|---|"]
    for name, s in (("2022–2023 (para elegir)", best["is"]), ("2024 (prueba real)", o)):
        L.append(f"| {name} | {s['n']} | {s['win']}% | {s['avg']:+} | {s['pf']} | {s['tot']:+.0f} |")
    L += ["", "2024 por par:", "", "| Par | Operaciones | Acierto | Pips promedio | Pesos por operación (0.01 lote) |", "|---|---|---|---|---|"]
    for pair, g in oos.groupby("pair"):
        s = summ(g["pips"])
        L.append(f"| {pair} | {s['n']} | {s['win']}% | {s['avg']:+} | {s['avg'] * MXN_PER_PIP_001[pair]:+.1f} |")
    L += ["", f"- Operaciones por día (2024): {len(oos) / days * 7 / 5:.1f}",
          f"- Probabilidad de que el resultado de 2024 sea suerte: {pval:.1%}",
          f"- Solo el cruce, sin EMAs ni zonas (la forma más simple): "
          f"{summ(pd.concat([r['t'] for r in results if r['zone'] is None and not r['trend']])['pips'])['avg']:+} pips promedio por operación.",
          f"- Variantes con ganancia promedio positiva: {n_pos_is}/{len(results)} en 2022–2023 y {n_pos_oos}/{len(results)} en 2024.",
          "", "## Decisión", f"**{'TIENE VENTAJA' if ok else 'NO TIENE VENTAJA'}** después de costos."]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
