"""Causal feature engineering: returns, drawdowns, rolling stats, and technical indicators."""
from __future__ import annotations

import numpy as np
import pandas as pd


def compute_returns(prices: pd.DataFrame | pd.Series, log: bool = False) -> pd.DataFrame | pd.Series:
    """Compute simple or logarithmic returns without look-ahead."""
    if log:
        return np.log(prices / prices.shift(1)).dropna()
    return prices.pct_change().dropna()


def compute_drawdowns(returns: pd.DataFrame | pd.Series) -> tuple[pd.DataFrame | pd.Series, pd.Series | float]:
    """Compute drawdowns against a starting wealth index of 1.0 and maximum drawdown."""
    wealth = (1.0 + returns).cumprod()
    # Include initial capital as a peak. Without this anchor, an immediate first-period
    # loss would be incorrectly reported as zero drawdown.
    peak = wealth.cummax().clip(lower=1.0)
    dd = wealth / peak - 1.0
    if isinstance(dd, pd.DataFrame):
        return dd, dd.min()
    return dd, float(dd.min())


def compute_rolling_metrics(
    returns: pd.DataFrame,
    window: int = 60,
    periods_per_year: int = 252,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Compute causal rolling annualised return and volatility."""
    roll_ret = (1.0 + returns).rolling(window).apply(
        lambda x: float(np.prod(x) ** (periods_per_year / len(x)) - 1.0),
        raw=True,
    )
    roll_vol = returns.rolling(window).std() * np.sqrt(periods_per_year)
    return roll_ret, roll_vol


def compute_wilder_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Compute Wilder's RSI using causal exponential smoothing."""
    if period < 1:
        raise ValueError("RSI period must be a positive integer.")

    delta = close.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1.0 / period, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1.0 / period, adjust=False).mean()
    rs = gain / loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))

    # Handle degenerate windows explicitly: no losses means RSI=100, no gains
    # means RSI=0, and a completely flat series remains neutral at RSI=50.
    rsi = rsi.mask((loss == 0.0) & (gain > 0.0), 100.0)
    rsi = rsi.mask((gain == 0.0) & (loss > 0.0), 0.0)
    return rsi.fillna(50.0)


def compute_technical_indicators(
    close: pd.Series,
    volume: pd.Series | None = None,
    sma_fast: int = 20,
    sma_slow: int = 50,
    rsi_period: int = 14,
    macd_fast: int = 12,
    macd_slow: int = 26,
    macd_signal: int = 9,
    z_window: int = 20,
) -> pd.DataFrame:
    """
    Compute strictly causal technical indicators on Close and Volume series.
    Every value at timestamp `t` uses only observations `<= t`.
    """
    df = pd.DataFrame({"Close": close.astype(float)})
    df["Return"] = df["Close"].pct_change()
    df["SMA_fast"] = df["Close"].rolling(sma_fast).mean()
    df["SMA_slow"] = df["Close"].rolling(sma_slow).mean()
    df["SMA_12"] = df["Close"].rolling(12).mean()
    df["SMA_26"] = df["Close"].rolling(26).mean()

    ema_f = df["Close"].ewm(span=macd_fast, adjust=False).mean()
    ema_s = df["Close"].ewm(span=macd_slow, adjust=False).mean()
    df["MACD"] = ema_f - ema_s
    df["MACD_signal"] = df["MACD"].ewm(span=macd_signal, adjust=False).mean()
    df["MACD_hist"] = df["MACD"] - df["MACD_signal"]

    df["RSI"] = compute_wilder_rsi(df["Close"], period=rsi_period)

    df["Roll_Mean"] = df["Close"].rolling(z_window).mean()
    df["Roll_Std"] = df["Close"].rolling(z_window).std()
    df["Z_Score"] = (df["Close"] - df["Roll_Mean"]) / df["Roll_Std"].replace(0.0, np.nan)
    df["BB_Upper"] = df["Roll_Mean"] + 2.0 * df["Roll_Std"]
    df["BB_Lower"] = df["Roll_Mean"] - 2.0 * df["Roll_Std"]

    if volume is not None and not volume.empty:
        vol = volume.reindex(df.index).fillna(0.0).astype(float)
        df["Volume"] = vol
        df["Vol_MA20"] = vol.rolling(20).mean()
        df["Vol_Ratio"] = vol / df["Vol_MA20"].replace(0.0, np.nan)
        direction = np.sign(df["Close"].diff().fillna(0.0))
        df["OBV"] = (direction * vol).cumsum()
        df["OBV_MA20"] = df["OBV"].rolling(20).mean()
    else:
        df["Volume"] = np.nan
        df["Vol_MA20"] = np.nan
        df["Vol_Ratio"] = np.nan
        df["OBV"] = np.nan
        df["OBV_MA20"] = np.nan

    return df
