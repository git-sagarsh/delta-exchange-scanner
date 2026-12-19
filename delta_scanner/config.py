"""
Shared Configuration for Indicators
Provides constants required by indicators.py
"""

# =============================================================================
# THRESHOLDS & PERIODS
# =============================================================================

class IndicatorPeriods:
    Z_SCORE = 20
    VOLUME_AVG = 20
    ADX = 14
    ATR = 14
    HURST_MAX_LAG = 20

class VWAPThresholds:
    EXTREME_PREMIUM = 3.0
    EXTREME_DISCOUNT = -3.0
    FAIR_VALUE_RANGE = 0.5
    STRONG_PREMIUM = 2.0
    STRONG_DISCOUNT = -2.0

class ValidationRules:
    FVG_MIN_GAP_PCT = 0.3
    SWEEP_WICK_MIN_PCT = 0.5
    FALLING_KNIFE_MIN_PRESSURE = 0.35
    DISTRIBUTION_MAX_PRESSURE = 0.65
    MOMENTUM_MIN_PRESSURE_BULL = 0.40
    FVG_MAX_AGE_CANDLES = 20
    SWEEP_MIN_VOLUME_SPIKE = 2.0

class CrashDetectionThresholds:
    CRASH_VOLUME_MULTIPLIER = 10.0
    SPIKE_VOLUME_MULTIPLIER = 5.0
    CRASH_PRICE_MOVE = -3.0
    SPIKE_PRICE_MOVE = 3.0

# =============================================================================
# INSTANTIATED CONFIGS (Required imports)
# =============================================================================
CRASH_THRESHOLDS = CrashDetectionThresholds()
VWAP_THRESHOLDS = VWAPThresholds()