from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text

console = Console()

def render_status(last):
    """
    last: a pandas Series (df.iloc[-1]) with the columns we print
    """
    trend = last["trend"]
    signal = last["signal"]

    # Simple semantic coloring
    if trend == "BULL":
        trend_style = "bold green"
        trend_icon = "🟢"
    elif trend == "BEAR":
        trend_style = "bold red"
        trend_icon = "🔴"
    else:
        trend_style = "bold yellow"
        trend_icon = "🟡"

    if signal == "NO_SIGNAL":
        signal_style = "bold dim"
        signal_icon = "⏳"
    elif "LONG" in signal:
        signal_style = "bold green"
        signal_icon = "📈"
    else:
        signal_style = "bold red"
        signal_icon = "📉"

    summary = Table.grid(padding=(0, 2))
    summary.add_column(justify="left")
    summary.add_column(justify="right")

    summary.add_row("Market", f"{trend_icon} [{trend_style}]{trend}[/]")
    summary.add_row("Signal", f"{signal_icon} [{signal_style}]{signal}[/]")

    summary.add_row("Close", f"{float(last['close']):,.2f}")
    summary.add_row("EMA50", f"{float(last['ema50']):,.2f}")
    summary.add_row("EMA200", f"{float(last['ema200']):,.2f}")
    summary.add_row("EMA dist", f"{float(last['ema_distance'])*100:.2f}%")
    summary.add_row("Range width", f"{float(last['range_width'])*100:.2f}%")
    summary.add_row("Vol OK", "✅" if bool(last["vol_ok"]) else "❌")

    console.print(Panel(summary, title="Trading Bot Status", border_style="cyan"))


def render_last_rows(df, n=5):
    table = Table(title=f"Last {n} candles", show_lines=False, header_style="bold")
    cols = ["open_time", "close", "ema_distance", "trend", "range_width", "vol_ok", "signal"]
    for c in cols:
        table.add_column(c)

    tail = df.tail(n)
    for _, row in tail.iterrows():
        table.add_row(
            str(row["open_time"]),
            f"{float(row['close']):,.2f}",
            f"{float(row['ema_distance'])*100:.2f}%",
            str(row["trend"]),
            f"{float(row['range_width'])*100:.2f}%",
            "✅" if bool(row["vol_ok"]) else "❌",
            str(row["signal"]),
        )

    console.print(table)
