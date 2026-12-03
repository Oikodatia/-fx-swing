"""App web (Streamlit): señales, gráficas, lotaje y prueba histórica."""
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fx import config, news, risk
from fx.backtest import costs, open_trade, run_backtest, stats
from fx.data import drop_open_candle, load_pair
from fx.notify import decimals
from fx.risk import lot_size, pnl_usd, round_lots, trade_money
from fx.strategy import add_indicators, latest_signal, trade_levels

st.set_page_config(page_title="Señales Forex Swing", page_icon="📈", layout="wide")
P = config.STRATEGY


@st.cache_data(ttl=110, show_spinner=False)
def get_raw(symbol: str) -> pd.DataFrame:
    """Velas incluyendo la que se está formando (datos con unos minutos de retraso)."""
    return load_pair(symbol)


@st.cache_data(ttl=1800, show_spinner=False)
def get_events():
    return news.fetch_events()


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
c3, c4 = st.columns(2)
news_on = c3.toggle("Filtro de noticias", value=True, help="Bloquea señales 1 h antes y 1 h después de noticias de alto impacto.")
if c4.button("🔄 Actualizar precios"):
    get_raw.clear()
lots_manual = st.number_input(
    "Lotaje (0 = automático)", min_value=0.0, max_value=100.0, value=0.0, step=0.01, format="%.2f",
    help="Escribe el lotaje que quieres usar y verás cuánto ganarías o perderías. Con 0, la app lo calcula con tu % de riesgo.",
)
lots_manual = lots_manual if lots_manual > 0 else None
now = pd.Timestamp.now(tz="UTC")
events = get_events() if news_on else None


def money_line(m: dict) -> str:
    pct = abs(m["loss_sl"]) / capital * 100
    return (f"Lotaje: **{m['lots']:.2f}**{' (tuyo)' if lots_manual else ' (automático)'}  \n"
            f"✅ Si llega al objetivo: **ganas ${m['gain_tp']:,.2f}** · "
            f"❌ Si toca el stop: **pierdes ${abs(m['loss_sl']):,.2f}** ({pct:.1f}% de tu cuenta)")

@st.fragment(run_every=120)
def vista():
    """Se vuelve a dibujar sola cada 2 minutos con precios nuevos."""
    now = pd.Timestamp.now(tz="UTC")
    st.caption(f"🕒 Actualizado a las {now.tz_convert('America/Mexico_City'):%H:%M:%S} (hora MX) · se actualiza solo cada 2 minutos")
    # ---------- Cargar datos ----------
    data, live, results, infos = {}, {}, {}, {}
    with st.spinner("Descargando precios..."):
        for pair, symbol in config.PAIRS.items():
            try:
                raw = get_raw(symbol)
            except Exception as exc:
                st.warning(f"{pair}: no se pudieron descargar datos ({exc})")
                continue
            if pair == "USD/JPY":
                risk.set_usdjpy(float(raw["Close"].iloc[-1]))  # para pasar EUR/JPY a dólares
            df = add_indicators(drop_open_candle(raw))  # señales: solo velas cerradas
            data[pair] = df
            live[pair] = add_indicators(raw)  # gráficas: incluye la vela en formación
            trades = run_backtest(df, **costs(pair))
            results[pair] = (trades, stats(trades, risk_pct))
            infos[pair] = latest_signal(df)
            infos[pair]["abierta"] = open_trade(df)
            if infos[pair]["abierta"] is not None:
                infos[pair]["signal"] = 0  # ya hay operación abierta: no es señal nueva
            infos[pair]["precio_actual"] = float(raw["Close"].iloc[-1])
            infos[pair]["bloqueo"] = news.describe(news.blocking(events, pair, now)) if news_on else ""
            infos[pair]["proxima"] = news.describe(news.upcoming(events, pair, now)) if news_on else ""

    tab1, tab2, tab3, tab4, tab5 = st.tabs(["Panel", "Gráficas", "Prueba histórica", "Resultados", "Mi bitácora"])

    # ---------- Panel ----------
    with tab1:
        active = {p: i for p, i in infos.items() if i["signal"] != 0}
        if active:
            st.subheader("Señales activas")
            for pair, info in active.items():
                m = trade_money(pair, info["signal"], info["entry"], info["sl"], info["tp"], capital, risk_pct, lots_manual)
                side = "🟢 COMPRA" if info["signal"] == 1 else "🔴 VENTA"
                text = (
                    f"**{side} {pair}** — Entrada {fmt(pair, info['entry'])} · Stop {fmt(pair, info['sl'])} · "
                    f"Objetivo {fmt(pair, info['tp'])}  \n" + money_line(m)
                )
                if info["bloqueo"]:
                    st.warning(f"{text}  \n⛔ Bloqueada por noticia: {info['bloqueo']}")
                else:
                    st.success(text + (f"  \n⚠️ Noticia próxima: {info['proxima']}" if info["proxima"] else ""))
        else:
            st.info(f"Sin señales nuevas en la última vela de {P['timeframe']}. Te llegará alerta a Telegram cuando haya una.")

        opened = {p: i for p, i in infos.items() if i["abierta"]}
        if opened:
            st.subheader("Operaciones abiertas (según la estrategia)")
            for pair, info in opened.items():
                a = info["abierta"]
                d = 1 if a["direccion"] == "Compra" else -1
                m = trade_money(pair, d, a["entrada"], a["stop"], a["objetivo"], capital, risk_pct, lots_manual)
                now_pl = pnl_usd(pair, d, a["entrada"], info["precio_actual"], m["lots"])
                st.info(
                    f"**{a['direccion']} {pair}** desde {fmt(pair, a['entrada'])} · Stop {fmt(pair, a['stop'])} · "
                    f"Objetivo {fmt(pair, a['objetivo'])}  \n"
                    f"Ahora ({fmt(pair, info['precio_actual'])}) vas: **{'ganando' if now_pl >= 0 else 'perdiendo'} ${abs(now_pl):,.2f}**  \n"
                    + money_line(m)
                )

        if news_on:
            if events is None:
                st.caption("⚠️ No se pudo descargar el calendario de noticias; el filtro no está revisando.")
            else:
                nxt = events[(events["time"] > now) & (events["time"] <= now + pd.Timedelta(hours=24))
                             & events["country"].isin({"USD", "EUR", "GBP", "JPY"})]
                if len(nxt):
                    st.caption("📅 Noticias fuertes en las próximas 24 h: " + news.describe(nxt))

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
                    "Precio": fmt(pair, info["precio_actual"]),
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
        periodos = {"3 días": 18, "1 semana": 36, "2 semanas": 72, "1 mes": 150}
        periodo = st.radio("Periodo", list(periodos), index=1, horizontal=True, key="periodo")
        nbars = periodos[periodo]
        pair_tabs = st.tabs(list(data.keys()))
        for ptab, (pair, df0) in zip(pair_tabs, live.items()):
            with ptab:
                df = df0.tail(nbars)
                hi = df0["High"].rolling(P["donchian"]).max().shift().tail(nbars)
                lo = df0["Low"].rolling(P["donchian"]).min().shift().tail(nbars)
                fig = go.Figure(
                    [
                        go.Candlestick(x=df.index, open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"], name=pair, showlegend=False),
                        go.Scatter(x=df.index, y=df["ema_fast"], name=f"EMA {P['ema_fast']}", line=dict(width=1.5, color="#2563eb")),
                        go.Scatter(x=df.index, y=df["ema_slow"], name=f"EMA {P['ema_slow']}", line=dict(width=1.5, color="#f59e0b")),
                        go.Scatter(x=hi.index, y=hi, name=f"Máx {P['donchian']} velas", line=dict(width=1, dash="dot", color="#16a34a")),
                        go.Scatter(x=lo.index, y=lo, name=f"Mín {P['donchian']} velas", line=dict(width=1, dash="dot", color="#dc2626")),
                    ]
                )
                tr_all = run_backtest(data[pair], include_open=True)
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
                y_lo, y_hi = float(df["Low"].min()), float(df["High"].max())
                if lv:
                    for y, name, color in zip(lv, ("Entrada", "Stop", "Objetivo"), ("#64748b", "#dc2626", "#16a34a")):
                        fig.add_hline(y=y, line_dash="dash", line_color=color, annotation_text=f"{name} {fmt(pair, y)}",
                                      annotation_position="top left")
                    y_lo, y_hi = min(y_lo, *lv), max(y_hi, *lv)
                pad = (y_hi - y_lo) * 0.06
                fig.update_yaxes(range=[y_lo - pad, y_hi + pad], fixedrange=True, side="right")
                fig.update_xaxes(fixedrange=True)
                fig.update_layout(
                    dragmode=False,
                    height=460, xaxis_rangeslider_visible=False, margin=dict(l=5, r=5, t=30, b=5),
                    title=dict(text=f"{pair} · {fmt(pair, infos[pair]['precio_actual'])} · {df.index[-1].tz_convert('America/Mexico_City'):%d/%m %H:%M} MX", font=dict(size=14)),
                    legend=dict(orientation="h", y=-0.12),
                )
                fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
                st.plotly_chart(fig, use_container_width=True, key=f"chart_{pair}",
                                config={"displayModeBar": False, "scrollZoom": False, "doubleClick": False})
                st.caption(
                    f"Tendencia: {info['trend']}. Las flechas marcan dónde la estrategia abrió operaciones; las líneas discontinuas, la operación actual. "
                    "Las líneas punteadas son el máximo y mínimo de las últimas velas: romperlas a favor de la tendencia genera la señal. "
                    "Para ver más o menos velas usa el selector de Periodo (el zoom con los dedos está desactivado para que no se deforme). "
                    "La última vela se está formando; la app se actualiza sola cada 2 minutos y los precios llegan con unos minutos de retraso."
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

    # ---------- Historial y resultados reales ----------
    with tab4:
        path = Path(__file__).parent / "data" / "alerts.json"
        try:
            alerts = json.loads(path.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            alerts = []
        if alerts:
            hist = pd.DataFrame(alerts)
            for col in ("bloqueada", "resultado", "R"):
                if col not in hist:
                    hist[col] = None
            sent = hist[hist["bloqueada"].isna()]
            closed = sent[sent["resultado"].notna()]
            st.subheader("Resultados reales de las alertas")
            if len(closed):
                r = closed["R"].astype(float)
                live_pf = round(r[r > 0].sum() / -r[r <= 0].sum(), 2) if (r <= 0).any() else None
                all_bt = pd.concat([t["R"] for t, _ in results.values() if not t.empty])
                bt_pf = round(all_bt[all_bt > 0].sum() / -all_bt[all_bt <= 0].sum(), 2)
                k = st.columns(4)
                k[0].metric("Operaciones cerradas", len(closed))
                k[1].metric("Acierto real", f"{100 * (r > 0).mean():.0f}%", f"histórico {100 * (all_bt > 0).mean():.0f}%", delta_color="off")
                k[2].metric("Factor beneficio real", live_pf if live_pf is not None else "—", f"histórico {bt_pf}", delta_color="off")
                k[3].metric("Ganancia real", f"{r.sum():+.1f} R", f"≈ {r.sum() * risk_pct:+.1f}% de la cuenta", delta_color="off")
                st.caption("Se necesitan al menos 30 operaciones para que la comparación con el histórico sea confiable.")
            else:
                st.info("Aún no se cierra ninguna alerta. Aquí verás el acierto y la ganancia reales conforme toquen stop u objetivo.")
            n_open = len(sent) - len(closed)
            if n_open:
                st.caption(f"{n_open} alerta(s) siguen abiertas.")

            def estado(row):
                if isinstance(row["bloqueada"], str) and row["bloqueada"]:
                    return f"⛔ Bloqueada ({row['bloqueada']})"
                if isinstance(row["resultado"], str):
                    icon = "✅" if float(row["R"]) > 0 else "❌"
                    return f"{icon} {row['resultado']} ({float(row['R']):+.2f} R)"
                return "⏳ Abierta"

            hist["estado"] = hist.apply(estado, axis=1)
            hist = hist[["time", "pair", "signal", "entry", "sl", "tp", "estado"]]
            hist["signal"] = hist["signal"].map({1: "Compra", -1: "Venta"})
            hist.columns = ["Vela (UTC)", "Par", "Señal", "Entrada", "Stop", "Objetivo", "Estado"]
            st.subheader("Historial de alertas")
            st.dataframe(hist.iloc[::-1], hide_index=True, use_container_width=True)
        else:
            st.info("Aún no hay alertas enviadas.")

    with tab5:
        mi_bitacora()


def mi_bitacora():
    """Operaciones reales registradas desde Telegram con /op (las sigue el escáner cada 15 min)."""
    st.markdown(
        "**Registra cada operación que hagas** en el grupo de Telegram:  \n"
        "• Si tomaste una alerta con sus mismos precios: toca **✅ La tomé** debajo de la alerta.  \n"
        "• Si tus precios fueron distintos: **responde a la alerta** con entrada, stop, objetivo y lote "
        "(ej. `1.08410 1.08602 1.08279 0.01`).  \n"
        "• Operación por tu cuenta: `/op venta eurusd 1.08396 sl 1.08602 tp 1.08279 lote 0.01`  \n"
        "Si la cierras a mano: `/cerrar eurusd 1.0830` · Resumen al momento: `/mis` · "
        "Cada 14 días llega un resumen de tu conducta."
    )
    try:
        ops = json.loads((Path(__file__).parent / "data" / "journal.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        ops = []
    if not ops:
        st.info("Aún no hay operaciones registradas.")
        return
    df = pd.DataFrame(ops)
    for col in ("resultado", "R", "usd", "senal"):
        if col not in df:
            df[col] = None
    closed = df[df["resultado"].notna()]
    rr = ((df["tp"] - df["entry"]).abs() / (df["entry"] - df["sl"]).abs()).mean()
    k = st.columns(4)
    k[0].metric("Operaciones", len(df), f"{len(df) - len(closed)} abiertas", delta_color="off")
    if len(closed):
        usd = closed["usd"].astype(float)
        k[1].metric("Ganadas / perdidas", f"{(usd > 0).sum()} / {(usd <= 0).sum()}")
        k[2].metric("Resultado", f"${usd.sum():+,.2f}", f"{closed['R'].astype(float).sum():+.1f} R", delta_color="off")
    k[3].metric("Riesgo/beneficio que eliges", f"1:{rr:.2f}", f"la app usa 1:{P['tp_r']:g}", delta_color="off")
    if rr < 1:
        st.warning(f"En promedio arriesgas más de lo que buscas ganar: necesitas acertar {100 / (1 + rr):.0f}% para no perder.")

    sig = df["senal"].notna()
    c = st.columns(2)
    for col, name, g in ((c[0], "Siguiendo señales de la app", df[sig]), (c[1], "Por tu cuenta", df[~sig])):
        gc = g[g["resultado"].notna()]
        txt = f"{len(g)} operaciones"
        if len(gc):
            txt += f" · {100 * (gc['usd'].astype(float) > 0).mean():.0f}% ganadas · {gc['R'].astype(float).sum():+.1f} R"
        col.metric(name, txt)

    def estado(r):
        if isinstance(r["resultado"], str):
            return f"{'✅' if float(r['usd']) > 0 else '❌'} {r['resultado']} ${float(r['usd']):+,.2f} ({float(r['R']):+.2f} R)"
        return "⏳ Abierta"

    df["Estado"] = df.apply(estado, axis=1)
    df["Origen"] = df["senal"].map(lambda s: "Señal de la app" if isinstance(s, dict) else "Por su cuenta")
    df["Tipo"] = df["dir"].map({1: "Compra", -1: "Venta"})
    df["Fecha"] = pd.to_datetime(df["abierta"]).dt.tz_convert("America/Mexico_City").dt.strftime("%d/%m %H:%M")
    show = df[["Fecha", "quien", "pair", "Tipo", "entry", "sl", "tp", "lots", "Origen", "Estado"]]
    show.columns = ["Fecha (MX)", "Quién", "Par", "Tipo", "Entrada", "Stop", "Objetivo", "Lotes", "Origen", "Estado"]
    st.dataframe(show.iloc[::-1], hide_index=True, use_container_width=True)


vista()

