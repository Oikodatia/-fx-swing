"""Búsqueda sistemática de combinaciones de indicadores x temporalidades, con control de sobreajuste.

Diseño (fijado ANTES de ver resultados):
  Pista A (15m, 30m): datos de 1 minuto HistData. Descubrimiento 2022-2023 | validación bloqueada 2024.
  Pista B (1h, 2h, 4h): velas de 1h guardadas (2022-2026). Descubrimiento 2022-2024 | validación bloqueada 2025-2026.
  Familias: 1) ruptura con tendencia, 2) retroceso RSI con tendencia, 3) MACD con tendencia,
            4) reversión Bollinger en rango (ADX), 5) estocástico con EMAs (tipo MALETA), 6) ruptura del rango de Asia.
  Salidas: stop = k x ATR(14), objetivo = m x riesgo, cierre a 30 velas. Costos: spread + deslizamiento.
  Selección: solo con el descubrimiento (estadístico t de la ganancia por operación, >= 100 operaciones).
  Control de sobreajuste: Sharpe deflactado (Bailey y López de Prado 2014) y probabilidad de sobreajuste (PBO, CSCV).
  Validación: las 5 mejores de cada pista se prueban UNA vez en el periodo bloqueado.
  Criterio de éxito: en validación, ganancia promedio > 0, factor de beneficio >= 1.10, >= 50 operaciones,
                     probabilidad de suerte < 5%, y Sharpe deflactado >= 0.95 en descubrimiento.
"""
import itertools
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from scipy.stats import norm

from fx import config, store
from fx.data import resample_ohlc

HD_URL = "https://huggingface.co/datasets/elthariel/histdata_fx_1m/resolve/main"
INST = {"EUR/USD": "eurusd", "GBP/USD": "gbpusd", "USD/JPY": "usdjpy", "EUR/JPY": "eurjpy", "XAU/USD": "xauusd"}
COST = {"EUR/USD": 0.00015, "GBP/USD": 0.00019, "USD/JPY": 0.018, "EUR/JPY": 0.023, "XAU/USD": 0.50}
MAX_BARS = 30
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data" / "investigacion.md"
RNG = np.random.default_rng(5)
TRACKS = {
    "A": {"tfs": ("15min", "30min"), "start": "2022-01-01", "split": "2024-01-01", "label": "15m/30m"},
    "B": {"tfs": ("1h", "2h", "4h"), "start": "2022-02-14", "split": "2025-01-01", "label": "1h/2h/4h"},
}


# ---------------- datos ----------------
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
    df.columns = ["Open", "High", "Low", "Close"]
    return df[df.index >= pd.Timestamp("2022-01-01", tz="UTC")]


def load_track(track: str, raw: Path) -> dict:
    out = {}
    for pair, inst in INST.items():
        if track == "A":
            base = hd_1m(inst, raw)
        else:
            sym = config.PAIRS.get(pair)
            if not sym:
                continue
            base = store.load_stored(sym)
        out[pair] = {tf: resample_ohlc(base, tf).dropna() for tf in TRACKS[track]["tfs"]}
        print(track, pair, {tf: len(v) for tf, v in out[pair].items()}, flush=True)
    return out


# ---------------- indicadores ----------------
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def add_ind(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    c, h, l = d["Close"], d["High"], d["Low"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    d["atr"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    for n in (3, 6, 50, 200):
        d[f"e{n}"] = ema(c, n)
    delta = c.diff()
    up, dn = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean(), (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    d["rsi"] = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    m = ema(c, 12) - ema(c, 26)
    d["macd"], d["macds"] = m, ema(m, 9)
    mid, sd = c.rolling(20).mean(), c.rolling(20).std()
    d["bbu"], d["bbl"] = mid + 2 * sd, mid - 2 * sd
    pdm = (h.diff()).where((h.diff() > -l.diff()) & (h.diff() > 0), 0.0)
    ndm = (-l.diff()).where((-l.diff() > h.diff()) & (-l.diff() > 0), 0.0)
    atr_s = tr.ewm(alpha=1 / 14, adjust=False).mean()
    pdi = 100 * pdm.ewm(alpha=1 / 14, adjust=False).mean() / atr_s
    ndi = 100 * ndm.ewm(alpha=1 / 14, adjust=False).mean() / atr_s
    d["adx"] = (100 * (pdi - ndi).abs() / (pdi + ndi)).ewm(alpha=1 / 14, adjust=False).mean()
    lo14, hi14 = l.rolling(14).min(), h.rolling(14).max()
    k = (100 * (c - lo14) / (hi14 - lo14)).rolling(3).mean()
    d["k"], d["kd"] = k, k.rolling(3).mean()
    for n in (20, 55):
        d[f"hh{n}"], d[f"ll{n}"] = h.rolling(n).max().shift(), l.rolling(n).min().shift()
    return d


def cross_up(a, b):
    return (a > b) & (a.shift() <= b.shift())


def signals(d: pd.DataFrame, fam: str, p) -> np.ndarray:
    c = d["Close"]
    up_t, dn_t = (d["e50"] > d["e200"]) & (c > d["e200"]), (d["e50"] < d["e200"]) & (c < d["e200"])
    if fam == "ruptura":
        L, S = (c > d[f"hh{p}"]) & up_t, (c < d[f"ll{p}"]) & dn_t
    elif fam == "rsi_retroceso":
        lo, hi = p
        L, S = cross_up(d["rsi"], pd.Series(lo, index=d.index)) & up_t, cross_up(pd.Series(hi, index=d.index), d["rsi"]) & dn_t
    elif fam == "macd":
        L, S = cross_up(d["macd"], d["macds"]) & up_t, cross_up(d["macds"], d["macd"]) & dn_t
        if p == "retroceso":
            L, S = L & (d["macd"] < 0), S & (d["macd"] > 0)
    elif fam == "bollinger_rango":
        L = (c.shift() < d["bbl"].shift()) & (c > d["bbl"])
        S = (c.shift() > d["bbu"].shift()) & (c < d["bbu"])
        if p:
            L, S = L & (d["adx"] < p), S & (d["adx"] < p)
    elif fam == "estocastico":
        L = cross_up(d["k"], d["kd"]) & (d["k"].shift().rolling(3).min() <= 20)
        S = cross_up(d["kd"], d["k"]) & (d["k"].shift().rolling(3).max() >= 80)
        if p == "emas":
            L &= (d["e3"] > d["e6"]) & (d["e6"] > d["e50"])
            S &= (d["e3"] < d["e6"]) & (d["e6"] < d["e50"])
    elif fam == "rango_asia":
        day = d.index.floor("D")
        asia = d[(d.index.hour < 7)]
        rh = asia.groupby(asia.index.floor("D"))["High"].max().reindex(day).to_numpy()
        rl = asia.groupby(asia.index.floor("D"))["Low"].min().reindex(day).to_numpy()
        win = (d.index.hour >= 7) & (d.index.hour < 12)
        L = pd.Series((c.to_numpy() > rh) & win, index=d.index)
        S = pd.Series((c.to_numpy() < rl) & win, index=d.index)
        first = (L | S).groupby(day).cumsum() == 1  # solo la primera ruptura del día
        L, S = L & first, S & first
        if p == "tendencia":
            L, S = L & up_t, S & dn_t
    else:
        raise ValueError(fam)
    sig = np.where(L.fillna(False), 1, np.where(S.fillna(False), -1, 0))
    sig[:220] = 0
    return sig


def backtest(d: pd.DataFrame, sig: np.ndarray, k_atr: float, tp_r: float, cost: float) -> pd.DataFrame:
    o, h, l, c, a = (d[x].to_numpy() for x in ("Open", "High", "Low", "Close", "atr"))
    idx, n = d.index, len(d)
    out, i = [], 0
    while i < n - 1:
        s = sig[i]
        if s == 0 or not np.isfinite(a[i]) or a[i] <= 0:
            i += 1
            continue
        e = i + 1
        risk = k_atr * a[i]
        entry = o[e]
        slp, tpp = entry - s * risk, entry + s * tp_r * risk
        r, j = None, e
        for j in range(e, min(n, e + MAX_BARS)):
            if (l[j] <= slp) if s == 1 else (h[j] >= slp):
                r = -1.0
                break
            if (h[j] >= tpp) if s == 1 else (l[j] <= tpp):
                r = tp_r
                break
        if r is None:
            r = (c[j] - entry) * s / risk
        out.append((idx[e], r - cost / risk))
        i = j + 1
    return pd.DataFrame(out, columns=["t", "R"])


# ---------------- estadística ----------------
def summ(r) -> dict:
    r = np.asarray(r, dtype=float)
    if len(r) < 2:
        return {"n": len(r), "win": 0.0, "avg": 0.0, "pf": 0.0, "t": 0.0, "sr": 0.0}
    loss = -r[r <= 0].sum()
    sr = r.mean() / r.std(ddof=1) if r.std(ddof=1) > 0 else 0.0
    return {"n": len(r), "win": round(100 * (r > 0).mean(), 1), "avg": round(r.mean(), 3),
            "pf": round(r[r > 0].sum() / loss, 2) if loss > 0 else 9.99, "t": round(sr * math.sqrt(len(r)), 2), "sr": sr}


def deflated_sharpe(r: np.ndarray, n_trials: int, var_sr: float) -> float:
    """Probabilidad de que el Sharpe sea real después de corregir por el número de pruebas (Bailey y López de Prado)."""
    T = len(r)
    if T < 10 or r.std(ddof=1) == 0:
        return 0.0
    sr = r.mean() / r.std(ddof=1)
    g = 0.5772156649
    sr0 = math.sqrt(max(var_sr, 1e-12)) * ((1 - g) * norm.ppf(1 - 1 / n_trials) + g * norm.ppf(1 - 1 / (n_trials * math.e)))
    sk = pd.Series(r).skew()
    ku = pd.Series(r).kurt() + 3
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr ** 2, 1e-12))
    return float(norm.cdf((sr - sr0) * math.sqrt(T - 1) / den))


def pbo_cscv(monthly: pd.DataFrame, S: int = 8) -> float:
    """Probabilidad de sobreajuste: qué tan seguido la mejor configuración 'dentro' queda bajo la mediana 'fuera'."""
    months = monthly.index.to_numpy()
    groups = np.array_split(np.arange(len(months)), S)
    logits = []
    for comb in itertools.combinations(range(S), S // 2):
        ins = np.concatenate([groups[g] for g in comb])
        oos = np.concatenate([groups[g] for g in range(S) if g not in comb])
        perf_is, perf_oos = monthly.iloc[ins].mean(), monthly.iloc[oos].mean()
        best = perf_is.idxmax()
        rank = (perf_oos < perf_oos[best]).mean() + 0.5 / len(perf_oos)
        rank = min(max(rank, 1e-6), 1 - 1e-6)
        logits.append(math.log(rank / (1 - rank)))
    return float(np.mean(np.array(logits) <= 0))


def boot_p(r: np.ndarray) -> float:
    if len(r) < 2:
        return 1.0
    means = np.array([RNG.choice(r, len(r)).mean() for _ in range(5000)])
    return float((means <= 0).mean())


# ---------------- búsqueda ----------------
FAMILIES = {
    "ruptura": (20, 55),
    "rsi_retroceso": ((40, 60), (30, 70)),
    "macd": ("cruce", "retroceso"),
    "bollinger_rango": (20, None),
    "estocastico": ("solo", "emas"),
    "rango_asia": ("solo", "tendencia"),
}
EXITS = list(itertools.product((1.0, 1.5, 2.0), (1.0, 2.0, 3.0)))


def run_track(track: str, raw: Path) -> tuple[list, dict]:
    T = TRACKS[track]
    data = load_track(track, raw)
    split = pd.Timestamp(T["split"], tz="UTC")
    ind = {(pair, tf): add_ind(frames[tf]) for pair, frames in data.items() for tf in T["tfs"]}
    results = []
    for tf in T["tfs"]:
        for fam, params in FAMILIES.items():
            if fam == "rango_asia" and tf == "4h":
                continue
            for p in params:
                sigs = {pair: signals(ind[(pair, tf)], fam, p) for pair in data}
                for k_atr, tp_r in EXITS:
                    rows = []
                    for pair in data:
                        t = backtest(ind[(pair, tf)], sigs[pair], k_atr, tp_r, COST[pair])
                        t["pair"] = pair
                        rows.append(t)
                    t = pd.concat(rows, ignore_index=True)
                    disc, hold = t[t["t"] < split], t[t["t"] >= split]
                    results.append({"track": track, "tf": tf, "fam": fam, "p": p, "k": k_atr, "m": tp_r,
                                    "disc": disc, "hold": hold, "sd": summ(disc["R"]), "sh": summ(hold["R"])})
            print(track, tf, "listo", flush=True)
    return results, {"split": split}


def label(r) -> str:
    return f"{r['tf']} · {r['fam']} ({r['p']}) · stop {r['k']}×ATR · objetivo 1:{r['m']:g}"


def main() -> int:
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "raw"
    L = ["# Investigación: ¿existe una mejor combinación de indicadores y temporalidad?", "",
         "Diseño fijado antes de ver resultados: 6 familias de señales × 5 temporalidades × 9 salidas, 5 pares, costos reales.",
         "Se elige solo con el periodo de descubrimiento; el periodo de validación queda bloqueado y se usa una sola vez.",
         "Se corrige por el número de pruebas (Sharpe deflactado) y se mide la probabilidad de sobreajuste (PBO).", ""]
    winners = []
    for track in ("A", "B"):
        res, meta = run_track(track, raw)
        n_trials = len(res)
        srs = np.array([r["sd"]["sr"] for r in res if r["sd"]["n"] >= 30])
        var_sr = float(srs.var()) if len(srs) > 1 else 0.0
        elig = [r for r in res if r["sd"]["n"] >= 100]
        top = sorted(elig, key=lambda r: r["sd"]["t"], reverse=True)[:5]
        monthly = pd.DataFrame({i: r["disc"].set_index("t")["R"].resample("ME").sum() for i, r in enumerate(elig)}).fillna(0)
        pbo = pbo_cscv(monthly) if len(monthly) >= 8 and monthly.shape[1] > 1 else float("nan")
        pos_disc = sum(r["sd"]["avg"] > 0 for r in res)
        pos_hold = sum(r["sh"]["avg"] > 0 for r in res)
        T = TRACKS[track]
        L += [f"## Pista {track}: {T['label']}",
              f"Descubrimiento desde {T['start']} hasta {T['split']}; validación bloqueada desde {T['split']}. "
              f"{n_trials} configuraciones probadas.", "",
              f"- Configuraciones con ganancia promedio positiva: {pos_disc}/{n_trials} en descubrimiento; {pos_hold}/{n_trials} en validación.",
              f"- **Probabilidad de sobreajuste (PBO): {pbo:.0%}** (si es alta, la 'mejor' del descubrimiento suele fallar fuera).", "",
              "| # | Configuración | Desc.: ops / acierto / R prom / FB | Sharpe deflactado | Validación: ops / acierto / R prom / FB | Suerte (p) | ¿Pasa? |",
              "|---|---|---|---|---|---|---|"]
        for i, r in enumerate(top, 1):
            dsr = deflated_sharpe(r["disc"]["R"].to_numpy(), n_trials, var_sr)
            h = r["sh"]
            p = boot_p(r["hold"]["R"].to_numpy())
            ok = h["avg"] > 0 and h["pf"] >= 1.10 and h["n"] >= 50 and p < 0.05 and dsr >= 0.95
            if ok:
                winners.append((track, r))
            d = r["sd"]
            L.append(f"| {i} | {label(r)} | {d['n']} / {d['win']}% / {d['avg']:+} / {d['pf']} | {dsr:.2f} | "
                     f"{h['n']} / {h['win']}% / {h['avg']:+} / {h['pf']} | {p:.0%} | {'✅' if ok else '❌'} |")
        fam_best = {}
        for r in res:
            if r["sd"]["n"] >= 100 and (r["fam"] not in fam_best or r["sd"]["t"] > fam_best[r["fam"]]["sd"]["t"]):
                fam_best[r["fam"]] = r
        L += ["", "Mejor configuración por familia (elegida en descubrimiento) y cómo le fue en validación:", "",
              "| Familia | Configuración | R prom desc. | R prom validación | FB validación |", "|---|---|---|---|---|"]
        for fam, r in fam_best.items():
            L.append(f"| {fam} | {label(r)} | {r['sd']['avg']:+} | {r['sh']['avg']:+} | {r['sh']['pf']} |")
        if track == "B":
            ref = next(r for r in res if r["tf"] == "4h" and r["fam"] == "ruptura" and r["p"] == 55 and r["k"] == 1.5 and r["m"] == 2.0)
            L += ["", f"Referencia, **nuestra estrategia actual** ({label(ref)}): descubrimiento {ref['sd']['avg']:+} R/op "
                      f"(FB {ref['sd']['pf']}), validación {ref['sh']['avg']:+} R/op (FB {ref['sh']['pf']}, {ref['sh']['n']} ops)."]
        tf_rows = []
        for tf in T["tfs"]:
            rr = [r for r in res if r["tf"] == tf and r["sd"]["n"] >= 100]
            if rr:
                b = max(rr, key=lambda r: r["sd"]["t"])
                tf_rows.append(f"| {tf} | {b['sd']['avg']:+} | {b['sh']['avg']:+} | {sum(r['sh']['avg'] > 0 for r in rr)}/{len(rr)} |")
        L += ["", "Por temporalidad (mejor en descubrimiento → validación; y cuántas configuraciones ganan en validación):", "",
              "| Temporalidad | R prom desc. | R prom validación | Ganan en validación |", "|---|---|---|---|", *tf_rows, ""]
    L += ["## Conclusión",
          f"**{len(winners)} configuración(es) pasaron todos los filtros.**" if winners else
          "**Ninguna configuración pasó todos los filtros.** Lo que parece mejor en el descubrimiento no se sostiene en datos nuevos."]
    for track, r in winners:
        L.append(f"- Pista {track}: {label(r)}")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(L) + "\n")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
