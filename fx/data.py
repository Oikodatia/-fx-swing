"""Descarga de precios gratis desde Yahoo Finance."""
import pandas as pd

from . import config


def resample_ohlc(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Convierte velas a una temporalidad mayor (ej. 1h -> 4h)."""
    out = df.resample(rule, label="left", closed="left").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
    )
    return out.dropna()


def download(symbol: str, interval: str, period: str) -> pd.DataFrame:
    import yfinance as yf

    raw = yf.download(symbol, period=period, interval=interval, auto_adjust=False, progress=False, threads=False)
    if raw is None or raw.empty:
        raise RuntimeError(f"Sin datos para {symbol}")
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    raw = raw[["Open", "High", "Low", "Close"]].astype(float).dropna()
    raw.index = raw.index.tz_localize("UTC") if raw.index.tz is None else raw.index.tz_convert("UTC")
    return raw


def load_pair(symbol: str, timeframe: str | None = None, period: str | None = None) -> pd.DataFrame:
    """Velas OHLC en la temporalidad pedida (índice en UTC)."""
    timeframe = timeframe or config.STRATEGY["timeframe"]
    interval, default_period = config.HISTORY[timeframe]
    raw = download(symbol, interval, period or default_period)
    if timeframe == "4h":
        return resample_ohlc(raw, "4h")
    return raw


def drop_open_candle(df: pd.DataFrame, timeframe: str | None = None, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """Quita la última vela si todavía no ha cerrado (para no dar señales a medias)."""
    if df.empty:
        return df
    timeframe = timeframe or config.STRATEGY["timeframe"]
    now = now or pd.Timestamp.now(tz="UTC")
    if df.index[-1] + pd.Timedelta(timeframe) > now:
        return df.iloc[:-1]
    return df
