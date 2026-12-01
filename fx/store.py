"""Historial acumulado de velas de 1 hora guardado en el repositorio (data/candles/).

Yahoo solo da los últimos ~2 años de velas de 1h; aquí se van guardando para que
la historia crezca con el tiempo y las revisiones sean cada vez más confiables.
"""
from pathlib import Path

import pandas as pd

from . import config
from .data import download, resample_ohlc

STORE = Path(__file__).resolve().parent.parent / "data" / "candles"


def _path(symbol: str) -> Path:
    return STORE / f"{symbol.replace('=', '').replace('^', '')}_1h.csv"


def load_stored(symbol: str) -> pd.DataFrame:
    p = _path(symbol)
    if not p.exists():
        return pd.DataFrame(columns=["Open", "High", "Low", "Close"])
    df = pd.read_csv(p, index_col=0)
    df.index = pd.to_datetime(df.index, utc=True)
    return df.astype(float)


def update(symbol: str, min_age_hours: float = 20) -> int:
    """Agrega velas nuevas (máximo una vez al día). Devuelve cuántas velas hay guardadas."""
    old = load_stored(symbol)
    now = pd.Timestamp.now(tz="UTC")
    if not old.empty and now - old.index[-1] < pd.Timedelta(hours=min_age_hours):
        return len(old)
    period = "730d" if old.empty else "60d"
    new = download(symbol, "1h", period)
    # la última vela de 1h puede estar incompleta: no se guarda
    new = new[new.index + pd.Timedelta("1h") <= now]
    merged = pd.concat([old, new])
    merged = merged[~merged.index.duplicated(keep="last")].sort_index()
    STORE.mkdir(parents=True, exist_ok=True)
    merged.round(6).to_csv(_path(symbol))
    return len(merged)


def update_all() -> dict:
    out = {}
    for pair, symbol in config.PAIRS.items():
        try:
            out[pair] = update(symbol)
        except Exception as exc:
            print(f"[aviso] No se pudieron guardar velas de {pair}: {exc}")
    return out


def history(symbol: str, timeframe: str = "4h") -> pd.DataFrame:
    """Toda la historia disponible: lo guardado + lo más reciente de Yahoo."""
    stored = load_stored(symbol)
    try:
        fresh = download(symbol, "1h", "60d")
        h1 = pd.concat([stored, fresh])
        h1 = h1[~h1.index.duplicated(keep="last")].sort_index()
    except Exception:
        h1 = stored
    if h1.empty:
        raise RuntimeError(f"Sin historial para {symbol}")
    return resample_ohlc(h1, timeframe) if timeframe != "1h" else h1
