# analytics/pnl.py
from __future__ import annotations
from typing import Dict, Any, List
from collections import defaultdict

def _f(x, default=0.0) -> float:
    try:
        return float(x)
    except Exception:
        return default

def extract_trades_from_orders(orders: List[dict]) -> List[dict]:
    """
    Convierte tu orders log (state.json['orders']) en filas normalizadas:
    - symbol
    - side (BUY/SELL)
    - qty (executedQty)
    - quote (cummulativeQuoteQty)
    - avg_price (quote/qty)
    """
    rows = []
    for o in orders:
        resp = (o.get("response") or {})
        symbol = resp.get("symbol") or o.get("symbol")
        side = resp.get("side") or o.get("action")
        qty = _f(resp.get("executedQty"))
        quote = _f(resp.get("cummulativeQuoteQty"))  # USDT used/received

        if not symbol or side not in ("BUY", "SELL") or qty <= 0:
            continue

        avg_price = (quote / qty) if qty > 0 else 0.0

        rows.append({
            "time": o.get("time"),
            "mode": o.get("mode"),
            "symbol": symbol,
            "side": side,
            "qty": qty,
            "quote": quote,
            "avg_price": avg_price,
            "orderId": resp.get("orderId"),
            "status": resp.get("status"),
        })
    return rows

def compute_pnl_by_symbol(order_rows: List[dict], price_map: Dict[str, float]) -> Dict[str, Any]:
    """
    Devuelve un resumen por símbolo:
    - net_qty
    - net_cost_usdt (BUY quote - SELL quote)
    - avg_entry (si net_qty > 0)
    - mark_price
    - mark_value
    - unrealized_pnl
    """
    agg = defaultdict(lambda: {
        "buy_qty": 0.0, "buy_quote": 0.0,
        "sell_qty": 0.0, "sell_quote": 0.0,
    })

    for r in order_rows:
        sym = r["symbol"]
        side = r["side"]
        qty = _f(r["qty"])
        quote = _f(r["quote"])

        if side == "BUY":
            agg[sym]["buy_qty"] += qty
            agg[sym]["buy_quote"] += quote
        else:
            agg[sym]["sell_qty"] += qty
            agg[sym]["sell_quote"] += quote

    out = {}
    for sym, a in agg.items():
        buy_qty = a["buy_qty"]
        buy_quote = a["buy_quote"]
        sell_qty = a["sell_qty"]
        sell_quote = a["sell_quote"]

        net_qty = buy_qty - sell_qty
        net_cost = buy_quote - sell_quote  # USDT net invested

        mark_price = float(price_map.get(sym, 0.0))
        mark_value = net_qty * mark_price

        avg_entry = (net_cost / net_qty) if net_qty > 0 else 0.0
        unreal = (mark_value - net_cost) if net_qty != 0 else 0.0

        out[sym] = {
            "symbol": sym,
            "buy_qty": buy_qty,
            "buy_quote": buy_quote,
            "sell_qty": sell_qty,
            "sell_quote": sell_quote,
            "net_qty": net_qty,
            "net_cost_usdt": net_cost,
            "avg_entry": avg_entry,
            "mark_price": mark_price,
            "mark_value": mark_value,
            "unrealized_pnl": unreal,
        }

    return out
