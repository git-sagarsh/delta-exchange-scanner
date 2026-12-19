"""
Delta Institutional Config v2.0 - 4-LEVEL FRACTAL
"""
import os
from dotenv import load_dotenv

load_dotenv()

class DeltaConfig:
    # Delta Exchange INDIA: Indian residents are served only by the India entity (api.india.delta.exchange); the global host
    # (api.delta.exchange) closed to them on 2024-10-02 and lists different contracts. Override with DELTA_BASE_URL.
    BASE_URL = os.getenv("DELTA_BASE_URL", "https://api.india.delta.exchange")
    USER_AGENT = os.getenv("DELTA_USER_AGENT", "delta-scanner/1.4")
    # Not used by the scanner: every call it makes is public market data.
    API_KEY = os.getenv("DELTA_API_KEY")
    API_SECRET = os.getenv("DELTA_API_SECRET")

class ScannerConfig:
    # Delta India perpetuals are USD-quoted (INR-settled): BTCUSD, ETHUSD, XRPUSD, ... The scanner resolves each name against the live
    # perpetual list at start and says so when one is not listed (a USDT spelling is mapped to the USD one when only that exists).
    WATCHLIST = [
        "BTCUSD", "ETHUSD", "XRPUSD", "BNBUSD",
        "DOGEUSD", "LTCUSD", "AVAXUSD", "LINKUSD", "SOLUSD"
    ]

    # --- 4-LEVEL FRACTAL SYSTEM ---
    TF_LTF = "5m"    # Execution / Precision
    TF_MTF = "15m"   # Tactical / Momentum
    TF_PRI = "1h"    # Primary Trend
    TF_HTF = "4h"    # Strategic Direction

    LOOKBACK_CANDLES = 300

    # The --time argument is read in this zone (the operator's clock), not the machine's.
    BACKTEST_TZ = os.getenv("SCANNER_TZ", "Asia/Kolkata")

class CryptoThresholds:
    Z_SCORE_BREAKOUT = 2.0
    Z_SCORE_EXTREME = 3.0
    VOL_CLIMAX = 5.0
    HURST_TRENDING = 0.58
