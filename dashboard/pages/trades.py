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

# Normaliza columnas por si faltan en OPEN
for col in ["entry_time", "entry_price", "pnl", "reason"]:
    if col not in tdf.columns:
        tdf[col] = None

# --- 1) Closed trades ---
closed = tdf[tdf["action"] == "CLOSE"].copy()
if not closed.empty:
    closed["pnl"] = pd.to_numeric(closed["pnl"], errors="coerce").fillna(0.0)

winners = closed[closed["pnl"] > 0].copy()
losers = closed[closed["pnl"] <= 0].copy()

# --- 2) Open trades (OPEN sin CLOSE) ---
# Regla simple: cualquier OPEN cuyo time no aparezca como entry_time en un CLOSE
opens = tdf[tdf["action"] == "OPEN"].copy()

if not opens.empty:
    # En tus CLOSE guardas entry_time y entry_price
    closed_entry_times = set(closed["entry_time"].dropna().astype(str).tolist()) if not closed.empty else set()
    opens["time"] = opens["time"].astype(str)
    open_positions = opens[~opens["time"].isin(closed_entry_times)].copy()
else:
    open_positions = pd.DataFrame()

# Ordena por fecha (si existen)
def _sort_by_time(df):
    if df.empty or "time" not in df.columns:
        return df
    try:
        return df.assign(_t=pd.to_datetime(df["time"], errors="coerce")).sort_values("_t").drop(columns=["_t"])
    except Exception:
        return df

winners = _sort_by_time(winners)
losers = _sort_by_time(losers)
open_positions = _sort_by_time(open_positions)

# UI: Tabs
tab_open, tab_win, tab_loss = st.tabs([
    f"🟡 Abiertas ({len(open_positions)})",
    f"🟢 Ganadas ({len(winners)})",
    f"🔴 Perdidas ({len(losers)})",
])

with tab_open:
    st.subheader("Posiciones abiertas")
    if open_positions.empty:
        st.info("No hay posiciones abiertas ahora mismo.")
    else:
        cols = ["time", "side", "price", "qty", "cash_after", "reason"]
        cols = [c for c in cols if c in open_positions.columns]
        st.dataframe(open_positions[cols], use_container_width=True)

with tab_win:
    st.subheader("Trades cerradas (ganancia)")
    if winners.empty:
        st.info("No hay trades ganadoras.")
    else:
        cols = ["time", "side", "entry_time", "entry_price", "price", "qty", "pnl", "reason", "cash_after"]
        cols = [c for c in cols if c in winners.columns]
        st.dataframe(winners[cols], use_container_width=True)

with tab_loss:
    st.subheader("Trades cerradas (pérdida)")
    if losers.empty:
        st.info("No hay trades perdedoras.")
    else:
        cols = ["time", "side", "entry_time", "entry_price", "price", "qty", "pnl", "reason", "cash_after"]
        cols = [c for c in cols if c in losers.columns]
        st.dataframe(losers[cols], use_container_width=True)

# Resumen abajo
st.divider()
st.caption(f"Última actualización del estado: {state.get('updated_at')}")
