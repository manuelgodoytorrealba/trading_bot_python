# execution/paper.py

from __future__ import annotations
import pandas as pd
import uuid

def _fee(notional: float, fee_rate: float) -> float:
    return abs(notional) * fee_rate

def run_paper_trading(
    df: pd.DataFrame,
    initial_cash: float = 1000.0,
    position_pct: float = 0.20,
    stop_loss_pct: float = 0.008,
    take_profit_pct: float = 0.012,
    fee_rate: float = 0.001,
    allow_long: bool = True,
    allow_short: bool = True,
    conservative_intrabar: bool = True,
) -> tuple[pd.DataFrame, list[dict],dict, dict]:
    """
    Paper trading sobre señales:
      - Abre LONG con BREAKOUT_LONG, abre SHORT con BREAKOUT_SHORT
      - Una sola posición a la vez (simple y robusto)
      - SL/TP por porcentaje fijo
      - PnL se realiza al cerrar; cash se actualiza; equity = cash + unrealized_pnl

    Requiere columnas:
      - open_time, open, high, low, close
      - signal  (NO_SIGNAL, BREAKOUT_LONG, BREAKOUT_SHORT)
    """

    df = df.copy().reset_index(drop=True)

    required = {"open_time", "open", "high", "low", "close", "signal"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    cash = float(initial_cash)

    position = None  # None | "LONG" | "SHORT"
    qty = 0.0
    current_trade_id = None
    entry_price = 0.0
    sl = None
    tp = None
    entry_time = None

    trades: list[dict] = []

    # tracking series
    df["position"] = "NONE"
    df["cash"] = float("nan")
    df["equity"] = float("nan")
    df["unrealized_pnl"] = 0.0

    def open_position(side: str, price: float, time):
        nonlocal cash, position, qty, entry_price, sl, tp, entry_time
        nonlocal current_trade_id

        # Notional fixed % of current cash
        notional = cash * position_pct
        if notional <= 0:
            return

        current_trade_id = str(uuid.uuid4())
        qty = notional / price
        entry_price = price
        position = side
        entry_time = time
        

        # fees on entry
        cash -= _fee(notional, fee_rate)

        if side == "LONG":
            sl = entry_price * (1 - stop_loss_pct)
            tp = entry_price * (1 + take_profit_pct)
        else:  # SHORT
            sl = entry_price * (1 + stop_loss_pct)
            tp = entry_price * (1 - take_profit_pct)

        trades.append({
            "time": str(time),
            "action": "OPEN",
            "side": side,
            "price": float(price),
            "qty": float(qty),
            "cash_after": float(cash),
            "pnl": 0.0,
            "reason": "SIGNAL",
            "trade_id": current_trade_id,

        })

    def close_position(price: float, time, reason: str):
        nonlocal cash, position, qty, entry_price, sl, tp, entry_time, current_trade_id



        if position is None:
            return

        # Realized PnL
        if position == "LONG":
            pnl = (price - entry_price) * qty
            notional_exit = price * qty
        else:  # SHORT
            pnl = (entry_price - price) * qty
            notional_exit = price * qty

        # fees on exit
        cash -= _fee(notional_exit, fee_rate)

        # apply PnL
        cash += pnl

        trades.append({
            "time": str(time),
            "action": "CLOSE",
            "side": position,
            "price": float(price),
            "qty": float(qty),
            "cash_after": float(cash),
            "pnl": float(pnl),
            "reason": reason,
            "entry_time": str(entry_time),
            "entry_price": float(entry_price),
            "trade_id": current_trade_id,

        })

        # reset
        position = None
        qty = 0.0
        entry_price = 0.0
        sl = None
        tp = None
        entry_time = None
        current_trade_id = None

    def unrealized(close_price: float) -> float:
        if position is None:
            return 0.0
        if position == "LONG":
            return (close_price - entry_price) * qty
        return (entry_price - close_price) * qty

    # main loop candle by candle
    for i, row in df.iterrows():
        time = row["open_time"]
        o, h, l, c = float(row["open"]), float(row["high"]), float(row["low"]), float(row["close"])
        signal = row["signal"]

        # 1) If we have an open position, check SL/TP intrabar
        if position is not None:
            hit_sl = False
            hit_tp = False

            if position == "LONG":
                hit_sl = l <= sl
                hit_tp = h >= tp
            else:  # SHORT
                hit_sl = h >= sl
                hit_tp = l <= tp

            if hit_sl and hit_tp:
                # Both hit same candle → ambiguous; choose conservative
                if conservative_intrabar:
                    close_position(sl, time, "STOP_LOSS (both_hit)")
                else:
                    close_position(tp, time, "TAKE_PROFIT (both_hit)")
            elif hit_sl:
                close_position(sl, time, "STOP_LOSS")
            elif hit_tp:
                close_position(tp, time, "TAKE_PROFIT")

        # 2) If no position, open on signal (at close price for simplicity)
        if position is None:
            if signal == "BREAKOUT_LONG" and allow_long:
                open_position("LONG", c, time)
            elif signal == "BREAKOUT_SHORT" and allow_short:
                open_position("SHORT", c, time)

        # 3) Update tracking columns
        df.at[i, "position"] = position if position else "NONE"
        df.at[i, "cash"] = cash
        u = unrealized(c)
        df.at[i, "unrealized_pnl"] = u
        df.at[i, "equity"] = cash + u

    # Stats
    closes = [t for t in trades if t["action"] == "CLOSE"]
    wins = [t for t in closes if t["pnl"] > 0]
    losses = [t for t in closes if t["pnl"] <= 0]

    stats = {
        "initial_cash": initial_cash,
        "final_cash": float(df["cash"].iloc[-1]) if len(df) else initial_cash,
        "final_equity": float(df["equity"].iloc[-1]) if len(df) else initial_cash,
        "num_trades_closed": len(closes),
        "winrate": (len(wins) / len(closes)) if closes else 0.0,
        "total_pnl": sum(t["pnl"] for t in closes),
        "avg_pnl": (sum(t["pnl"] for t in closes) / len(closes)) if closes else 0.0,
    }


    wallet = {
    "cash": float(df["cash"].iloc[-1]),
    "equity": float(df["equity"].iloc[-1]),
    "position": df["position"].iloc[-1],
    "unrealized_pnl": float(df["unrealized_pnl"].iloc[-1]),
    }

    return df, trades, stats, wallet
