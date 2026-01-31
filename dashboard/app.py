import os, sys
sys.path.append(os.path.dirname(os.path.dirname(__file__)))

import pandas as pd
import streamlit as st
import plotly.graph_objects as go
import plotly.express as px

from storage.state import save_state, load_state
from config import settings
from data.market_data import get_klines
from features.indicators import add_ema, add_trend_filter
from strategies.breakout import add_breakout_signals
from execution.paper import run_paper_trading

from analytics.fifo_pnl import fifo_pnl_all


# --- Load persisted params into session_state (so sliders keep their last value even after restart) ---
state = load_state()
saved_params = state.get("params", {})

defaults = {
    "mode": saved_params.get("mode", "PAPER"),
    "symbol": saved_params.get("symbol", settings.SYMBOL),
    "limit": int(saved_params.get("limit", settings.LIMIT)),
    "position_pct": float(saved_params.get("position_pct", settings.POSITION_PCT)),
    "sl_pct": float(saved_params.get("sl_pct", settings.STOP_LOSS_PCT)),
    "tp_pct": float(saved_params.get("tp_pct", settings.TAKE_PROFIT_PCT)),
    "fee_rate": float(saved_params.get("fee_rate", settings.FEE_RATE)),
    "allow_long": bool(saved_params.get("allow_long", settings.ALLOW_LONG)),
    "allow_short": bool(saved_params.get("allow_short", settings.ALLOW_SHORT)),
}

for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


st.set_page_config(page_title="Trading Bot Dashboard", layout="wide")
st.title("📊 Trading Bot — Dashboard")

# Sidebar controls
st.sidebar.header("Modo")
mode = st.sidebar.selectbox(
    "Selecciona modo",
    ["PAPER", "BINANCE_TESTNET", "BINANCE_LIVE"],
    key="mode",
)

st.sidebar.divider()
st.sidebar.header("Configuración")

symbol = st.sidebar.text_input("Symbol", key="symbol")
limit = st.sidebar.slider("Velas (limit)", 200, 1500, key="limit", step=50)

position_pct = st.sidebar.slider("Position %", 0.05, 0.50, key="position_pct", step=0.01)
sl_pct = st.sidebar.slider("Stop Loss %", 0.002, 0.030, key="sl_pct", step=0.001)
tp_pct = st.sidebar.slider("Take Profit %", 0.002, 0.050, key="tp_pct", step=0.001)
fee_rate = st.sidebar.slider("Fee rate", 0.0, 0.003, key="fee_rate", step=0.0001)

allow_long = st.sidebar.checkbox("Allow LONG", key="allow_long")
allow_short = st.sidebar.checkbox("Allow SHORT", key="allow_short")

st.sidebar.caption("Nota: Si en la misma vela toca SL y TP, se asume SL primero (conservador).")

# --- params snapshot ---
params = {
    "mode": mode,
    "symbol": symbol,
    "limit": int(limit),
    "position_pct": float(position_pct),
    "sl_pct": float(sl_pct),
    "tp_pct": float(tp_pct),
    "fee_rate": float(fee_rate),
    "allow_long": bool(allow_long),
    "allow_short": bool(allow_short),
}


# =========================
# MODE: BINANCE
# =========================
if mode in ("BINANCE_TESTNET", "BINANCE_LIVE"):
    from execution.binance_live import (
        BinanceModeConfig, make_client, get_spot_wallet_snapshot,
        get_price_map_usdt, value_wallet_in_usdt,
        market_buy_quote_usdt, market_sell_quote_usdt,
    )

    st.subheader("💼 Binance Spot Wallet")

    if mode == "BINANCE_TESTNET":
        api_key = os.getenv("BINANCE_TESTNET_KEY", "")
        api_secret = os.getenv("BINANCE_TESTNET_SECRET", "")
        cfg = BinanceModeConfig(mode="TESTNET", api_key=api_key, api_secret=api_secret)
    else:
        api_key = os.getenv("BINANCE_API_KEY", "")
        api_secret = os.getenv("BINANCE_API_SECRET", "")
        cfg = BinanceModeConfig(mode="LIVE", api_key=api_key, api_secret=api_secret)

    if not cfg.api_key or not cfg.api_secret:
        st.error("Faltan API keys en tu .env para este modo.")
        st.stop()

    try:
        client = make_client(cfg)
        snap = get_spot_wallet_snapshot(client, omit_zero=True)
        price_map = get_price_map_usdt(client)
        valuation = value_wallet_in_usdt(snap["balances"], price_map)
    except Exception as e:
        st.error(f"Error conectando con Binance: {e}")
        st.stop()

    rows_df = pd.DataFrame(valuation["rows"])
    unpriced_df = pd.DataFrame(valuation["unpriced"])
    total_usdt = float(valuation["total_usdt"])

    # --- Portfolio analytics ---
    st.subheader("📊 Portfolio Analytics (≈ USDT)")

    usdt_value = float(rows_df.loc[rows_df["asset"] == "USDT", "value_usdt"].sum()) if not rows_df.empty else 0.0
    btc_value = float(rows_df.loc[rows_df["asset"] == "BTC", "value_usdt"].sum()) if not rows_df.empty else 0.0
    alts_value = max(total_usdt - usdt_value - btc_value, 0.0)

    usdt_pct = (usdt_value / total_usdt * 100.0) if total_usdt > 0 else 0.0
    btc_pct = (btc_value / total_usdt * 100.0) if total_usdt > 0 else 0.0
    alts_pct = (alts_value / total_usdt * 100.0) if total_usdt > 0 else 0.0

    a1, a2, a3, a4 = st.columns(4)
    a1.metric("Total (USDT)", f"{total_usdt:,.2f}")
    a2.metric("USDT (cash)", f"{usdt_value:,.2f}", f"{usdt_pct:.1f}%")
    a3.metric("BTC exposure", f"{btc_value:,.2f}", f"{btc_pct:.1f}%")
    a4.metric("Alts (resto)", f"{alts_value:,.2f}", f"{alts_pct:.1f}%")

    st.divider()

    # --- Holdings table ---
    st.subheader("📌 Holdings valuados")
    if rows_df.empty:
        st.warning("No se pudieron valuar assets.")
    else:
        st.dataframe(
            rows_df[["asset","total","value_usdt","weight_pct","route"]].sort_values("value_usdt", ascending=False),
            use_container_width=True
        )

        st.subheader("🏆 Top 10 holdings")
        st.dataframe(
            rows_df[["asset","value_usdt","weight_pct"]].head(10),
            use_container_width=True
        )

        st.subheader("🍩 Distribución del portfolio")
        pie_df = rows_df.copy()
        pie_df = pie_df[pie_df["value_usdt"] > 0]
        fig_pie = px.pie(pie_df, values="value_usdt", names="asset")
        st.plotly_chart(fig_pie, use_container_width=True)

    if not unpriced_df.empty:
        st.subheader("⚠️ Assets sin ruta de precio")
        st.dataframe(unpriced_df, use_container_width=True)

    # --- state objects (siempre definidos en Binance) ---
    wallet = {"mode": mode, "balances": snap["balances"], "valuation": valuation}
    trades = []
    stats = {"mode": mode, "total_usdt": total_usdt}

    # Mantener orders existentes (no pisarlas)
    existing = load_state()
    orders = existing.get("orders", [])

    # Persist snapshot + params
    save_state(wallet, trades, stats, params=params, orders=orders)

    state_now = load_state()
    st.sidebar.caption(f"state.json updated_at: {state_now.get('updated_at')}")

    # -------------------------
    # PnL FIFO (Realized + Unrealized)
    # -------------------------
    st.divider()
    st.subheader("📈 PnL FIFO (Realized + Unrealized)")

    fifo_rows, totals = fifo_pnl_all(orders, price_map)

    if not fifo_rows:
        st.info("Aún no hay órdenes FILLED registradas para calcular PnL FIFO.")
    else:
        fifo_df = pd.DataFrame(fifo_rows).sort_values("total_pnl", ascending=False)

        t1, t2, t3, t4 = st.columns(4)
        t1.metric("Realized PnL", f"{totals['realized_pnl']:,.2f} USDT")
        t2.metric("Unrealized PnL", f"{totals['unrealized_pnl']:,.2f} USDT")
        t3.metric("Open cost", f"{totals['open_cost_usdt']:,.2f} USDT")
        t4.metric("Open value", f"{totals['open_value_usdt']:,.2f} USDT")

        st.dataframe(
            fifo_df[[
                "symbol",
                "open_qty","open_avg","mark_price",
                "open_cost_usdt","open_value_usdt",
                "realized_pnl","unrealized_pnl","total_pnl"
            ]],
            use_container_width=True
        )

        with st.expander("🔎 Ver lots abiertos (FIFO)"):
            sym_list = fifo_df["symbol"].tolist()
            sym_sel = st.selectbox("Símbolo", sym_list)
            lots = next((r["lots_open"] for r in fifo_rows if r["symbol"] == sym_sel), [])

            if lots:
                st.dataframe(pd.DataFrame(lots), use_container_width=True)
            else:
                st.info("No hay lots abiertos para este símbolo.")

    # =========================
    # ENABLE TRADING (TESTNET only)
    # =========================
    st.divider()
    st.subheader("🧪 Trading (manual)")

    if mode != "BINANCE_TESTNET":
        st.info("Modo LIVE: hoy lo dejamos solo lectura. Trading manual solo en TESTNET.")
        st.stop()

    enable_trading = st.checkbox("Enable Trading (TESTNET)", value=False)
    confirm = st.text_input("Escribe ENABLE para confirmar", value="", placeholder="ENABLE")

    if not enable_trading:
        st.warning("Trading desactivado. No se enviará ninguna orden.")
        st.stop()

    if confirm.strip().upper() != "ENABLE":
        st.warning("Confirma escribiendo ENABLE para habilitar los botones.")
        st.stop()

    st.success("Trading habilitado en TESTNET ✅ (manual)")

    order_symbol = st.text_input("Symbol para operar", value=symbol)
    quote_amount = st.number_input("Monto (USDT) por orden", min_value=1.0, value=10.0, step=1.0)

    c1, c2 = st.columns(2)

    with c1:
        if st.button("BUY MARKET (USDT)"):
            try:
                resp = market_buy_quote_usdt(client, order_symbol, float(quote_amount))
                st.success("Orden BUY enviada (TESTNET).")
                st.json(resp)

                new_state = load_state()
                orders = new_state.get("orders", [])
                orders.append({
                    "time": pd.Timestamp.now().isoformat(),
                    "mode": "BINANCE_TESTNET",
                    "action": "BUY",
                    "symbol": order_symbol,
                    "quote_amount": float(quote_amount),
                    "response": resp,
                })
                save_state(wallet, trades, stats, params=params, orders=orders)

            except Exception as e:
                st.error(f"Error BUY: {e}")

    with c2:
        if st.button("SELL MARKET (≈USDT)"):
            try:
                resp = market_sell_quote_usdt(client, order_symbol, float(quote_amount))
                st.success("Orden SELL enviada (TESTNET).")
                st.json(resp)

                new_state = load_state()
                orders = new_state.get("orders", [])
                orders.append({
                    "time": pd.Timestamp.now().isoformat(),
                    "mode": "BINANCE_TESTNET",
                    "action": "SELL",
                    "symbol": order_symbol,
                    "quote_amount": float(quote_amount),
                    "response": resp,
                })
                save_state(wallet, trades, stats, params=params, orders=orders)

            except Exception as e:
                st.error(f"Error SELL: {e}")

    st.caption("Tip: recarga para ver balances actualizados. Orders quedan en la página Orders.")
    st.stop()


# =========================
# MODE: PAPER (FULL DASH)
# =========================

df = get_klines(symbol=symbol, interval=settings.INTERVAL, limit=limit)
df = add_ema(df, settings.EMA_FAST)
df = add_ema(df, settings.EMA_SLOW)
df = add_trend_filter(df)

df = add_breakout_signals(
    df,
    lookback=settings.LOOKBACK,
    vol_lookback=settings.VOL_LOOKBACK,
    volume_mult=settings.VOLUME_MULT,
    range_pct=settings.RANGE_PCT,
)

df_bt, trades, stats, wallet = run_paper_trading(
    df,
    initial_cash=settings.INITIAL_CASH,
    position_pct=position_pct,
    stop_loss_pct=sl_pct,
    take_profit_pct=tp_pct,
    fee_rate=fee_rate,
    allow_long=allow_long,
    allow_short=allow_short,
    conservative_intrabar=settings.CONSERVATIVE_INTRABAR,
)

existing = load_state()
orders = existing.get("orders", [])
save_state(wallet, trades, stats, params=params, orders=orders)

state_now = load_state()
st.sidebar.caption(f"state.json updated_at: {state_now.get('updated_at')}")

last = df_bt.iloc[-1]

col1, col2, col3, col4 = st.columns(4)
col1.metric("Trend", last["trend"])
col2.metric("Signal", last["signal"])
col3.metric("Position", last["position"])
col4.metric("Equity", f"{last['equity']:.2f}")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Closed Trades", int(stats["num_trades_closed"]))
c2.metric("Winrate", f"{stats['winrate']*100:.1f}%")
c3.metric("Total PnL", f"{stats['total_pnl']:.2f}")
c4.metric("Final Equity", f"{stats['final_equity']:.2f}")

st.subheader("Precio + EMAs + Trades")

fig = go.Figure()
fig.add_trace(go.Scatter(x=df_bt["open_time"], y=df_bt["close"], mode="lines", name="Close"))
fig.add_trace(go.Scatter(x=df_bt["open_time"], y=df_bt[f"ema{settings.EMA_FAST}"], mode="lines", name=f"EMA{settings.EMA_FAST}"))
fig.add_trace(go.Scatter(x=df_bt["open_time"], y=df_bt[f"ema{settings.EMA_SLOW}"], mode="lines", name=f"EMA{settings.EMA_SLOW}"))

if trades:
    tdf = pd.DataFrame(trades)
    opens = tdf[tdf["action"] == "OPEN"]
    closes = tdf[tdf["action"] == "CLOSE"]

    if not opens.empty:
        fig.add_trace(go.Scatter(
            x=pd.to_datetime(opens["time"]),
            y=opens["price"],
            mode="markers",
            name="OPEN",
            marker_symbol="triangle-up",
        ))

    if not closes.empty:
        fig.add_trace(go.Scatter(
            x=pd.to_datetime(closes["time"]),
            y=closes["price"],
            mode="markers",
            name="CLOSE",
            marker_symbol="x",
        ))

fig.update_layout(height=520, margin=dict(l=10, r=10, t=30, b=10))
st.plotly_chart(fig, use_container_width=True)

st.subheader("Trades")
if trades:
    st.dataframe(pd.DataFrame(trades), use_container_width=True)
else:
    st.info("Aún no hay trades cerrados/abiertos con los parámetros actuales.")

st.subheader("Wallet (Paper)")
w1, w2, w3, w4 = st.columns(4)
w1.metric("Cash", f"{wallet['cash']:.2f}")
w2.metric("Equity", f"{wallet['equity']:.2f}")
w3.metric("Position", wallet["position"])
w4.metric("Unrealized PnL", f"{wallet['unrealized_pnl']:.2f}")

st.subheader("Equity curve (Paper)")
eq_fig = go.Figure()
eq_fig.add_trace(go.Scatter(x=df_bt["open_time"], y=df_bt["equity"], mode="lines", name="Equity"))
eq_fig.update_layout(height=300, margin=dict(l=10, r=10, t=30, b=10))
st.plotly_chart(eq_fig, use_container_width=True)

st.caption("Siguiente paso: runner 24/7 + validaciones Binance (min notional/lot size) + LIVE con límites.")
