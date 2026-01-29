"""
Delta Institutional Config v1.0
Adapted for Crypto Markets
"""
import os
from dotenv import load_dotenv

load_dotenv()

class DeltaConfig:
    # Use the India specific URL if you are in India, otherwise api.delta.exchange
    # Try "https://api.india.delta.exchange" if the global one fails
    BASE_URL = "https://api.delta.exchange"

    API_KEY = os.getenv("DELTA_API_KEY")
    API_SECRET = os.getenv("DELTA_API_SECRET")

class ScannerConfig:
    # [FIX] Symbols updated to Delta API format (No hyphens for Perps)
    # Primary Inverse Perpetuals: BTCUSD, ETHUSD
    # Linear USDT Perpetuals: BTCUSDT, ETHUSDT
    WATCHLIST = [
        "BTCUSD", "ETHUSD", "SOLUSD", "XRPUSD",
        "BNBUSD", "DOGEUSD", "LTCUSD", "MATICUSD"
    ]

    TIMEFRAME = "1h"  # Delta uses '1h', '15m', '1d'
    LOOKBACK_CANDLES = 200

class CryptoThresholds:
    Z_SCORE_BREAKOUT = 2.2
    Z_SCORE_EXTREME = 3.5
    VOL_CLIMAX = 6.0
    HURST_TRENDING = 0.60