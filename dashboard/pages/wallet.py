import os, sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

import streamlit as st
import pandas as pd
import plotly.express as px

from storage.state import load_state
from analytics.fifo_pnl import fifo_pnl_all

st.set_page_config(page_title="Wallet", layout="wide")
st.title("💳 Wallet")

state = load_state()
wallet = state.get("wallet", {})
orders = state.get("orders", [])

if not wallet:
    st.warning("No hay wallet persistida todavía. Ejecuta el dashboard principal para generar estado.")
    st.stop()

mode = wallet.get("mode", "PAPER")
st.caption(f"Modo actual: {mode}")
st.divider()

# =========================
# PAPER WALLET
# =========================
if mode == "PAPER" or ("cash" in wallet and "equity" in wallet):
    w1, w2, w3, w4 = st.columns(4)
    w1.metric("Cash", f"{wallet.get('cash', 0.0):.2f}")
    w2.metric("Equity", f"{wallet.get('equity', 0.0):.2f}")
    w3.metric("Position", wallet.get("position", "NONE"))
    w4.metric("Unrealized PnL", f"{wallet.get('unrealized_pnl', 0.0):.2f}")

    st.subheader("Últimos trades (paper)")
    trades = state.get("trades", [])
    if trades:
        st.dataframe(pd.DataFrame(trades).tail(50), use_container_width=True)
    else:
        st.info("Todavía no hay trades guardados.")
    st.stop()

# =========================
# BINANCE WALLET
# =========================
valuation = wallet.get("valuation", {})
rows = valuation.get("rows", [])
unpriced = valuation.get("unpriced", [])
total_usdt = float(valuation.get("total_usdt", 0.0))

rows_df = pd.DataFrame(rows)
unpriced_df = pd.DataFrame(unpriced)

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

st.subheader("📌 Holdings valuados")
if not rows_df.empty:
    st.dataframe(
        rows_df[["asset","total","value_usdt","weight_pct","route"]].sort_values("value_usdt", ascending=False),
        use_container_width=True
    )

    st.subheader("🍩 Distribución del portfolio")
    pie_df = rows_df.copy()
    pie_df = pie_df[pie_df["value_usdt"] > 0]
    fig_pie = px.pie(pie_df, values="value_usdt", names="asset")
    st.plotly_chart(fig_pie, use_container_width=True)
else:
    st.warning("No hay holdings valuados aún. Entra al dashboard principal en modo Binance para refrescar.")

if not unpriced_df.empty:
    st.subheader("⚠️ Assets sin ruta de precio")
    st.dataframe(unpriced_df.head(50), use_container_width=True)

# =========================
# FIFO PnL en la página Wallet
# =========================
st.divider()
st.subheader("📈 PnL FIFO (Realized + Unrealized)")

# En wallet.py NO tenemos price_map live.
# Usamos mark_price aproximado desde valuation:
# mark_price(ASSETUSDT) ≈ value_usdt / total
price_map = {}
if not rows_df.empty:
    for _, r in rows_df.iterrows():
        asset = str(r.get("asset"))
        qty = float(r.get("total", 0.0) or 0.0)
        val = float(r.get("value_usdt", 0.0) or 0.0)
        if qty > 0 and val > 0:
            price_map[f"{asset}USDT"] = val / qty

fifo_rows, totals = fifo_pnl_all(orders, price_map)

if not fifo_rows:
    st.info("No hay órdenes suficientes (FILLED) para calcular FIFO aquí.")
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
