"""¿Qué instrumentos nuevos de FxPro sirven con la estrategia swing actual? (reglas fijadas antes de ver resultados)

Estrategia: la del bot, SIN reoptimizar (ruptura 55 velas a favor de EMA50/200, stop 1.5 ATR, máx. 30 velas).
Salidas: "2R" (objetivo 2R, la de las señales) y "trail" (sin objetivo; desde +1R el stop sigue a 1.5R del máximo).
Marcos: 4h (el actual) y 1d.
Costos: spread visto en FxPro el 29-dic-2026 x 1.5 (deslizamiento) + swap anual supuesto. Si el precio abre más allá del
stop, se sale a esa apertura (los huecos de acciones e índices cuestan más de 1R).
Control: entradas al azar en el mismo instrumento y dirección, en todo el periodo. Quita el mérito de "la acción ya subió".
Pasa si: >= 40 ops, R > 0 en todo el periodo y en los últimos 4 años, factor >= 1.15 en los últimos 4 años,
gana en >= 60% de los años, supera al azar y q < 0.10 (Benjamini-Hochberg sobre TODAS las pruebas).
"""
import io
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import requests
from scipy.stats import norm, t as tdist

from fx.data import resample_ohlc
from fx.strategy import add_indicators

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "data"
RECENT = pd.Timestamp("2023-01-01", tz="UTC")
SWAP = {"Acciones": 0.07, "Índices": 0.05, "Materias primas": 0.05, "Cripto": 0.20, "Forex/oro actuales": 0.03, "Dólar": 0.03}
# nombre: (clase, símbolo Yahoo, spread en % del precio, HistData, Binance)
I = {}


def add(clase, items):
    for n, y, s, *x in items:
        I[n] = (clase, y, s, x[0] if x else None, x[1] if len(x) > 1 else None)


add("Acciones", [("Tesla", "TSLA", .156), ("NVIDIA", "NVDA", .285), ("Apple", "AAPL", .146), ("Alphabet", "GOOGL", .227),
    ("Amazon", "AMZN", .216), ("AMD", "AMD", .272), ("Netflix", "NFLX", .047), ("Coinbase", "COIN", .062), ("UnitedHealth", "UNH", .246),
    ("Alcoa", "AA", .335), ("Broadcom", "AVGO", .219), ("Nasdaq Inc", "NDAQ", .244), ("TSMC", "TSM", .294), ("Coca-Cola", "KO", .243),
    ("JPMorgan", "JPM", .248), ("Boeing", "BA", .279), ("MicroStrategy", "MSTR", .273), ("Super Micro", "SMCI", .339),
    ("Philip Morris", "PM", .259), ("PayPal", "PYPL", .265), ("Berkshire B", "BRK-B", .221), ("Occidental", "OXY", .281),
    ("Pfizer", "PFE", .338), ("American Airlines", "AAL", .577), ("Spotify", "SPOT", .129), ("Eli Lilly", "LLY", .036),
    ("ASML", "ASML", .263), ("Chevron", "CVX", .224), ("Visa", "V", .027), ("Lockheed", "LMT", .5), ("Oracle", "ORCL", .069),
    ("Adobe", "ADBE", .265), ("Costco", "COST", .261), ("Novo Nordisk", "NVO", .323)])
add("Índices", [("Nasdaq 100", "NQ=F", .0043, "nsxusd"), ("DAX", "^GDAXI", .016, "grxeur"), ("Nikkei 225", "^N225", .0164, "jpxjpy"),
    ("FTSE 100", "^FTSE", .046, "ukxgbp"), ("CAC 40", "^FCHI", .207, "frxeur"), ("Euro Stoxx 50", "^STOXX50E", .047, "etxeur"),
    ("Russell 2000", "RTY=F", .044), ("Dow Jones", "YM=F", .008), ("SMI Suiza", "^SSMI", .033)])
add("Materias primas", [("Petróleo WTI", "CL=F", .038, "wtiusd"), ("Petróleo Brent", "BZ=F", .023, "bcousd"), ("Plata", "SI=F", .051, "xagusd"),
    ("Gas natural", "NG=F", .63), ("Platino", "PL=F", .33), ("Paladio", "PA=F", .46), ("Cobre", "HG=F", .079), ("Azúcar", "SB=F", .35), ("Soya", "ZS=F", .119)])
add("Dólar", [("Índice dólar", "DX-Y.NYB", .0094, "udxusd")])
add("Cripto", [("Bitcoin", "BTC-USD", .031, None, "BTCUSDT"), ("Binance Coin", "BNB-USD", .725, None, "BNBUSDT"), ("Bitcoin Cash", "BCH-USD", 1.22, None, "BCHUSDT"),
    ("Cardano", "ADA-USD", 1.83, None, "ADAUSDT"), ("Chainlink", "LINK-USD", 1.15, None, "LINKUSDT"), ("Avalanche", "AVAX-USD", 1.91, None, "AVAXUSDT"),
    ("Aave", "AAVE-USD", 1.42, None, "AAVEUSDT"), ("Algorand", "ALGO-USD", 1.2, None, "ALGOUSDT"), ("Aptos", "APT21794-USD", 1.95, None, "APTUSDT"),
    ("BAT", "BAT-USD", 1.41, None, "BATUSDT")])
add("Forex/oro actuales", [("EUR/USD", "EURUSD=X", .0075, "eurusd"), ("GBP/USD", "GBPUSD=X", .0078, "gbpusd"), ("USD/JPY", "USDJPY=X", .0068, "usdjpy"),
    ("EUR/JPY", "EURJPY=X", .012, "eurjpy"), ("Oro", "GC=F", .0065, "xauusd")])


def norm_cols(d):
    d = d[["Open", "High", "Low", "Close"]].astype(float).dropna()
    d.index = pd.to_datetime(d.index, utc=True)
    d = d[~d.index.duplicated()].sort_index()
    return d[(d > 0).all(axis=1)]


def yahoo(symbols, interval, **k):
    import yfinance as yf
    out = {}
    for s in symbols:
        for _ in range(3):
            try:
                r = yf.download(s, interval=interval, auto_adjust=True, progress=False, threads=False, **k)
                if isinstance(r.columns, pd.MultiIndex):
                    r.columns = r.columns.get_level_values(0)
                if len(r):
                    out[s] = norm_cols(r)
                    break
            except Exception as exc:
                print("yahoo", s, interval, type(exc).__name__, flush=True)
    return out


def binance(sym):
    def month(m):
        r = requests.get(f"https://data.binance.vision/data/spot/monthly/klines/{sym}/4h/{sym}-4h-{m}.zip", timeout=60)
        if r.status_code != 200:
            return None
        z = zipfile.ZipFile(io.BytesIO(r.content))
        d = pd.read_csv(z.open(z.namelist()[0]), header=None)
        d = d[pd.to_numeric(d[0], errors="coerce").notna()].astype(float)
        ts = d[0].where(d[0] < 1e14, d[0] / 1000)  # desde 2025 viene en microsegundos
        return pd.DataFrame({"Open": d[1].values, "High": d[2].values, "Low": d[3].values, "Close": d[4].values}, index=pd.to_datetime(ts.values, unit="ms", utc=True))
    with ThreadPoolExecutor(8) as ex:
        parts = [x for x in ex.map(month, [str(p) for p in pd.period_range("2017-08", "2026-12", freq="M")]) if x is not None]
    return norm_cols(pd.concat(parts)) if parts else None


def histdata(inst, raw):
    import patron2_study as P
    m = P.hd_1m(inst, raw)
    m.index = m.index + pd.Timedelta(hours=5)
    h = m.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    h.columns = ["Open", "High", "Low", "Close"]
    (raw / f"{inst}.parquet").unlink(missing_ok=True)
    return norm_cols(h)


def outcomes(df, d, exit_, spread, swap, T=30):
    """R y vela de salida para una entrada en la apertura siguiente a CADA vela, en dirección d."""
    o, h, l, c, a = (df[k].to_numpy(float) for k in ("Open", "High", "Low", "Close", "atr"))
    n = len(df)
    tm = df.index.view("int64") / 8.64e13 if df.index.unit == "ns" else df.index.as_unit("ns").view("int64") / 8.64e13
    i = np.arange(n - 1)
    ent, risk = o[i + 1], 1.5 * a[i]
    ok = np.isfinite(risk) & (risk > 0)
    R, J = np.full(n - 1, np.nan), np.full(n - 1, n)
    stop, mfe, live = np.full(n - 1, -1.0), np.zeros(n - 1), ok.copy()
    with np.errstate(all="ignore"):
        for k in range(T):
            j = i + 1 + k
            live &= j < n
            jj = np.minimum(j, n - 1)
            op, hi, lo, cl = ((x[jj] - ent) * d / risk for x in (o, h, l, c))
            best, worst = (hi, lo) if d == 1 else (lo, hi)
            sl = live & (worst <= stop)
            R[sl], J[sl] = np.minimum(stop, op)[sl], jj[sl]
            live &= ~sl
            if exit_ == "2R":
                tp = live & (best >= 2)
                R[tp], J[tp] = 2.0, jj[tp]
                live &= ~tp
            else:
                mfe = np.where(live, np.maximum(mfe, best), mfe)
                stop = np.where(live & (mfe >= 1), np.maximum(stop, mfe - 1.5), stop)
            if k == T - 1:
                R[live], J[live] = cl[live], jj[live]
        dur = tm[np.minimum(J, n - 1)] - tm[i + 1]
        R = R - (spread * 1.5 / 100 + swap * dur / 365) * ent / risk
    return R, J


def evaluate(name, tf, df, start=None):
    clase, _, spread, *_ = I[name]
    if len(df) < 400:
        return []
    df = add_indicators(df)
    sig, rng, rows = df["signal"].to_numpy(), np.random.default_rng(1), []
    for ex in ("2R", "trail"):
        out = {d: outcomes(df, d, ex, spread, SWAP[clase]) for d in (1, -1)}
        tr, i = [], 0
        while i < len(df) - 1:
            d = sig[i]
            if d == 0 or (start is not None and df.index[i] < start) or not np.isfinite(out[d][0][i]):
                i += 1
                continue
            tr.append((i, d, out[d][0][i]))
            i = int(out[d][1][i]) + 1
        if len(tr) < 5:
            continue
        # todo el periodo, no el mismo año: el año de una ruptura ya trae la subida que la causó y sesgaría el control
        base, ctrl = {d: np.nanmean(out[d][0][200:]) for d in (1, -1)}, []
        for ii, d, _ in tr:
            ctrl.append(base[d])
        rows.append(pd.DataFrame({"inst": name, "clase": clase, "tf": tf, "salida": ex, "t": df.index[[x[0] for x in tr]],
                                  "dir": [x[1] for x in tr], "R": [x[2] for x in tr], "azar": ctrl}))
    return rows


def p1(x):
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    if len(x) < 5 or x.std() == 0:
        return 1.0
    return float(tdist.sf(x.mean() / (x.std(ddof=1) / np.sqrt(len(x))), len(x) - 1))


def bh(p):
    p = np.asarray(p, float)
    o = np.argsort(p)
    q = np.minimum.accumulate((p[o] * len(p) / np.arange(1, len(p) + 1))[::-1])[::-1]
    r = np.empty(len(p))
    r[o] = np.minimum(q, 1)
    return r


def pf(r):
    neg = -r[r <= 0].sum()
    return r[r > 0].sum() / neg if neg > 0 else np.nan


def summary(T, keys, monthly=False):
    rows = []
    for k, g in T.groupby(keys):
        rec = g[g["t"] >= RECENT]
        y = g.groupby(g["t"].dt.year)["R"].agg(["sum", "size"])
        y = y[y["size"] >= 3]["sum"]
        months = max(1, (g["t"].max() - g["t"].min()).days / 30.4)
        m = g.groupby(g["t"].dt.strftime("%Y-%m"))["R"].sum() if monthly else g["R"]
        ex = g["R"] - g["azar"]
        rows.append({**dict(zip(keys, k)), "desde": g["t"].min().year, "ops": len(g), "ops_mes": len(g) / months, "acierto": 100 * (g["R"] > 0).mean(),
                     "R": g["R"].mean(), "azar": g["azar"].mean(), "pf": pf(g["R"]), "ops4": len(rec), "acierto4": 100 * (rec["R"] > 0).mean() if len(rec) else np.nan,
                     "R4": rec["R"].mean(), "pf4": pf(rec["R"]) if len(rec) else np.nan, "anios": len(y), "pos": int((y > 0).sum()),
                     "p": p1(m), "p_azar": p1(ex)})
    S = pd.DataFrame(rows)
    S["q"] = bh(S["p"])
    return S


def table(S, first):
    L = ["| " + " | ".join(first) + " | Desde | Ops | Ops/mes | Acierto | R prom | Azar | Factor | Ops 4a | Acierto 4a | R 4a | Factor 4a | Años + | q |",
         "|" + "---|" * (len(first) + 13)]
    for _, r in S.iterrows():
        L.append("| " + " | ".join(str(r[k]) for k in first) + f" | {r.desde} | {r.ops} | {r.ops_mes:.1f} | {r.acierto:.0f}% | {r.R:+.3f} | {r.azar:+.3f} | {r.pf:.2f} | "
                 f"{r.ops4} | {r.acierto4:.0f}% | {r.R4:+.3f} | {r.pf4:.2f} | {r.pos}/{r.anios} | {r.q:.3f} |")
    return L


def report(T):
    S = summary(T, ["inst", "clase", "tf", "salida"])
    S["pasa"] = ((S.ops >= 40) & (S.R > 0) & (S.R4 > 0) & (S.pf4 >= 1.15) & (S.pos >= .6 * S.anios) & (S.R > S.azar) & (S.q < .10) & (S.clase != "Forex/oro actuales"))
    G = summary(T, ["clase", "tf", "salida"], monthly=True)
    ok = S[S.pasa].sort_values("R4", ascending=False)
    L = ["# Instrumentos nuevos con la estrategia swing actual", "", "```", __doc__.strip(), "```", "",
         f"{len(S)} pruebas ({S.inst.nunique()} instrumentos). 4a = últimos 4 años (2023–2026). Azar = R promedio de entradas al azar en la misma dirección.", "",
         f"## Pasan ({len(ok)})", ""] + (table(ok, ["inst", "clase", "tf", "salida"]) if len(ok) else ["Ninguno pasa todos los filtros."])
    near = S[(S.clase != "Forex/oro actuales") & (S.ops >= 40)].sort_values("p").head(25)
    L += ["", "## Los 25 más cercanos", ""] + table(near, ["inst", "clase", "tf", "salida"])
    L += ["", "## Por grupo (prueba por mes, porque los instrumentos de un grupo se mueven juntos)", ""] + table(G.sort_values(["tf", "salida", "R4"], ascending=[True, True, False]), ["clase", "tf", "salida"])
    L += ["", "## Referencia: los pares actuales", ""] + table(S[S.clase == "Forex/oro actuales"], ["inst", "clase", "tf", "salida"])
    (OUT / "nuevos_swing.md").write_text("\n".join(L) + "\n")
    S.round(4).to_csv(OUT / "nuevos_swing.csv", index=False)
    print("\n".join(L))
    return S, G


def main():
    raw = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "raw"
    raw.mkdir(exist_ok=True)
    ys = {v[1]: k for k, v in I.items()}
    H1, D1 = yahoo(ys, "1h", period="730d"), yahoo(ys, "1d", start="2012-01-01")
    rows, falta = [], []
    for name, (clase, y, _, hd, bn) in I.items():
        n0 = len(rows)
        try:
            if bn:
                b = binance(bn)
                if b is not None:
                    rows += evaluate(name, "4h", b) + evaluate(name, "1d", resample_ohlc(b, "1d"))
            elif hd:
                h = histdata(hd, raw)
                end = h.index[-1]
                rows += evaluate(name, "4h", resample_ohlc(h, "4h"))
                if y in H1:  # continúa donde termina HistData
                    rows += evaluate(name, "4h", resample_ohlc(H1[y], "4h"), start=end)
                if y in D1:
                    rows += evaluate(name, "1d", D1[y])
            else:
                if y in H1:
                    rows += evaluate(name, "4h", resample_ohlc(H1[y], "4h"))
                if y in D1:
                    rows += evaluate(name, "1d", D1[y])
        except Exception as exc:
            print("ERROR", name, repr(exc), flush=True)
        if len(rows) == n0:
            falta.append(name)
        print(name, len(rows) - n0, flush=True)
    T = pd.concat(rows, ignore_index=True)
    report(T)
    print("SIN DATOS:", falta)


if __name__ == "__main__":
    main()
