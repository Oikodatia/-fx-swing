"""Agrega 2 años más de velas de 1h (antes de lo que ya tenemos) usando HistData (gratis, copia en Hugging Face).

Uso (lo corre el workflow "Agregar 2 años de historial"):
    python extend_history.py            # descarga y pega
    python extend_history.py --sin-descarga raw   # usa CSV ya descargados en raw/

Por cada par:
1. Si no hay velas guardadas (par nuevo), primero baja los ~2 años de Yahoo.
2. Toma de HistData desde 2 años antes de la primera vela guardada hasta 45 días después
   (esos 45 días se usan para empatar precios: el oro de Yahoo es futuro y HistData es spot).
3. Pega solo las velas anteriores a lo que ya había y guarda en data/candles/.
4. Corre la estrategia actual en toda la historia y compara los 2 años nuevos contra los que ya teníamos.
"""
import sys
from pathlib import Path

import pandas as pd

from fx import config, store
from fx.backtest import costs, run_backtest, stats
from fx.data import resample_ohlc
from fx.strategy import add_indicators

DUKA = {"EUR/USD": "eurusd", "GBP/USD": "gbpusd", "USD/JPY": "usdjpy", "XAU/USD": "xauusd", "EUR/JPY": "eurjpy"}
HD_URL = "https://huggingface.co/datasets/elthariel/histdata_fx_1m/resolve/main"
YEARS_BACK = pd.Timedelta(days=730)
START = pd.Timestamp("2022-02-14", tz="UTC")   # mismo inicio para todos (EUR/JPY incluido)
OVERLAP = pd.Timedelta(days=45)
ROOT = Path(__file__).resolve().parent
REPORT = ROOT / "data" / "historia_extendida.md"


def download_hd(inst: str, raw: Path) -> Path:
    """Velas de 1 minuto de HistData (copia pública y gratis en Hugging Face)."""
    import requests
    raw.mkdir(parents=True, exist_ok=True)
    path = raw / f"{inst}.parquet"
    url = f"{HD_URL}/{inst}/ticks.parquet"
    for intento in range(3):
        try:
            print("   bajando", url, flush=True)
            with requests.get(url, stream=True, timeout=120) as r:
                r.raise_for_status()
                with open(path, "wb") as f:
                    for chunk in r.iter_content(1 << 20):
                        f.write(chunk)
            return path
        except Exception as exc:
            print(f"   reintento {intento + 1}: {exc}")
    raise RuntimeError(f"no se pudo descargar {inst}")


def read_hd(path: Path, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    df = pd.read_parquet(path)
    df.columns = [c.strip().lower() for c in df.columns]
    ts = pd.to_datetime(df["ts"], utc=True)
    df = df.set_index(ts)[["open", "high", "low", "close"]].astype(float).sort_index()
    df = df[(df.index >= start) & (df.index < end)]
    if df.empty:
        raise RuntimeError(f"{path.name} no tiene datos entre {start:%Y-%m-%d} y {end:%Y-%m-%d}")
    h1 = df.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()
    h1.columns = ["Open", "High", "Low", "Close"]
    return h1[h1["High"] > h1["Low"]]


def extend_pair(pair: str, symbol: str, raw: Path, descargar: bool) -> dict:
    stored = store.load_stored(symbol)
    if stored.empty:
        print(f"   {pair}: par nuevo, bajando ~2 años de Yahoo primero")
        store.update(symbol, min_age_hours=0)
        stored = store.load_stored(symbol)
    first = stored.index[0]
    inst = DUKA[pair]
    path = download_hd(inst, raw) if descargar else raw / f"{inst}.parquet"
    duka = read_hd(path, min(first - YEARS_BACK, START), first + OVERLAP)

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

    lines = ["# Historial extendido (+2 años con HistData)", "",
             f"Estrategia actual sin cambios: {config.STRATEGY['timeframe']} {config.STRATEGY['family']}, "
             f"Donchian {config.STRATEGY['donchian']}, stop {config.STRATEGY['sl_atr']} ATR, 1:{config.STRATEGY['tp_r']}. "
             "Con spread, deslizamiento y swap.", "",
             "| Par | Velas 1h agregadas | Historia desde | Ajuste de precio |", "|---|---|---|---|"]
    for r in info:
        lines.append(f"| {r['par']} | {r['velas_nuevas']} | {r['desde']:%d/%m/%Y} | {r['ajuste_precio']:+.5f} |")
    lines += ["", "| Par | Periodo | Operaciones | Acierto | Factor beneficio | R total |", "|---|---|---|---|---|---|"]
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
