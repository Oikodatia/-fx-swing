"""Descarga de precios gratis desde Yahoo Finance."""
import pandas as pd

from . import config


def resample_ohlc(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Convierte velas de 1h a la temporalidad deseada (ej. 4h)."""
    out = df.resample(rule, label="left", closed="left").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last"}
    )
    return out.dropna()


def load_pair(symbol: str, period: str = config.HISTORY_PERIOD) -> pd.DataFrame:
    """Devuelve velas de 4h con columnas Open, High, Low, Close (índice en UTC)."""
    import yfinance as yf

    raw = yf.download(
        symbol,
        period=period,
        interval=config.BASE_INTERVAL,
        auto_adjust=False,
        progress=False,
        threads=False,
    )
    if raw is None or raw.empty:
        raise RuntimeError(f"Sin datos para {symbol}")
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = raw.columns.get_level_values(0)
    raw = raw[["Open", "High", "Low", "Close"]].astype(float)
    if raw.index.tz is None:
        raw.index = raw.index.tz_localize("UTC")
    else:
        raw.index = raw.index.tz_convert("UTC")
    return resample_ohlc(raw, config.TIMEFRAME)


def drop_open_candle(df: pd.DataFrame, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """Quita la última vela si todavía no ha cerrado (para no dar señales a medias)."""
    if df.empty:
        return df
    now = now or pd.Timestamp.now(tz="UTC")
    last_open = df.index[-1]
    if last_open + pd.Timedelta(config.TIMEFRAME) > now:
        return df.iloc[:-1]
    return df
