"""Filtro de noticias económicas de alto impacto (calendario gratuito semanal).

- Bloquea señales desde 1 hora antes hasta 1 hora después de una noticia fuerte
  de cualquiera de las monedas del par.
- Avisa en la alerta si viene una noticia fuerte en las próximas horas.
Se activa/desactiva con la variable NEWS_FILTER ("on" por defecto, "off" para apagar).
"""
import os

import pandas as pd

CALENDAR_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
BLOCK_BEFORE = pd.Timedelta(hours=1)
BLOCK_AFTER = pd.Timedelta(hours=1)
WARN_AHEAD = pd.Timedelta(hours=4)

CURRENCIES = {
    "EUR/USD": {"EUR", "USD"},
    "GBP/USD": {"GBP", "USD"},
    "USD/JPY": {"USD", "JPY"},
    "XAU/USD": {"USD"},
    "EUR/JPY": {"EUR", "JPY"},
}


def enabled() -> bool:
    return os.environ.get("NEWS_FILTER", "on").strip().lower() not in ("off", "0", "false", "no")


def fetch_events() -> pd.DataFrame | None:
    """Noticias de alto impacto de la semana (hora UTC). None si no se pudo descargar."""
    import requests

    try:
        resp = requests.get(CALENDAR_URL, timeout=20, headers={"User-Agent": "fx-swing-scanner"})
        resp.raise_for_status()
        ev = pd.DataFrame(resp.json())
    except Exception as exc:
        print(f"[aviso] No se pudo descargar el calendario de noticias: {exc}")
        return None
    if ev.empty:
        return ev
    ev = ev[ev["impact"].str.lower() == "high"].copy()
    ev["time"] = pd.to_datetime(ev["date"], utc=True)
    return ev[["time", "country", "title"]].sort_values("time").reset_index(drop=True)


def _for_pair(events: pd.DataFrame, pair: str) -> pd.DataFrame:
    return events[events["country"].isin(CURRENCIES.get(pair, set()))]


def blocking(events: pd.DataFrame | None, pair: str, now: pd.Timestamp) -> pd.DataFrame:
    """Noticias que bloquean una señal en este momento."""
    if events is None or events.empty:
        return pd.DataFrame(columns=["time", "country", "title"])
    ev = _for_pair(events, pair)
    return ev[(ev["time"] >= now - BLOCK_AFTER) & (ev["time"] <= now + BLOCK_BEFORE)]


def upcoming(events: pd.DataFrame | None, pair: str, now: pd.Timestamp, ahead: pd.Timedelta = WARN_AHEAD) -> pd.DataFrame:
    """Noticias fuertes próximas para el par."""
    if events is None or events.empty:
        return pd.DataFrame(columns=["time", "country", "title"])
    ev = _for_pair(events, pair)
    return ev[(ev["time"] > now) & (ev["time"] <= now + ahead)]


def describe(ev: pd.DataFrame) -> str:
    """Texto corto en hora de México (UTC-6)."""
    out = []
    for _, e in ev.iterrows():
        local = e["time"].tz_convert("America/Mexico_City")
        day = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"][local.dayofweek]
        out.append(f"{e['country']} {e['title']} ({day} {local:%H:%M} MX)")
    return "; ".join(out)
