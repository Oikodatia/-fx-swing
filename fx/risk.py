"""Tamaño de posición (lotaje) para arriesgar un % fijo de la cuenta."""
from . import config


def lot_size(pair: str, entry: float, sl: float, capital: float, risk_pct: float) -> tuple[float, float]:
    """Lotes estándar para arriesgar risk_pct del capital (cuenta en USD). Oro: 1 lote = 100 oz.

    Devuelve (lotes, dólares en riesgo).
    """
    risk_usd = capital * risk_pct / 100
    dist = abs(entry - sl)
    usd_per_unit = dist if pair.endswith("/USD") else dist / entry
    units = risk_usd / usd_per_unit if usd_per_unit > 0 else 0
    size = config.CONTRACT_SIZE.get(pair, config.DEFAULT_CONTRACT_SIZE)
    return units / size, risk_usd


def round_lots(lots: float) -> float:
    """Redondea hacia abajo al mínimo de 0.01 lotes que aceptan los brokers."""
    return max(0.0, int(lots * 100) / 100)
