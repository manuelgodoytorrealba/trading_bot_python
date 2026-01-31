# analytics/fifo_pnl.py
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Any, List, Tuple
from collections import defaultdict

def _f(x, default=0.0) -> float:
    try:
        return float(x)
    except Exception:
        return default

@dataclass
class Lot:
    qty: float
    cost_usdt: float  # coste total del lote (incluye slippage, etc.)
    avg: float        # cost_usdt / qty
    time: str | None = None
    order_id: str | None = None

def normalize_orders(orders: List[dict]) -> List[dict]:
    """
    Convierte tu state['orders'] a filas normalizadas FIFO-friendly.
    Requiere en response: symbol, side, executedQty, cummulativeQuoteQty.
    """
    rows = []
    for o in orders:
        resp = (o.get("response") or {})
        side = resp.get("side") or o.get("action")
        symbol = resp.get("symbol") or o.get("symbol")
        status = resp.get("status")

        # Usamos ejecutado real
        qty = _f(resp.get("executedQty"))
        quote = _f(resp.get("cummulativeQuoteQty"))  # USDT total gastado/recibido

        if not symbol or side not in ("BUY", "SELL"):
            continue
        if status and status != "FILLED":
            # hoy solo contamos filled; si quieres, mañana soportamos partials
            continue
        if qty <= 0 or quote <= 0:
            continue

        rows.append({
            "time": o.get("time"),
            "mode": o.get("mode"),
            "symbol": symbol,
            "side": side,
            "qty": qty,
            "quote": quote,
            "avg_price": quote / qty if qty else 0.0,
            "orderId": resp.get("orderId"),
        })

    # FIFO = orden cronológico
    rows.sort(key=lambda r: (r.get("time") or ""))
    return rows

def fifo_pnl_for_symbol(rows: List[dict], symbol: str) -> Dict[str, Any]:
    """
    FIFO por símbolo.
    - BUY: añade lot
    - SELL: consume lots (FIFO) y calcula realized PnL
    """
    lots: List[Lot] = []
    realized_pnl = 0.0
    realized_quote = 0.0  # USDT recibido por ventas
    realized_cost = 0.0   # USDT coste de lo vendido

    buys_qty = 0.0
    buys_quote = 0.0
    sells_qty = 0.0
    sells_quote = 0.0

    for r in rows:
        if r["symbol"] != symbol:
            continue

        qty = float(r["qty"])
        quote = float(r["quote"])
        avg = float(r["avg_price"])

        if r["side"] == "BUY":
            buys_qty += qty
            buys_quote += quote
            lots.append(Lot(qty=qty, cost_usdt=quote, avg=avg, time=r.get("time"), order_id=str(r.get("orderId"))))
        else:  # SELL
            sells_qty += qty
            sells_quote += quote

            remaining = qty
            sell_avg = avg

            # consume FIFO lots
            while remaining > 0 and lots:
                lot = lots[0]
                take = min(lot.qty, remaining)

                # coste FIFO del tramo vendido
                cost_part = lot.avg * take
                # proceeds de ese tramo (precio venta * take)
                proceeds_part = sell_avg * take

                realized_cost += cost_part
                realized_quote += proceeds_part
                realized_pnl += (proceeds_part - cost_part)

                lot.qty -= take
                lot.cost_usdt = lot.avg * lot.qty  # actualizar coste restante
                remaining -= take

                if lot.qty <= 1e-15:
                    lots.pop(0)

            # si vendes más de lo que tienes, lo dejamos “over-sell” (mañana lo bloqueamos)
            # aquí simplemente ignora el extra (remaining) para no romper.
            # si quieres, podemos reportarlo como warning.

    open_qty = sum(l.qty for l in lots)
    open_cost = sum(l.cost_usdt for l in lots)
    open_avg = (open_cost / open_qty) if open_qty > 0 else 0.0

    return {
        "symbol": symbol,
        "buys_qty": buys_qty,
        "buys_quote": buys_quote,
        "sells_qty": sells_qty,
        "sells_quote": sells_quote,
        "open_qty": open_qty,
        "open_cost_usdt": open_cost,
        "open_avg": open_avg,
        "realized_pnl": realized_pnl,
        "realized_proceeds_usdt": realized_quote,
        "realized_cost_usdt": realized_cost,
        "lots_open": [{"qty": l.qty, "avg": l.avg, "cost_usdt": l.cost_usdt, "time": l.time} for l in lots],
    }

def fifo_pnl_all(orders: List[dict], price_map: Dict[str, float]) -> Tuple[List[dict], Dict[str, float]]:
    """
    Devuelve:
      - lista de filas por símbolo con realized + unrealized
      - totals globales
    """
    rows = normalize_orders(orders)
    symbols = sorted(set(r["symbol"] for r in rows))

    out = []
    totals = {
        "realized_pnl": 0.0,
        "unrealized_pnl": 0.0,
        "open_cost_usdt": 0.0,
        "open_value_usdt": 0.0,
    }

    for sym in symbols:
        s = fifo_pnl_for_symbol(rows, sym)

        mark = float(price_map.get(sym, 0.0))
        open_value = s["open_qty"] * mark
        unreal = open_value - s["open_cost_usdt"] if s["open_qty"] != 0 else 0.0

        s["mark_price"] = mark
        s["open_value_usdt"] = open_value
        s["unrealized_pnl"] = unreal
        s["total_pnl"] = s["realized_pnl"] + s["unrealized_pnl"]

        totals["realized_pnl"] += s["realized_pnl"]
        totals["unrealized_pnl"] += s["unrealized_pnl"]
        totals["open_cost_usdt"] += s["open_cost_usdt"]
        totals["open_value_usdt"] += open_value

        out.append(s)

    return out, totals
