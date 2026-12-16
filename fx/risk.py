"""Tamaño de posición (lotaje) para arriesgar un % fijo de la cuenta."""
from . import config

# Precio de USD/JPY para pasar a dólares pares como EUR/JPY (scan y app lo actualizan con el precio real)
USDJPY_RATE = 150.0
GBPUSD_RATE = 1.29  # aproximado, para pares que cotizan en libras (EUR/GBP)


def set_usdjpy(rate: float) -> None:
    global USDJPY_RATE
    if rate and rate > 0:
        USDJPY_RATE = float(rate)


def usd_per_quote(pair: str, price: float) -> float:
    """Dólares que vale 1 unidad de la moneda cotizada (la de la derecha del par)."""
    if pair.endswith("/USD"):
        return 1.0
    if pair.startswith("USD/"):
        return 1.0 / price
    if pair.endswith("/JPY"):
        return 1.0 / USDJPY_RATE
    if pair.endswith("/GBP"):
        return GBPUSD_RATE
    raise ValueError(f"No sé convertir {pair} a dólares")


def lot_size(pair: str, entry: float, sl: float, capital: float, risk_pct: float) -> tuple[float, float]:
    """Lotes estándar para arriesgar risk_pct del capital (cuenta en USD). Oro: 1 lote = 100 oz.

    Devuelve (lotes, dólares en riesgo).
    """
    risk_usd = capital * risk_pct / 100
    dist = abs(entry - sl)
    usd_per_unit = dist * usd_per_quote(pair, entry)
    units = risk_usd / usd_per_unit if usd_per_unit > 0 else 0
    size = config.CONTRACT_SIZE.get(pair, config.DEFAULT_CONTRACT_SIZE)
    return units / size, risk_usd


def round_lots(lots: float) -> float:
    """Redondea hacia abajo al mínimo de 0.01 lotes que aceptan los brokers."""
    return max(0.0, int(lots * 100) / 100)


def pnl_usd(pair: str, direction: int, entry: float, exit_price: float, lots: float) -> float:
    """Ganancia (+) o pérdida (-) en dólares de cerrar en exit_price."""
    units = lots * config.CONTRACT_SIZE.get(pair, config.DEFAULT_CONTRACT_SIZE)
    diff = (exit_price - entry) * direction * units
    return diff * usd_per_quote(pair, exit_price)


def trade_money(pair: str, direction: int, entry: float, sl: float, tp: float, capital: float, risk_pct: float,
                lots_override: float | None = None) -> dict:
    """Lotes a usar (mínimo 0.01, o los que elija el usuario) y cuánto se gana al objetivo / pierde al stop."""
    if lots_override:
        lots = lots_override
    else:
        lots, _ = lot_size(pair, entry, sl, capital, risk_pct)
        lots = max(round_lots(lots), 0.01)
    return {
        "lots": lots,
        "gain_tp": pnl_usd(pair, direction, entry, tp, lots),
        "loss_sl": pnl_usd(pair, direction, entry, sl, lots),
    }
