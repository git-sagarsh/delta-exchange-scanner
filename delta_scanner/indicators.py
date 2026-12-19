"""
Institutional Technical Indicators
Integrates: Robust Math (ADX/Hurst), Institutional Footprints (FVG/Sweeps), and Volatility Metrics.
"""
import pandas as pd
import numpy as np
from typing import Dict, Optional, Tuple, List
from delta_scanner.config import (
    IndicatorPeriods, VWAP_THRESHOLDS,
    CRASH_THRESHOLDS, ValidationRules
)
from delta_scanner.schemas import HurstResult


# =============================================================================
# ROBUST BASIC INDICATORS (Math Stabilized)
# =============================================================================

def calculate_hurst(series: pd.Series) -> HurstResult:
    """
    Revised Hurst Exponent (R/S Analysis approach)
    """
    series = series.dropna()
    if len(series) < 30:
        return HurstResult(value=0.5, regime="INSUFFICIENT_DATA")

    window_size = min(len(series), 150)
    data = series.iloc[-window_size:].values

    try:
        if np.std(data) < 1e-6:
            return HurstResult(value=0.5, regime="STAGNANT")

        returns = np.diff(np.log(data))
        if len(returns) < 20:
            return HurstResult(value=0.5, regime="LOW_VOL")

        def get_rs(array):
            mean_adj = array - np.mean(array)
            cum_dev = np.cumsum(mean_adj)
            r = np.max(cum_dev) - np.min(cum_dev)
            s = np.std(array)
            return r / s if s != 0 else 0

        lags = [10, 20, 40, 80]
        lags = [l for l in lags if l < len(returns)]
        rs_values = []
        for lag in lags:
            val = np.mean([get_rs(returns[i:i + lag]) for i in range(0, len(returns) - lag + 1, lag)])
            if val > 0:
                rs_values.append(val)

        if len(rs_values) < 2:
            return HurstResult(value=0.5, regime="INS_VARIANCE")

        H = np.polyfit(np.log(lags[:len(rs_values)]), np.log(rs_values), 1)[0]
        return HurstResult(value=H, regime=HurstResult.get_regime(H))

    except Exception:
        return HurstResult(value=0.5, regime="MATH_ERROR")


def calculate_z_score(df: pd.DataFrame, period: int = 20) -> float:
    if len(df) < period: return 0.0
    try:
        close = df['close']
        mean = close.rolling(period).mean().iloc[-1]
        std = close.rolling(period).std().iloc[-1]
        return (close.iloc[-1] - mean) / std if std > 0 else 0.0
    except Exception:
        return 0.0


def calculate_atr(df: pd.DataFrame, period: int = 14) -> float:
    if len(df) < period + 1: return 0.0
    try:
        high = df['high']
        low = df['low']
        close = df['close']
        tr1 = high - low
        tr2 = (high - close.shift()).abs()
        tr3 = (low - close.shift()).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
        atr = tr.rolling(period).mean().iloc[-1]
        return float(atr)
    except Exception:
        return 0.0


def calculate_candle_pressure(df: pd.DataFrame) -> float:
    """
    Returns Candle Pressure (0.0 to 1.0)
    1.0 = Close is at High (Bullish)
    0.0 = Close is at Low (Bearish)
    """
    if df.empty: return 0.5
    try:
        row = df.iloc[-1]
        high, low, close = row['high'], row['low'], row['close']
        rng = high - low
        if rng == 0: return 0.5
        return (close - low) / rng
    except:
        return 0.5


def calculate_adx(df: pd.DataFrame, period: int = 14) -> float:
    """
    Wilder's ADX Implementation (EWM) to fix A:0 issue.
    """
    if len(df) < period + 5: return 0.0
    try:
        high = df['high']
        low = df['low']
        close = df['close']

        # 1. TR and DM
        tr1 = high - low
        tr2 = (high - close.shift()).abs()
        tr3 = (low - close.shift()).abs()
        tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

        up = high.diff()
        down = low.shift() - low

        plus_dm = np.where((up > down) & (up > 0), up, 0.0)
        minus_dm = np.where((down > up) & (down > 0), down, 0.0)

        plus_dm = pd.Series(plus_dm, index=df.index)
        minus_dm = pd.Series(minus_dm, index=df.index)

        # 2. Smooth using Wilder's Method (alpha = 1/period)
        tr_smooth = tr.ewm(alpha=1 / period, adjust=False).mean()
        plus_smooth = plus_dm.ewm(alpha=1 / period, adjust=False).mean()
        minus_smooth = minus_dm.ewm(alpha=1 / period, adjust=False).mean()

        # 3. DI+ and DI- (Add epsilon to avoid div by zero)
        plus_di = 100 * (plus_smooth / (tr_smooth + 1e-9))
        minus_di = 100 * (minus_smooth / (tr_smooth + 1e-9))

        # 4. DX and ADX
        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di + 1e-9)
        adx = dx.ewm(alpha=1 / period, adjust=False).mean().iloc[-1]

        return float(adx)
    except Exception:
        return 0.0


# =============================================================================
# INSTITUTIONAL FOOTPRINT LOGIC
# =============================================================================

def check_ohl_drive(candle: pd.Series) -> str:
    """
    Checks for Open=High or Open=Low (Institutional Aggression).
    """
    try:
        # Tolerance: 0.05% of price
        threshold = candle['open'] * 0.0005
        if abs(candle['open'] - candle['low']) <= threshold:
            return "BULLISH_DRIVE"
        elif abs(candle['open'] - candle['high']) <= threshold:
            return "BEARISH_DRIVE"
        return "NONE"
    except:
        return "NONE"


def calculate_relative_volume(df: pd.DataFrame, projection: float = 1.0) -> float:
    """
    Calculates RVol (Relative Volume) compared to 20-period average.
    """
    if df.empty or 'volume' not in df.columns:
        return 0.0
    try:
        current_vol = float(df['volume'].iloc[-1])
        if current_vol <= 0: return 0.0

        projected_vol = current_vol * projection
        avg_vol = df['volume'].rolling(IndicatorPeriods.VOLUME_AVG).mean().iloc[-1]

        return projected_vol / avg_vol if avg_vol > 0 else 0.0
    except Exception:
        return 0.0


def detect_volume_climax(df: pd.DataFrame) -> Dict:
    """
    Identifies Exhaustion Volume (Buying/Selling Climax).
    """
    try:
        if len(df) < 20: return {'is_climax': False, 'type': 'NONE', 'intensity': 0}

        current = df.iloc[-1]
        avg_vol = df['volume'].rolling(IndicatorPeriods.VOLUME_AVG).mean().iloc[-1]

        vol_ratio = current['volume'] / avg_vol if avg_vol > 0 else 0
        price_range = (current['high'] - current['low']) / current['close']

        # High Volume + Small Range = Churning/Turning Point
        is_climax = vol_ratio > 5.0 and price_range < 0.015

        climax_type = 'NONE'
        if is_climax:
            climax_type = 'DISTRIBUTION' if current['close'] < current['open'] else 'ACCUMULATION'

        return {'is_climax': is_climax, 'type': climax_type, 'intensity': min(vol_ratio / 5.0, 2.0)}
    except Exception:
        return {'is_climax': False, 'type': 'NONE', 'intensity': 0}


def calculate_vwap_metrics(df: pd.DataFrame) -> Dict:
    """
    Calculates Intraday VWAP and distance from price.
    """
    try:
        if 'volume' not in df.columns or df['volume'].sum() == 0:
            return {'vwap': 0, 'distance_pct': 0, 'zone': 'FAIR_VALUE'}

        tp = (df['high'] + df['low'] + df['close']) / 3
        # Simple VWAP (Rolling 24h approximation since we fetch limited candles)
        # For true intraday VWAP, you'd reset at 00:00 UTC, but this is a rolling approx for context
        vwap = (tp * df['volume']).cumsum() / df['volume'].cumsum()
        current_vwap = vwap.iloc[-1]

        dist = ((df['close'].iloc[-1] - current_vwap) / current_vwap) * 100

        zone = 'FAIR_VALUE'
        if dist > VWAP_THRESHOLDS.EXTREME_PREMIUM:
            zone = 'EXTREME_PREMIUM'
        elif dist < VWAP_THRESHOLDS.EXTREME_DISCOUNT:
            zone = 'EXTREME_DISCOUNT'

        return {'vwap': round(current_vwap, 2), 'distance_pct': round(dist, 2), 'zone': zone}
    except Exception:
        return {'vwap': 0, 'distance_pct': 0, 'zone': 'FAIR_VALUE'}


def detect_fair_value_gaps(df: pd.DataFrame) -> Dict:
    """
    Detects strict Fair Value Gaps (FVG) in the last 3 candles.
    """
    if len(df) < 5: return {'has_fvg': False, 'type': 'NONE', 'quality': 'WEAK'}
    try:
        # Candle 1 (p), Candle 2 (m), Candle 3 (n - current)
        # We actually look for FVG formed by the *previous* completed sequence usually,
        # but here we check if we are *inside* or retesting an FVG formed by [-3, -2, -1]

        # Checking gap between Candle -3 and Candle -1
        p, n = df.iloc[-3], df.iloc[-1]

        # Bullish FVG (Gap between Candle 1 High and Candle 3 Low)
        # Condition: Candle 3 Low > Candle 1 High
        if n['low'] > p['high']:
            gap_size = ((n['low'] - p['high']) / p['high']) * 100
            if gap_size >= ValidationRules.FVG_MIN_GAP_PCT:
                return {'has_fvg': True, 'type': 'BULLISH', 'quality': 'STRONG' if gap_size > 0.8 else 'MODERATE'}

        # Bearish FVG (Gap between Candle 1 Low and Candle 3 High)
        # Condition: Candle 3 High < Candle 1 Low
        if n['high'] < p['low']:
            gap_size = ((p['low'] - n['high']) / p['low']) * 100
            if gap_size >= ValidationRules.FVG_MIN_GAP_PCT:
                return {'has_fvg': True, 'type': 'BEARISH', 'quality': 'STRONG' if gap_size > 0.8 else 'MODERATE'}

        return {'has_fvg': False, 'type': 'NONE', 'quality': 'WEAK'}
    except Exception:
        return {'has_fvg': False, 'type': 'NONE', 'quality': 'WEAK'}


def detect_liquidity_sweep(df: pd.DataFrame) -> Dict:
    """
    Detects Stop Hunts (Liquidity Sweeps) at recent lows/highs.
    """
    if len(df) < 10: return {'has_sweep': False, 'type': 'NONE', 'reversal_strength': 0}
    try:
        curr, prev = df.iloc[-1], df.iloc[-2]

        # 1. Bullish Sweep (Turtle Soup)
        # Logic: Price dipped below recent low (last 6 candles) but closed Bullish
        lookback_l = df['low'].iloc[-10:-1].min()  # Expanded lookback

        if curr['low'] < lookback_l and curr['close'] > curr['open']:
            # Wick strength check
            body = abs(curr['close'] - curr['open'])
            wick = curr['open'] - curr['low']
            if wick > body:  # Significant rejection
                return {'has_sweep': True, 'type': 'BULLISH_SWEEP', 'reversal_strength': wick / body}

        # 2. Bearish Sweep
        # Logic: Price spiked above recent high but closed Bearish
        lookback_h = df['high'].iloc[-10:-1].max()

        if curr['high'] > lookback_h and curr['close'] < curr['open']:
            body = abs(curr['close'] - curr['open'])
            wick = curr['high'] - curr['open']
            if wick > body:
                return {'has_sweep': True, 'type': 'BEARISH_SWEEP', 'reversal_strength': wick / body}

        return {'has_sweep': False, 'type': 'NONE', 'reversal_strength': 0}
    except Exception:
        return {'has_sweep': False, 'type': 'NONE', 'reversal_strength': 0}


def detect_crash_or_spike(df: pd.DataFrame) -> Dict:
    if len(df) < 10: return {'is_extreme': False, 'type': 'NONE', 'intensity': 0}
    try:
        curr = df.iloc[-1]
        avg_vol = df['volume'].rolling(IndicatorPeriods.VOLUME_AVG).mean().iloc[-2]

        vol_ratio = curr['volume'] / avg_vol if avg_vol > 0 else 0
        chg_pct = ((curr['close'] - curr['open']) / curr['open']) * 100

        if vol_ratio > CRASH_THRESHOLDS.CRASH_VOLUME_MULTIPLIER and chg_pct < CRASH_THRESHOLDS.CRASH_PRICE_MOVE:
            return {'is_extreme': True, 'type': 'CRASH', 'intensity': round(vol_ratio / 5, 2)}

        if vol_ratio > CRASH_THRESHOLDS.SPIKE_VOLUME_MULTIPLIER and chg_pct > CRASH_THRESHOLDS.SPIKE_PRICE_MOVE:
            return {'is_extreme': True, 'type': 'SPIKE', 'intensity': round(vol_ratio / 5, 2)}

        return {'is_extreme': False, 'type': 'NONE', 'intensity': 0}
    except Exception:
        return {'is_extreme': False, 'type': 'NONE', 'intensity': 0}