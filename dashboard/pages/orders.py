import os, sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

import streamlit as st
import pandas as pd
from storage.state import load_state

st.set_page_config(page_title="Orders", layout="wide")
st.title("🧾 Orders Log")

state = load_state()
orders = state.get("orders", [])

if not orders:
    st.info("Aún no hay órdenes guardadas.")
    st.stop()

# Vista tabular rápida
rows = []
for o in orders:
    r = {
        "time": o.get("time"),
        "mode": o.get("mode"),
        "action": o.get("action"),
        "symbol": o.get("symbol"),
        "quote_amount": o.get("quote_amount"),
    }
    resp = o.get("response", {})
    r["status"] = resp.get("status")
    r["orderId"] = resp.get("orderId")
    r["executedQty"] = resp.get("executedQty")
    r["cummulativeQuoteQty"] = resp.get("cummulativeQuoteQty")
    rows.append(r)

df = pd.DataFrame(rows)
st.dataframe(df.sort_values("time", ascending=False), use_container_width=True)

st.divider()
st.subheader("Raw JSON (última orden)")
st.json(orders[-1])
