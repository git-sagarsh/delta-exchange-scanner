"""Indicators read off a candle frame.

Every function takes a frame with open/high/low/close/volume columns, oldest row first.
When there are too few candles to say anything they return a neutral value (0, or 0.5
for the two that live on a 0..1 scale) rather than raising.

Pattern detectors return a direction: +1 bullish, -1 bearish, 0 nothing.
"""
import numpy as np
import pandas as pd

from delta_scanner import config

_HURST_WINDOW = 150
_HURST_LAGS = (10, 20, 40, 80)


def _rescaled_range(returns: np.ndarray) -> float:
    spread = np.std(returns)
    if spread == 0:
        return 0.0
    walk = np.cumsum(returns - np.mean(returns))
    return (walk.max() - walk.min()) / spread


def hurst(close: pd.Series) -> float:
    """Hurst exponent by rescaled range over the last 150 closes, clamped to 0..1.

    Above 0.5 the series has been trending, below it mean-reverting. Returns 0.5 when
    there is too little data or no movement to measure.
    """
    prices = close.dropna().to_numpy(dtype=float)[-_HURST_WINDOW:]
    if len(prices) < 30 or np.std(prices) < 1e-6 or (prices <= 0).any():
        return 0.5

    returns = np.diff(np.log(prices))
    points = []
    for lag in _HURST_LAGS:
        if lag >= len(returns):
            break
        chunks = [returns[i:i + lag] for i in range(0, len(returns) - lag + 1, lag)]
        rs = np.mean([_rescaled_range(chunk) for chunk in chunks])
        if rs > 0:
            points.append((lag, rs))
    if len(points) < 2:
        return 0.5

    lags = [lag for lag, _ in points]
    ranges = [rs for _, rs in points]
    slope = np.polyfit(np.log(lags), np.log(ranges), 1)[0]
    return round(max(0.0, min(1.0, float(slope))), 3)


def z_score(df: pd.DataFrame, period: int = 20) -> float:
    """Distance of the last close from its rolling mean, in standard deviations."""
    if len(df) < period:
        return 0.0
    close = df["close"]
    mean = close.rolling(period).mean().iloc[-1]
    std = close.rolling(period).std().iloc[-1]
    return float((close.iloc[-1] - mean) / std) if std > 0 else 0.0


def _true_range(df: pd.DataFrame) -> pd.Series:
    prev_close = df["close"].shift()
    ranges = [df["high"] - df["low"], (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()]
    return pd.concat(ranges, axis=1).max(axis=1)


def atr(df: pd.DataFrame, period: int = 14) -> float:
    """Average true range: a plain mean of the last `period` true ranges."""
    if len(df) < period + 1:
        return 0.0
    value = float(_true_range(df).rolling(period).mean().iloc[-1])
    return value if np.isfinite(value) else 0.0


def adx(df: pd.DataFrame, period: int = 14) -> float:
    """Wilder's ADX. Above roughly 25 the move has direction; below it the market is chopping."""
    if len(df) < period + 5:
        return 0.0

    up = df["high"].diff()
    down = df["low"].shift() - df["low"]
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=df.index)

    # Wilder's smoothing is an EMA with alpha = 1 / period.
    def smooth(series):
        return series.ewm(alpha=1 / period, adjust=False).mean()

    tr = smooth(_true_range(df))
    plus_di = 100 * (smooth(plus_dm) / (tr + 1e-9))
    minus_di = 100 * (smooth(minus_dm) / (tr + 1e-9))
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di + 1e-9)
    value = float(smooth(dx).iloc[-1])
    return value if np.isfinite(value) else 0.0


def candle_pressure(df: pd.DataFrame) -> float:
    """Where the last candle closed inside its own range: 1.0 at the high, 0.0 at the low."""
    if df.empty:
        return 0.5
    last = df.iloc[-1]
    span = last["high"] - last["low"]
    if not span > 0:
        return 0.5
    return float((last["close"] - last["low"]) / span)


def open_drive(df: pd.DataFrame) -> int:
    """Last candle opened on its low (+1) or on its high (-1), within 0.05% of price."""
    if df.empty:
        return 0
    last = df.iloc[-1]
    tolerance = last["open"] * 0.0005
    if abs(last["open"] - last["low"]) <= tolerance:
        return 1
    if abs(last["open"] - last["high"]) <= tolerance:
        return -1
    return 0


def vwap_distance_pct(df: pd.DataFrame) -> float:
    """Percent distance of the last close from the volume-weighted price of the whole frame.

    This is anchored to the start of the frame, not to the session open, so on 100 hourly
    candles it is roughly a four-day VWAP.
    """
    volume = df["volume"]
    if df.empty or volume.sum() == 0:
        return 0.0
    typical = (df["high"] + df["low"] + df["close"]) / 3
    vwap = (typical * volume).cumsum().iloc[-1] / volume.cumsum().iloc[-1]
    return float((df["close"].iloc[-1] - vwap) / vwap * 100)


def fair_value_gap(df: pd.DataFrame) -> int:
    """Gap left by the last three candles.

    Bullish when the newest low clears the high from two candles back, bearish when the
    newest high sits under that candle's low. Gaps under FVG_MIN_GAP_PCT don't count.
    """
    if len(df) < 5:
        return 0
    first, last = df.iloc[-3], df.iloc[-1]
    if last["low"] > first["high"]:
        gap = (last["low"] - first["high"]) / first["high"] * 100
        if gap >= config.FVG_MIN_GAP_PCT:
            return 1
    if last["high"] < first["low"]:
        gap = (first["low"] - last["high"]) / first["low"] * 100
        if gap >= config.FVG_MIN_GAP_PCT:
            return -1
    return 0


def liquidity_sweep(df: pd.DataFrame) -> int:
    """Stop run on the last candle.

    Bullish: it traded under the lowest low of the nine candles before it, closed green,
    and the lower wick is longer than the body. Bearish is the mirror image.
    """
    if len(df) < 10:
        return 0
    last = df.iloc[-1]
    body = abs(last["close"] - last["open"])
    prior = df.iloc[-10:-1]

    if last["low"] < prior["low"].min() and last["close"] > last["open"]:
        if last["open"] - last["low"] > body:
            return 1
    if last["high"] > prior["high"].max() and last["close"] < last["open"]:
        if last["high"] - last["open"] > body:
            return -1
    return 0
