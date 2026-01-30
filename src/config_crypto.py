"""
Delta Institutional Config v2.0 - 4-LEVEL FRACTAL
"""
import os
from dotenv import load_dotenv

load_dotenv()

class DeltaConfig:
    BASE_URL = "https://api.delta.exchange"
    API_KEY = os.getenv("DELTA_API_KEY")
    API_SECRET = os.getenv("DELTA_API_SECRET")

class ScannerConfig:
    WATCHLIST = [
        "BTCUSD", "ETHUSD", "XRPUSDT", "BNBUSDT",
        "DOGEUSDT", "LTCUSDT", "AVAXUSDT", "LINKUSDT", "SOLUSDT"
    ]

    # --- 4-LEVEL FRACTAL SYSTEM ---
    TF_LTF = "5m"    # Execution / Precision
    TF_MTF = "15m"   # Tactical / Momentum
    TF_PRI = "1h"    # Primary Trend
    TF_HTF = "4h"    # Strategic Direction

    LOOKBACK_CANDLES = 300

class CryptoThresholds:
    Z_SCORE_BREAKOUT = 2.0
    Z_SCORE_EXTREME = 3.0
    VOL_CLIMAX = 5.0
    HURST_TRENDING = 0.58