"""App web (Streamlit): señales, gráficas, lotaje y prueba histórica."""
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fx import config
from fx.backtest import open_trade, run_backtest, stats
from fx.data import drop_open_candle, load_pair
from fx.notify import decimals
from fx.risk import lot_size, round_lots
from fx.strategy import add_indicators, latest_signal, trade_levels

st.set_page_config(page_title="Señales Forex Swing", page_icon="📈", layout="wide")
P = config.STRATEGY


@st.cache_data(ttl=1800, show_spinner=False)
def get_data(symbol: str) -> pd.DataFrame:
    return add_indicators(drop_open_candle(load_pair(symbol)))


def fmt(pair: str, x: float) -> str:
    return f"{x:,.{decimals(pair)}f}"


def lots_text(lots: float) -> str:
    r = round_lots(lots)
    return f"{r:.2f}" if r >= 0.01 else "0.01*"


# ---------- Encabezado y cuenta (visible también en celular) ----------
st.title("📈 Señales Forex Swing")
_desc = (
    f"entra al terminar un retroceso (RSI {P['rsi_long']}/{P['rsi_short']})"
    if P["family"] == "pullback"
    else f"entra al romper el máximo/mínimo de {P['donchian']} velas"
)
st.caption(
    f"Estrategia: sigue la tendencia (EMA {P['ema_fast']}/{P['ema_slow']}) y {_desc}. "
    f"Velas de {P['timeframe']}. Stop {P['sl_atr']} ATR, objetivo {P['tp_r']:g}x el riesgo (1:{P['tp_r']:g}). "
    "Incluye el spread del broker. Herramienta educativa, no es asesoría financiera."
)
c1, c2 = st.columns(2)
capital = c1.number_input("Tu capital (USD)", min_value=10.0, value=float(config.ACCOUNT["capital"]), step=100.0)
risk_pct = c2.number_input("Riesgo por operación (%)", min_value=0.25, max_value=3.0, value=float(config.ACCOUNT["risk_pct"]), step=0.25)

# ---------- Cargar datos ----------
data, results, infos = {}, {}, {}
with st.spinner("Descargando precios..."):
    for pair, symbol in config.PAIRS.items():
        try:
            df = get_data(symbol)
        except Exception as exc:
            st.warning(f"{pair}: no se pudieron descargar datos ({exc})")
            continue
        data[pair] = df
        trades = run_backtest(df, spread=config.SPREAD.get(pair, 0.0))
        results[pair] = (trades, stats(trades, risk_pct))
        infos[pair] = latest_signal(df)
        infos[pair]["abierta"] = open_trade(df)
        if infos[pair]["abierta"] is not None:
            infos[pair]["signal"] = 0  # ya hay operación abierta: no es señal nueva

tab1, tab2, tab3, tab4 = st.tabs(["Panel", "Gráficas", "Prueba histórica", "Historial"])

# ---------- Panel ----------
with tab1:
    active = {p: i for p, i in infos.items() if i["signal"] != 0}
    if active:
        st.subheader("Señales activas")
        for pair, info in active.items():
            lots, risk_usd = lot_size(pair, info["entry"], info["sl"], capital, risk_pct)
            side = "🟢 COMPRA" if info["signal"] == 1 else "🔴 VENTA"
            st.success(
                f"**{side} {pair}** — Entrada {fmt(pair, info['entry'])} · Stop {fmt(pair, info['sl'])} · "
                f"Objetivo {fmt(pair, info['tp'])} · **Lotaje: {lots_text(lots)}** (arriesgas ${risk_usd:,.2f})"
            )
    else:
        st.info(f"Sin señales nuevas en la última vela de {P['timeframe']}. Te llegará alerta a Telegram cuando haya una.")

    rows = []
    for pair, info in infos.items():
        df = data[pair]
        s = results[pair][1]
        # lotaje que tocaría con el stop de hoy (aunque no haya señal)
        lv = trade_levels(1, info["close"], info["atr"])
        lots, _ = lot_size(pair, lv["entry"], lv["sl"], capital, risk_pct)
        hi = df["High"].rolling(P["donchian"]).max().iloc[-1]
        lo = df["Low"].rolling(P["donchian"]).min().iloc[-1]
        rows.append(
            {
                "Par": pair,
                "Precio": fmt(pair, info["close"]),
                "Tendencia": info["trend"],
                "Señal": {1: "🟢 COMPRA", -1: "🔴 VENTA"}.get(info["signal"], "—"),
                "Operación abierta": (f"{info['abierta']['direccion']} desde {fmt(pair, info['abierta']['entrada'])}"
                                      if info["abierta"] else "—"),
                "Compra si rompe": fmt(pair, hi) if info["trend"] == "Alcista" else "—",
                "Venta si rompe": fmt(pair, lo) if info["trend"] == "Bajista" else "—",
                "Lotaje sugerido": lots_text(lots),
                "Acierto %": s.get("acierto_pct"),
                "Factor beneficio": s.get("factor_beneficio"),
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    st.caption(
        f"Lotaje sugerido = lotes para arriesgar {risk_pct:g}% de ${capital:,.0f} con el stop actual "
        f"({P['sl_atr']} ATR). Cambia con la volatilidad, por eso se recalcula en cada señal. "
        "* = tu riesgo es menor al mínimo de 0.01 lotes; con 0.01 arriesgarías más del % elegido. "
        "'Compra/Venta si rompe' = nivel que, al cerrar una vela más allá, genera la señal."
    )

# ---------- Gráficas ----------
with tab2:
    pair_tabs = st.tabs(list(data.keys()))
    for ptab, (pair, df0) in zip(pair_tabs, data.items()):
        with ptab:
            df = df0.tail(180)
            hi = df0["High"].rolling(P["donchian"]).max().shift().tail(180)
            lo = df0["Low"].rolling(P["donchian"]).min().shift().tail(180)
            fig = go.Figure(
                [
                    go.Candlestick(x=df.index, open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], name=pair, showlegend=False),
                    go.Scatter(x=df.index, y=df["ema_fast"], name=f"EMA {P['ema_fast']}", line=dict(width=1.5, color="#2563eb")),
                    go.Scatter(x=df.index, y=df["ema_slow"], name=f"EMA {P['ema_slow']}", line=dict(width=1.5, color="#f59e0b")),
                    go.Scatter(x=hi.index, y=hi, name=f"Máx {P['donchian']} velas", line=dict(width=1, dash="dot", color="#16a34a")),
                    go.Scatter(x=lo.index, y=lo, name=f"Mín {P['donchian']} velas", line=dict(width=1, dash="dot", color="#dc2626")),
                ]
            )
            tr_all = run_backtest(df0, include_open=True)
            tr = tr_all[tr_all["entrada_fecha"] >= df.index[0]] if not tr_all.empty else tr_all
            for side, sym, col in (("Compra", "triangle-up", "#16a34a"), ("Venta", "triangle-down", "#dc2626")):
                t = tr[tr["direccion"] == side] if not tr.empty else tr
                if len(t):
                    fig.add_trace(go.Scatter(x=t["entrada_fecha"], y=t["entrada"], mode="markers", name=f"Entrada {side.lower()}",
                                             marker=dict(symbol=sym, size=12, color=col, line=dict(width=1, color="white"))))
            info = infos[pair]
            lv = None
            if info["signal"] != 0:
                lv = (info["entry"], info["sl"], info["tp"])
            elif info["abierta"]:
                a = info["abierta"]
                lv = (a["entrada"], a["stop"], a["objetivo"])
            if lv:
                for y, name, color in zip(lv, ("Entrada", "Stop", "Objetivo"), ("#64748b", "#dc2626", "#16a34a")):
                    fig.add_hline(y=y, line_dash="dash", line_color=color, annotation_text=f"{name} {fmt(pair, y)}")
            fig.update_layout(
                height=460, xaxis_rangeslider_visible=False, margin=dict(l=5, r=5, t=30, b=5),
                title=f"{pair} — velas de {P['timeframe']} (últimos ~30 días)",
                legend=dict(orientation="h", y=-0.12),
            )
            fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
            st.plotly_chart(fig, use_container_width=True)
            st.caption(
                f"Tendencia: {info['trend']}. Las flechas marcan dónde la estrategia abrió operaciones; las líneas discontinuas, la operación actual. "
                "Las líneas punteadas son el máximo y mínimo de las últimas velas: romperlas a favor de la tendencia genera la señal."
            )

# ---------- Prueba histórica ----------
with tab3:
    if results:
        pair = st.selectbox("Par", list(results.keys()))
        trades, s = results[pair]
        if s.get("operaciones", 0) == 0:
            st.info("No hubo operaciones en el periodo.")
        else:
            m = st.columns(4)
            m[0].metric("Operaciones", s["operaciones"])
            m[1].metric("Acierto", f"{s['acierto_pct']}%")
            m[2].metric("Factor beneficio", s["factor_beneficio"])
            m[3].metric(f"Rendimiento (riesgo {risk_pct:g}%)", f"{s['rendimiento_pct']}%")
            m[0].metric("Ganancia total", f"{s['R_total']} R")
            m[1].metric("Promedio por operación", f"{s['R_promedio']} R")
            m[2].metric("Peor caída", f"{s['peor_caida_R']} R")
            m[3].metric("Peor racha perdedora", s["peor_racha_perdedora"])
            st.caption("1R = lo que arriesgas por operación. Con 1% de riesgo, 1R = 1% de tu cuenta.")
            curve = trades.set_index("salida_fecha")["R"].cumsum()
            fig = go.Figure(go.Scatter(x=curve.index, y=curve.values, mode="lines", name="R acumulado"))
            fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10), title="Ganancia acumulada (R)")
            st.plotly_chart(fig, use_container_width=True)
            with st.expander("Ver todas las operaciones"):
                st.dataframe(trades.round(5), hide_index=True, use_container_width=True)

# ---------- Historial ----------
with tab4:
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
