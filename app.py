"""App web (Streamlit): panel de señales, prueba histórica y calculadora de lotes."""
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fx import config
from fx.backtest import run_backtest, stats
from fx.data import drop_open_candle, load_pair
from fx.notify import decimals
from fx.strategy import add_indicators, latest_signal

st.set_page_config(page_title="Señales Forex Swing", page_icon="📈", layout="wide")


@st.cache_data(ttl=1800, show_spinner=False)
def get_data(symbol: str) -> pd.DataFrame:
    return add_indicators(drop_open_candle(load_pair(symbol)))


def lot_size(pair: str, entry: float, sl: float, capital: float, risk_pct: float) -> tuple[float, float]:
    """Lotes estándar para arriesgar risk_pct del capital (cuenta en USD). Oro: 1 lote = 100 oz."""
    risk_usd = capital * risk_pct / 100
    dist = abs(entry - sl)
    usd_per_unit = dist if pair.endswith("/USD") else dist / entry
    units = risk_usd / usd_per_unit if usd_per_unit > 0 else 0
    size = config.CONTRACT_SIZE.get(pair, config.DEFAULT_CONTRACT_SIZE)
    return units / size, risk_usd


# ---------- Barra lateral ----------
st.sidebar.header("Tu cuenta")
capital = st.sidebar.number_input("Capital (USD)", min_value=10.0, value=1000.0, step=100.0)
risk_pct = st.sidebar.slider("Riesgo por operación (%)", 0.25, 3.0, 1.0, 0.25)
st.sidebar.caption(
    "Recomendado: 1% o menos. Con 10 pérdidas seguidas al 1% conservas ~90% de tu cuenta."
)
st.sidebar.divider()
st.sidebar.caption(
    "Herramienta educativa. No es asesoría financiera. Resultados pasados no garantizan resultados futuros."
)

st.title("📈 Señales Forex Swing")
P = config.STRATEGY
_desc = (
    f"entra al terminar un retroceso (RSI {P['rsi_long']}/{P['rsi_short']})"
    if P["family"] == "pullback"
    else f"entra al romper el máximo/mínimo de {P['donchian']} velas"
)
st.caption(
    f"Estrategia: sigue la tendencia (EMA {P['ema_fast']}/{P['ema_slow']}) y {_desc}. "
    f"Velas de {P['timeframe']}. Stop {P['sl_atr']} ATR, objetivo {P['tp_r']}x el riesgo (1:{P['tp_r']:g}). "
    "Incluye el spread del broker."
)

# ---------- Cargar todos los pares ----------
rows, data, results = [], {}, {}
with st.spinner("Descargando precios..."):
    for pair, symbol in config.PAIRS.items():
        try:
            df = get_data(symbol)
        except Exception as exc:
            st.warning(f"{pair}: no se pudieron descargar datos ({exc})")
            continue
        data[pair] = df
        trades = run_backtest(df, spread=config.SPREAD.get(pair, 0.0))
        s = stats(trades, risk_pct)
        results[pair] = (trades, s)
        info = latest_signal(df)
        sig = {1: "🟢 COMPRA", -1: "🔴 VENTA"}.get(info["signal"], "—")
        rows.append(
            {
                "Par": pair,
                "Precio": round(info["close"], decimals(pair)),
                "Tendencia": info["trend"],
                "RSI": round(info["rsi"], 1),
                "Señal ahora": sig,
                "Acierto histórico %": s.get("acierto_pct"),
                "Factor beneficio": s.get("factor_beneficio"),
                "Operaciones probadas": s.get("operaciones", 0),
            }
        )

tab1, tab2, tab3 = st.tabs(["Panel", "Prueba histórica", "Historial de alertas"])

# ---------- Panel ----------
with tab1:
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
        st.caption(
            "Factor beneficio > 1 = la estrategia ganó más de lo que perdió en el historial probado. "
            "Con riesgo:beneficio 1:2, un acierto de 35–50% es normal."
        )
    active = [(p, latest_signal(df)) for p, df in data.items() if latest_signal(df)["signal"] != 0]
    if active:
        st.subheader("Señales activas en la última vela")
        for pair, info in active:
            d = decimals(pair)
            lots, risk_usd = lot_size(pair, info["entry"], info["sl"], capital, risk_pct)
            side = "🟢 COMPRA" if info["signal"] == 1 else "🔴 VENTA"
            st.markdown(
                f"**{side} {pair}** — Entrada {info['entry']:.{d}f} · Stop {info['sl']:.{d}f} · "
                f"Objetivo {info['tp']:.{d}f} · Tamaño sugerido **{lots:.2f} lotes** "
                f"(arriesgas ${risk_usd:,.2f})"
            )
    else:
        st.info(f"Sin señales nuevas en la última vela de {P['timeframe']}. Te llegará alerta a Telegram cuando haya una.")

# ---------- Prueba histórica ----------
with tab2:
    if results:
        pair = st.selectbox("Par", list(results.keys()))
        trades, s = results[pair]
        if s.get("operaciones", 0) == 0:
            st.info("No hubo operaciones en el periodo.")
        else:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Operaciones", s["operaciones"])
            c2.metric("Acierto", f"{s['acierto_pct']}%")
            c3.metric("Factor beneficio", s["factor_beneficio"])
            c4.metric(f"Rendimiento (riesgo {risk_pct}%)", f"{s['rendimiento_pct']}%")
            c1.metric("Ganancia total", f"{s['R_total']} R")
            c2.metric("Promedio por operación", f"{s['R_promedio']} R")
            c3.metric("Peor caída", f"{s['peor_caida_R']} R")
            c4.metric("Peor racha perdedora", s["peor_racha_perdedora"])
            st.caption("1R = lo que arriesgas por operación. Con 1% de riesgo, 1R = 1% de tu cuenta.")

            curve = trades.set_index("salida_fecha")["R"].cumsum()
            fig = go.Figure(go.Scatter(x=curve.index, y=curve.values, mode="lines", name="R acumulado"))
            fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), title="Ganancia acumulada (R)")
            st.plotly_chart(fig, use_container_width=True)

            df = data[pair].tail(300)
            fig2 = go.Figure(
                [
                    go.Candlestick(x=df.index, open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], name=pair),
                    go.Scatter(x=df.index, y=df["ema_fast"], name="EMA 50", line=dict(width=1)),
                    go.Scatter(x=df.index, y=df["ema_slow"], name="EMA 200", line=dict(width=1)),
                ]
            )
            fig2.update_layout(height=420, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=30, b=10), title=f"{pair} — velas de {P['timeframe']}")
            st.plotly_chart(fig2, use_container_width=True)

            with st.expander("Ver todas las operaciones"):
                st.dataframe(trades.round(5), hide_index=True, use_container_width=True)

# ---------- Historial ----------
with tab3:
    path = Path(__file__).parent / "data" / "alerts.json"
    try:
        alerts = json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        alerts = []
    if alerts:
        hist = pd.DataFrame(alerts)[["time", "pair", "signal", "entry", "sl", "tp", "trend"]]
        hist["signal"] = hist["signal"].map({1: "Compra", -1: "Venta"})
        hist.columns = ["Vela (UTC)", "Par", "Señal", "Entrada", "Stop", "Objetivo", "Tendencia"]
        st.dataframe(hist.iloc[::-1], hide_index=True, use_container_width=True)
    else:
        st.info("Aún no hay alertas enviadas.")
