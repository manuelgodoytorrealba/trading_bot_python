from data.market_data import get_klines
from features.indicators import add_ema, add_trend_filter
from strategies.breakout import add_breakout_signals
from ui.console import render_status, render_last_rows

from execution.paper import run_paper_trading
from config import settings


def build_pipeline():
    """
    Construye el DataFrame con señales.
    Devuelve df listo para trading (paper o real).
    """
    df = get_klines(
        symbol=settings.SYMBOL,
        interval=settings.INTERVAL,
        limit=settings.LIMIT,
    )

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

    return df


if __name__ == "__main__":

    # 1) Pipeline (datos → señales)
    df = build_pipeline()

    # 2) Paper trading
    df_bt, trades, stats = run_paper_trading(
        df,
        initial_cash=settings.INITIAL_CASH,
        position_pct=settings.POSITION_PCT,
        stop_loss_pct=settings.STOP_LOSS_PCT,
        take_profit_pct=settings.TAKE_PROFIT_PCT,
        fee_rate=settings.FEE_RATE,
        allow_long=settings.ALLOW_LONG,
        allow_short=settings.ALLOW_SHORT,
        conservative_intrabar=settings.CONSERVATIVE_INTRABAR,
    )

    # 3) Consola (estado actual)
    last = df_bt.iloc[-1]
    render_status(last)
    render_last_rows(df_bt, n=8)

    # 4) Resumen rápido del paper trading
    print("\n--- PAPER TRADING SUMMARY ---")
    print(f"Initial cash : {stats['initial_cash']:.2f}")
    print(f"Final equity : {stats['final_equity']:.2f}")
    print(f"Closed trades: {stats['num_trades_closed']}")
    print(f"Winrate      : {stats['winrate']*100:.1f}%")
    print(f"Total PnL    : {stats['total_pnl']:.2f}")
