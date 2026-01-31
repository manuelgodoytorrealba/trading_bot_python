import pandas as pd

# =========================
# EMA INDICATORS
# =========================

def add_ema(df: pd.DataFrame, span: int, price_col: str = "close") -> pd.DataFrame:
    """
    Adds an EMA column to the dataframe.
    Example: span=50 -> ema50
    """
    df = df.copy()
    df[f"ema{span}"] = df[price_col].ewm(span=span, adjust=False).mean()
    return df


# =========================
# TREND FILTER
# =========================

def add_trend_filter(df: pd.DataFrame) -> pd.DataFrame:
    """
    Adds:
      - ema_distance: normalized distance between EMA50 and EMA200
      - trend:
          BULL  -> strong uptrend, operable
          BEAR  -> strong downtrend, operable
          RANGE -> no-trade zone
    """

    df = df.copy()

    # Safety check
    if "ema50" not in df.columns or "ema200" not in df.columns:
        raise ValueError("Missing ema50/ema200. Run add_ema(df, 50) and add_ema(df, 200) first.")

    # Normalized distance between EMAs
    df["ema_distance"] = (df["ema50"] - df["ema200"]).abs() / df["close"]

    # Thresholds (tuned for 1H BTC)
    MIN_TREND_DISTANCE = 0.003  # 0.30%

    bull = (
        (df["ema50"] > df["ema200"]) &
        (df["close"] > df["ema50"]) &
        (df["ema_distance"] >= MIN_TREND_DISTANCE)
    )

    bear = (
        (df["ema50"] < df["ema200"]) &
        (df["close"] < df["ema50"]) &
        (df["ema_distance"] >= MIN_TREND_DISTANCE)
    )

    df["trend"] = "RANGE"
    df.loc[bull, "trend"] = "BULL"
    df.loc[bear, "trend"] = "BEAR"

    return df
