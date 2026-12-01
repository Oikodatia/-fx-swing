"""Agrega 2 años más de velas de 1h (antes de lo que ya tenemos) usando Dukascopy (gratis).

Uso (lo corre el workflow "Agregar 2 años de historial"):
    python extend_history.py            # descarga y pega
    python extend_history.py --sin-descarga raw   # usa CSV ya descargados en raw/

Por cada par:
1. Si no hay velas guardadas (par nuevo), primero baja los ~2 años de Yahoo.
2. Baja de Dukascopy desde 2 años antes de la primera vela guardada hasta 45 días después
   (esos 45 días se usan para empatar precios: el oro de Yahoo es futuro y Dukascopy es spot).
3. Pega solo las velas anteriores a lo que ya había y guarda en data/candles/.
4. Corre la estrategia actual en toda la historia y compara los 2 años nuevos contra los que ya teníamos.
"""
import subprocess
import sys
from pathlib import Path

import pandas as pd

from fx import config, store
from fx.backtest import costs, run_backtest, stats
from fx.data import resample_ohlc
from fx.strategy import add_indicators

DUKA = {"EUR/USD": "eurusd", "GBP/USD": "gbpusd", "USD/JPY": "usdjpy", "XAU/USD": "xauusd", "EUR/JPY": "eurjpy"}
YEARS_BACK = pd.Timedelta(days=730)
OVERLAP = pd.Timedelta(days=45)
ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "data" / "historia_extendida.md"


def download_duka(inst: str, start: pd.Timestamp, end: pd.Timestamp, raw: Path) -> Path:
    raw.mkdir(parents=True, exist_ok=True)
    cmd = ["npx", "--yes", "dukascopy-node@latest", "-i", inst, "-from", f"{start:%Y-%m-%d}", "-to", f"{end:%Y-%m-%d}",
           "-t", "h1", "-f", "csv", "-dir", str(raw), "-fn", inst, "-r", "3", "-bs", "10", "-bp", "500", "-s"]
    for intento in range(3):
        print("  ", " ".join(cmd), flush=True)
        if subprocess.run(cmd).returncode == 0 and (raw / f"{inst}.csv").exists():
            break
        print(f"   reintento {intento + 1}")
    return raw / f"{inst}.csv"


def read_duka(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.strip().lower() for c in df.columns]
    ts = df["timestamp"]
    idx = pd.to_datetime(ts, unit="ms", utc=True) if pd.api.types.is_numeric_dtype(ts) else pd.to_datetime(ts, utc=True)
    out = pd.DataFrame({"Open": df["open"], "High": df["high"], "Low": df["low"], "Close": df["close"]})
    out.index = idx
    out = out.astype(float).dropna()
    if out.empty or out.index[0].year < 2000:
        raise RuntimeError(f"fechas raras en {path.name}: {out.index[:1].tolist()}")
    # Dukascopy rellena fines de semana con velas planas: se quitan
    flat = (out["High"] == out["Low"])
    return out[~flat].sort_index()


def extend_pair(pair: str, symbol: str, raw: Path, descargar: bool) -> dict:
    stored = store.load_stored(symbol)
    if stored.empty:
        print(f"   {pair}: par nuevo, bajando ~2 años de Yahoo primero")
        store.update(symbol, min_age_hours=0)
        stored = store.load_stored(symbol)
    first = stored.index[0]
    inst = DUKA[pair]
    path = download_duka(inst, first - YEARS_BACK, first + OVERLAP, raw) if descargar else raw / f"{inst}.csv"
    if not path.exists():
        raise RuntimeError(f"no se pudo descargar {inst}")
    duka = read_duka(path)

    # Empatar precios con lo que ya teníamos (diferencia típica en las horas que coinciden)
    common = duka.index.intersection(stored.index)
    offset = float((stored.loc[common, "Close"] - duka.loc[common, "Close"]).median()) if len(common) >= 50 else 0.0
    duka = duka + offset

    older = duka[duka.index < first]
    merged = pd.concat([older, stored])
    merged = merged[~merged.index.duplicated(keep="last")].sort_index()
    merged.round(6).to_csv(store._path(symbol))
    return {"par": pair, "velas_nuevas": len(older), "desde": merged.index[0], "antes_desde": first,
            "horas_coinciden": len(common), "ajuste_precio": offset}


def evaluate(pair: str, symbol: str, cut: pd.Timestamp) -> tuple[dict, dict, dict]:
    h1 = store.load_stored(symbol)
    df = add_indicators(resample_ohlc(h1, config.STRATEGY["timeframe"]))
    t = run_backtest(df, **costs(pair))
    if t.empty:
        return {"operaciones": 0}, {"operaciones": 0}, {"operaciones": 0}
    when = pd.to_datetime(t["entrada_fecha"], utc=True)
    return stats(t[when < cut]), stats(t[when >= cut]), stats(t)


def fmt(s: dict) -> str:
    if not s.get("operaciones"):
        return "0 | – | – | – |"
    return f"{s['operaciones']} | {s['acierto_pct']}% | {s['factor_beneficio']} | {s['R_total']:+} |"


def main() -> int:
    args = sys.argv[1:]
    descargar = "--sin-descarga" not in args
    raw = Path([a for a in args if not a.startswith("--")][0]) if [a for a in args if not a.startswith("--")] else ROOT / "raw"

    info, cuts = [], {}
    for pair, symbol in config.PAIRS.items():
        print(f"== {pair} ==", flush=True)
        try:
            r = extend_pair(pair, symbol, raw, descargar)
            info.append(r)
            cuts[pair] = r["antes_desde"]
            print(f"   +{r['velas_nuevas']} velas de 1h; ahora desde {r['desde']:%d/%m/%Y}; ajuste {r['ajuste_precio']:+.5f}")
        except Exception as exc:
            print(f"   [error] {pair}: {exc}")

    lines = ["# Historial extendido (+2 años con Dukascopy)", "",
             f"Estrategia actual sin cambios: {config.STRATEGY['timeframe']} {config.STRATEGY['family']}, "
             f"Donchian {config.STRATEGY['donchian']}, stop {config.STRATEGY['sl_atr']} ATR, 1:{config.STRATEGY['tp_r']}. "
             "Con spread, deslizamiento y swap.", "",
             "| Par | Velas 1h agregadas | Historia desde | Ajuste de precio |", "|---|---|---|---|"]
    for r in info:
        lines.append(f"| {r['par']} | {r['velas_nuevas']} | {r['desde']:%d/%m/%Y} | {r['ajuste_precio']:+.5f} |")
    lines += ["", "| Par | Periodo | Operaciones | Acierto | Factor beneficio | R total |", "|---|---|---|---|---|---|"]
    tot_new, tot_old = [], []
    for pair, symbol in config.PAIRS.items():
        if pair not in cuts:
            continue
        new, old, allp = evaluate(pair, symbol, cuts[pair])
        lines.append(f"| {pair} | 2 años nuevos | {fmt(new)}")
        lines.append(f"| {pair} | lo que ya teníamos | {fmt(old)}")
        lines.append(f"| **{pair}** | **todo** | {fmt(allp)}")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
