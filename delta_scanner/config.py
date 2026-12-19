"""Scanner settings.

Only three things are read from the environment: the API host, the User-Agent and the
time zone that `--time` is interpreted in. Everything else is a plain constant.
"""
import os

from delta_scanner import __version__

BASE_URL = os.getenv("DELTA_BASE_URL", "https://api.india.delta.exchange")
USER_AGENT = os.getenv("DELTA_USER_AGENT", f"delta-exchange-scanner/{__version__}")
TIMEZONE = os.getenv("SCANNER_TZ", "Asia/Kolkata")

# Delta India perpetuals are quoted in USD and settled in INR. Names are checked against
# the exchange's live list at start-up, so a USDT spelling works as well.
WATCHLIST = [
    "BTCUSD", "ETHUSD", "XRPUSD", "BNBUSD", "DOGEUSD",
    "LTCUSD", "AVAXUSD", "LINKUSD", "SOLUSD",
]

# Shortest to longest: (resolution, closed candles to fetch).
TIMEFRAMES = {
    "ltf": ("5m", 300),    # entries
    "mtf": ("15m", 100),   # momentum
    "pri": ("1h", 100),    # primary trend
    "htf": ("4h", 100),    # direction
}

# A three-candle gap smaller than this (percent of price) is not a fair value gap.
FVG_MIN_GAP_PCT = 0.3

# Price this far from VWAP (percent) is too stretched to chase.
VWAP_EXTREME_PCT = 3.0

# Trade levels and sizing.
ATR_STOP_MULT = 1.5
REWARD_TO_RISK = 2.5
KELLY_FRACTION = 0.25
MAX_RISK_PCT = 5.0
BASE_WIN_RATE = 0.45
