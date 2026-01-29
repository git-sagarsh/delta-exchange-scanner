import pandas as pd
import numpy as np
from src.config import IndicatorPeriods, VWAP_THRESHOLDS, CRASH_THRESHOLDS
from src.schemas import HurstResult

def calculate_hurst(series: pd.Series) -> HurstResult:
    """Revised Hurst Exponent (R/S Analysis approach)"""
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

def calculate_adx(df: pd.DataFrame, period: int = 14) -> float:
    if len(df) < period * 2: return 20.0
    try:
        high, low, close = df['high'], df['low'], df['close']
        tr = pd.concat([high - low, abs(high - close.shift()), abs(low - close.shift())], axis=1).max(axis=1)
        up_move = high.diff()
        down_move = low.shift() - low

        plus_di = 100 * (np.where((up_move > down_move) & (up_move > 0), up_move, 0))
        minus_di = 100 * (np.where((down_move > up_move) & (down_move > 0), down_move, 0))
        
        plus_di = pd.Series(plus_di).rolling(period).mean() / tr.rolling(period).mean()
        minus_di = pd.Series(minus_di).rolling(period).mean() / tr.rolling(period).mean()
        
        dx = 100 * abs(plus_di - minus_di) / (plus_di + minus_di)
        return float(dx.rolling(period).mean().iloc[-1])
    except Exception:
        return 20.0