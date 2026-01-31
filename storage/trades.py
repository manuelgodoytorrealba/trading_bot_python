import os, sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

import streamlit as st
import pandas as pd
from storage.state import load_state

st.set_page_config(page_title="Trades", layout="wide")
st.title("📒 Trades")

state = load_state()
trades = state.get("trades", [])

if not trades:
    st.info("No hay trades guardados todavía.")
    st.stop()

tdf = pd.DataFrame(trades)

# Asegurar columnas
for col in ["trade_id", "time", "action", "side", "price", "qty", "pnl", "reason", "cash_after", "entry_time", "entry_price"]:
    if col not in tdf.columns:
        tdf[col] = None

opens = tdf[tdf["action"] == "OPEN"].copy()
closes = tdf[tdf["action"] == "CLOSE"].copy()

closes["pnl"] = pd.to_numeric(closes["pnl"], errors="coerce").fillna(0.0)

winners = closes[closes["pnl"] > 0].copy()
losers = closes[closes["pnl"] <= 0].copy()

open_ids = set(opens["trade_id"].dropna().astype(str))
close_ids = set(closes["trade_id"].dropna().astype(str))
still_open_ids = open_ids - close_ids

open_positions = opens[opens["trade_id"].astype(str).isin(still_open_ids)].copy()

def sort_time(df):
    if df.empty:
        return df
    df["_t"] = pd.to_datetime(df["time"], errors="coerce")
    return df.sort_values("_t").drop(columns=["_t"])

open_positions = sort_time(open_positions)
winners = sort_time(winners)
losers = sort_time(losers)

tab_open, tab_win, tab_loss = st.tabs([
    f"🟡 Abiertas ({len(open_positions)})",
    f"🟢 Ganadas ({len(winners)})",
    f"🔴 Perdidas ({len(losers)})",
])

with tab_open:
    st.subheader("Posiciones abiertas")
    if open_positions.empty:
        st.info("No hay posiciones abiertas.")
    else:
        cols = ["trade_id", "time", "side", "price", "qty", "cash_after", "reason"]
        st.dataframe(open_positions[cols], use_container_width=True)

with tab_win:
    st.subheader("Trades ganadoras (cerradas)")
    if winners.empty:
        st.info("No hay trades ganadoras.")
    else:
        cols = ["trade_id", "time", "side", "entry_time", "entry_price", "price", "qty", "pnl", "reason", "cash_after"]
        st.dataframe(winners[cols], use_container_width=True)

with tab_loss:
    st.subheader("Trades perdedoras (cerradas)")
    if losers.empty:
        st.info("No hay trades perdedoras.")
    else:
        cols = ["trade_id", "time", "side", "entry_time", "entry_price", "price", "qty", "pnl", "reason", "cash_after"]
        st.dataframe(losers[cols], use_container_width=True)

st.divider()
st.caption(f"Última actualización: {state.get('updated_at')}")
