import pandas as pd

def add_breakout_signals(
    df: pd.DataFrame,
    lookback: int = 20,
    vol_lookback: int = 20,
    volume_mult: float = 1.5,
    range_pct: float = 0.008,  # 0.8% rango máximo para considerar "consolidación"
) -> pd.DataFrame:
    """
    Detecta consolidación + ruptura con volumen.
    - Consolidación: (max_high - min_low) / close <= range_pct en los últimos lookback
    - Breakout LONG: close rompe por encima del max_high del rango y volumen alto
    - Breakout SHORT: close rompe por debajo del min_low del rango y volumen alto

    Requiere columnas: high, low, close, volume, trend
    """
    df = df.copy()

    # rolling range
    df["range_high"] = df["high"].rolling(lookback).max().shift(1)
    df["range_low"]  = df["low"].rolling(lookback).min().shift(1)


    df["range_width"] = (df["range_high"] - df["range_low"]) / df["close"]

    # rolling volume mean
    df["vol_ma"] = df["volume"].rolling(vol_lookback).mean()
    df["vol_ok"] = df["volume"] >= (df["vol_ma"] * volume_mult)

    df["signal"] = "NO_SIGNAL"

    # Consolidation condition
    in_consolidation = df["range_width"] <= range_pct

    # Breakouts (solo si no es RANGE)
    long_break = (
        in_consolidation &
        (df["close"] > df["range_high"]) &
        df["vol_ok"] &
        (df["trend"] != "RANGE")
    )

    short_break = (
        in_consolidation &
        (df["close"] < df["range_low"]) &
        df["vol_ok"] &
        (df["trend"] != "RANGE")
    )

    df.loc[long_break, "signal"] = "BREAKOUT_LONG"
    df.loc[short_break, "signal"] = "BREAKOUT_SHORT"

    return df
