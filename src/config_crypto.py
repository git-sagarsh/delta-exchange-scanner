"""
Delta Institutional Config v1.4 - CLEAN LIST
"""
import os
from dotenv import load_dotenv

load_dotenv()

class DeltaConfig:
    BASE_URL = "https://api.delta.exchange"
    API_KEY = os.getenv("DELTA_API_KEY")
    API_SECRET = os.getenv("DELTA_API_SECRET")

class ScannerConfig:
    # REMOVED SOLUSDT to prevent data errors
    WATCHLIST = [
        "BTCUSD", "ETHUSD", "XRPUSDT",
        "BNBUSDT", "DOGEUSDT", "LTCUSDT",
        "AVAXUSDT", "LINKUSDT"
    ]

    # Execution Timeframe (Entry)
    TIMEFRAME = "15m"

    # Trend Context Timeframe
    MTF_TIMEFRAME = "1h"

    # Increased fetch size for indicator warmup
    LOOKBACK_CANDLES = 300

class CryptoThresholds:
    Z_SCORE_BREAKOUT = 2.0
    Z_SCORE_EXTREME = 3.0
    VOL_CLIMAX = 5.0
    HURST_TRENDING = 0.58