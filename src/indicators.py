"""
Institutional Technical Indicators v17.1
Integrates: Trinity Data (NSE/BSE/Fut), Hurst Regime, FVG, and OHL Drive Detection.
Location: src/indicators.py
"""
import pandas as pd
import numpy as np
from typing import Dict, Optional, Tuple, List
from src.config import (
    IndicatorPeriods, VWAP_THRESHOLDS,
    CRASH_THRESHOLDS, ValidationRules
)
from src.schemas import HurstResult

# =============================================================================
# STATISTICAL REGIME & INSTITUTIONAL DRIVE
# =============================================================================

def calculate_hurst(series: pd.Series) -> HurstResult:
    """
    Revised Hurst Exponent (R/S Analysis approach)
    More sensitive to intraday momentum shifts.
    """
    # 1. Clean data and handle minimum requirements
    series = series.dropna()
    if len(series) < 30:
        return HurstResult(value=0.5, regime="INSUFFICIENT_DATA")

    # 2. Focus on a responsive window (100-200 periods is sweet spot for 1H/15M)
    # 300 is too much historical 'baggage' for a fast scanner.
    window_size = min(len(series), 150)
    data = series.iloc[-window_size:].values

    try:
        # 3. Detect Stagnancy
        if np.std(data) < 1e-6:
            return HurstResult(value=0.5, regime="STAGNANT")

        # 4. R/S Analysis Math
        # Calculate log returns to get a stationary process
        returns = np.diff(np.log(data))

        # We need at least 20 returns to do meaningful sub-grouping
        if len(returns) < 20:
            return HurstResult(value=0.5, regime="LOW_VOL")

        def get_rs(array):
            """Calculates Rescaled Range for a single array"""
            mean_adj = array - np.mean(array)
            cum_dev = np.cumsum(mean_adj)
            r = np.max(cum_dev) - np.min(cum_dev)
            s = np.std(array)
            return r / s if s != 0 else 0

        # Sub-divide the window into different lags to see how R/S scales
        lags = [10, 20, 40, 80]
        lags = [l for l in lags if l < len(returns)]

        rs_values = []
        for lag in lags:
            # Calculate R/S for each window of this lag size
            val = np.mean([get_rs(returns[i:i + lag]) for i in range(0, len(returns) - lag + 1, lag)])
            if val > 0:
                rs_values.append(val)

        if len(rs_values) < 2:
            return HurstResult(value=0.5, regime="INS_VARIANCE")

        # 5. Regression on Log-Log scale
        H = np.polyfit(np.log(lags[:len(rs_values)]), np.log(rs_values), 1)[0]

        # Final output validation through Pydantic
        return HurstResult(
            value=H,
            regime=HurstResult.get_regime(H)
        )

    except Exception:
        return HurstResult(value=0.5, regime="MATH_ERROR")

def check_ohl_drive(candle: pd.Series) -> str:
    """
    Checks for Open=High or Open=Low (Institutional Aggression).
    """
    threshold = candle['open'] * 0.0005  # 0.05% tolerance
    if abs(candle['open'] - candle['low']) <= threshold:
        return "BULLISH_DRIVE"
    elif abs(candle['open'] - candle['high']) <= threshold:
        return "BEARISH_DRIVE"
    return "NONE"

# =============================================================================
# VOLUME & LIQUIDITY ANALYSIS
# =============================================================================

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

# =============================================================================
# MOMENTUM & TREND METRICS
# =============================================================================

def calculate_z_score(df: pd.DataFrame, period: int = 20) -> float:
    """
    Calculates statistical deviation from the mean (Z-Score).
    """
    if len(df) < period: return 0.0
    try:
        close = df['close']
        mean = close.rolling(period).mean().iloc[-1]
        std = close.rolling(period).std().iloc[-1]

        return (close.iloc[-1] - mean) / std if std > 0 else 0.0
    except Exception:
        return 0.0

def calculate_adx(df: pd.DataFrame, period: int = 14) -> float:
    """
    Calculates Trend Strength (ADX).
    """
    if len(df) < period * 2: return 20.0
    try:
        high, low, close = df['high'], df['low'], df['close']

        tr = pd.concat([
            high - low,
            abs(high - close.shift()),
            abs(low - close.shift())
        ], axis=1).max(axis=1)

        up_move = high.diff()
        down_move = low.shift() - low

        plus_di = 100 * (np.where((up_move > down_move) & (up_move > 0), up_move, 0))
        minus_di = 100 * (np.where((down_move > up_move) & (down_move > 0), down_move, 0))

        plus_di = pd.Series(plus_di).rolling(period).mean() / tr.rolling(period).mean()
        minus_di = pd.Series(minus_di).rolling(period).mean() / tr.rolling(period).mean()

        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
        adx = dx.rolling(period).mean().iloc[-1]

        return float(adx) if not pd.isna(adx) else 20.0
    except Exception:
        return 20.0

def calculate_vwap_metrics(df: pd.DataFrame) -> Dict:
    """
    Calculates Intraday VWAP and distance from price.
    """
    try:
        # [Fix] Ensure we don't divide by zero if volume is missing
        if 'volume' not in df.columns or df['volume'].sum() == 0:
             return {'vwap': 0, 'distance_pct': 0, 'zone': 'FAIR_VALUE'}

        tp = (df['high'] + df['low'] + df['close']) / 3
        vwap = (tp * df['volume']).sum() / df['volume'].sum()

        dist = ((df['close'].iloc[-1] - vwap) / vwap) * 100

        zone = 'FAIR_VALUE'
        if dist > VWAP_THRESHOLDS.EXTREME_PREMIUM: zone = 'EXTREME_PREMIUM'
        elif dist < VWAP_THRESHOLDS.EXTREME_DISCOUNT: zone = 'EXTREME_DISCOUNT'

        return {'vwap': round(vwap, 2), 'distance_pct': round(dist, 2), 'zone': zone}
    except Exception:
        return {'vwap': 0, 'distance_pct': 0, 'zone': 'FAIR_VALUE'}

# =============================================================================
# FOOTPRINT DETECTION (FVG, Sweeps, Crashes)
# =============================================================================

def detect_fair_value_gaps(df: pd.DataFrame) -> Dict:
    if len(df) < 5: return {'has_fvg': False, 'type': 'NONE', 'quality': 'WEAK'}
    try:
        p, m, n = df.iloc[-3], df.iloc[-2], df.iloc[-1]

        # Bullish FVG (Gap between Candle 1 High and Candle 3 Low)
        if n['low'] > p['high']:
            gap_size = ((n['low'] - p['high']) / p['high']) * 100
            if gap_size >= ValidationRules.FVG_MIN_GAP_PCT:
                return {'has_fvg': True, 'type': 'BULLISH', 'quality': 'STRONG' if gap_size > 0.8 else 'MODERATE'}

        # Bearish FVG (Gap between Candle 1 Low and Candle 3 High)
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

        # Bullish Sweep: Price broke recent low but closed higher
        lookback_l = df['low'].iloc[-6:-1].min()
        if curr['low'] < lookback_l and curr['close'] > prev['close']:
            strength = (curr['close'] - curr['low']) / (curr['high'] - curr['low'])
            if strength >= ValidationRules.SWEEP_WICK_MIN_PCT:
                return {'has_sweep': True, 'type': 'BULLISH_SWEEP', 'reversal_strength': strength}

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
            return {'is_extreme': True, 'type': 'CRASH', 'intensity': round(vol_ratio/5, 2)}

        if vol_ratio > CRASH_THRESHOLDS.SPIKE_VOLUME_MULTIPLIER and chg_pct > CRASH_THRESHOLDS.SPIKE_PRICE_MOVE:
            return {'is_extreme': True, 'type': 'SPIKE', 'intensity': round(vol_ratio/5, 2)}

        return {'is_extreme': False, 'type': 'NONE', 'intensity': 0}
    except Exception:
        return {'is_extreme': False, 'type': 'NONE', 'intensity': 0}

# =============================================================================
# MASTER CALCULATOR
# =============================================================================

# def calculate_all_metrics(df_spot, df_fut, is_index, volume_projection, time_weight, ratio_z):
#     try:
#         if df_spot.empty: return None
#         curr = df_spot.iloc[-1]
#
#         # [CRITICAL LOGIC] If Index, use Futures data for Volume/VWAP. Else use Spot.
#         df_vol = df_fut if (is_index and df_fut is not None and not df_fut.empty) else df_spot
#
#         # [FIXED] Pass df_vol (Futures) to VWAP calc for indices
#         vwap = calculate_vwap_metrics(df_vol)
#
#         fvg = detect_fair_value_gaps(df_spot)
#         sweep = detect_liquidity_sweep(df_spot)
#         extreme = detect_crash_or_spike(df_spot)
#         climax = detect_volume_climax(df_vol)
#
#         return {
#             'price': round(curr['close'], 2),
#             'price_chg_pct': ((curr['close'] / df_spot['close'].iloc[-2]) - 1) * 100,
#
#             # v17.1 New Institutional Keys
#             'bse_z': ratio_z,
#             'drive': check_ohl_drive(curr),
#             'hurst': calculate_hurst(df_spot['close']),
#
#             # Leading Technicals
#             'z_score_raw': round(calculate_z_score(df_spot), 2),
#             # Volume is always taken from df_vol (Futures for Index, Spot for Stocks)
#             'volume': round(calculate_relative_volume(df_vol, volume_projection) * time_weight, 2),
#             'pressure': round((curr['close'] - curr['low']) / (curr['high'] - curr['low']) if (curr['high'] - curr['low']) != 0 else 0.5, 2),
#
#             # Institutional Footprints
#             'vwap_dist': vwap['distance_pct'],
#             'vwap_zone': vwap['zone'],
#             'fvg': fvg['type'],
#             'fvg_quality': fvg['quality'],
#             'sweep': sweep['type'],
#             'sweep_strength': sweep['reversal_strength'],
#             'extreme_event': extreme['type'],
#             'extreme_intensity': extreme['intensity'],
#             'volume_climax': climax['type'],
#             'adx': round(calculate_adx(df_spot), 1),
#             'range': round(((curr['high'] - curr['low']) / curr['close']) / ((df_spot['high'] - df_spot['low']) / df_spot['close']).rolling(20).mean().iloc[-1], 2)
#         }
#     except Exception:
#         return None

def calculate_all_metrics(df_spot, df_fut, is_index, volume_projection, time_weight, ratio_z):
    """
    Revised Institutional Master Calculator v17.4
    Fixes the 'Index Volume Leak' by unifying the active data leg.
    """
    try:
        if df_spot.empty:
            return None

        curr_spot = df_spot.iloc[-1]

        # [PHASE 1] Identify the Active Data Leg
        # For Indices: Everything (Vol/Z/ADX/VWAP) must use Futures.
        # For Stocks: Everything uses Spot.
        active_df = df_fut if (is_index and df_fut is not None and not df_fut.empty) else df_spot

        # [PHASE 2] Institutional Logic Calculations
        # VWAP must be calculated on the leg where volume exists
        vwap = calculate_vwap_metrics(active_df)

        # Footprints & Regimes
        fvg = detect_fair_value_gaps(df_spot)
        sweep = detect_liquidity_sweep(df_spot)
        extreme = detect_crash_or_spike(df_spot)
        climax = detect_volume_climax(active_df)

        # Hurst: Returns a Pydantic HurstResult model
        hurst_res = calculate_hurst(df_spot['close'])

        # [PHASE 3] Metric Synthesis
        return {
            # Price Reference (Always Spot for the Underlying)
            'price': round(curr_spot['close'], 2),
            'price_chg_pct': ((curr_spot['close'] / df_spot['close'].iloc[-2]) - 1) * 100,
            'pressure': round((curr_spot['close'] - curr_spot['low']) /
                              (curr_spot['high'] - curr_spot['low'])
                              if (curr_spot['high'] - curr_spot['low']) != 0 else 0.5, 2),

            # Institutional & Regime Keys
            'bse_z': ratio_z,
            'drive': check_ohl_drive(curr_spot),
            'hurst': hurst_res.value,
            'regime': hurst_res.regime,

            # Leading Technicals (Now using the 'active_df' leg)
            'z_score_raw': round(calculate_z_score(active_df), 2),
            'volume': round(calculate_relative_volume(active_df, volume_projection) * time_weight, 2),
            'adx': round(calculate_adx(active_df), 1),

            # Footprint Details
            'vwap_dist': vwap['distance_pct'],
            'vwap_zone': vwap['zone'],
            'fvg': fvg['type'],
            'fvg_quality': fvg['quality'],
            'sweep': sweep['type'],
            'sweep_strength': sweep['reversal_strength'],
            'extreme_event': extreme['type'],
            'extreme_intensity': extreme['intensity'],
            'volume_climax': climax['type'],

            # Dynamic Range
            'range': round(((curr_spot['high'] - curr_spot['low']) / curr_spot['close']) /
                           ((df_spot['high'] - df_spot['low']) / df_spot['close']).rolling(20).mean().iloc[-1], 2)
        }
    except Exception as e:
        # Log error in debug if needed: print(f"Error in metrics: {e}")
        return None