"""
Delta Institutional Config v1.0
Adapted from v17.3 for Crypto Markets
"""
import os
from dotenv import load_dotenv

load_dotenv()


class DeltaConfig:
    BASE_URL = "https://api.delta.exchange"
    # Delta doesn't strictly require API keys for public data,
    # but good to have for rate limits or trading.
    API_KEY = os.getenv("DELTA_API_KEY")
    API_SECRET = os.getenv("DELTA_API_SECRET")


class ScannerConfig:
    # Symbols to Scan (Delta Futures often use 'BTC-USD', 'ETH-USD')
    WATCHLIST = [
        "BTC-USD", "ETH-USD", "SOL-USD", "XRP-USD",
        "BNB-USD", "DOGE-USD", "LTC-USD", "MATIC-USD"
    ]

    TIMEFRAME = "1h"  # Delta uses '1h', '15m', '1d'
    LOOKBACK_CANDLES = 200  # Sufficient for Hurst


class CryptoThresholds:
    # Crypto is more volatile; Z-Scores need wider bands
    Z_SCORE_BREAKOUT = 2.2
    Z_SCORE_EXTREME = 3.5

    # Volume explosions are common in crypto
    VOL_CLIMAX = 6.0

    # Hurst remains the same (statistical property)
    HURST_TRENDING = 0.60