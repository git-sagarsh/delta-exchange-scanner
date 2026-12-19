"""Perpetual symbols and candles from Delta Exchange India.

`GET /v2/history/candles` returns rows of {time, open, high, low, close, volume}, where
`time` is the candle's open in epoch seconds, newest first, at most 2,000 per call.

Frames built here are oldest first and hold closed candles only. A candle counts as closed
when `time + resolution <= as_of`. Keeping the forming one would mean scoring a bar that
can still change, and in an as-of run it would leak prices from after the chosen moment.
"""
import re
import time

import pandas as pd

RESOLUTION_MINUTES = {
    "1m": 1, "3m": 3, "5m": 5, "15m": 15, "30m": 30,
    "1h": 60, "2h": 120, "4h": 240, "6h": 360, "1d": 1440, "1w": 10080,
}
MAX_CANDLES_PER_CALL = 2000
OHLCV = ["open", "high", "low", "close", "volume"]

_QUOTE_SUFFIX = re.compile(r"(USDT|USD)$")


def base_asset(symbol):
    """'BTCUSD' -> 'BTC', 'XRPUSDT' -> 'XRP'."""
    return _QUOTE_SUFFIX.sub("", symbol.upper())


def resolve_symbol(symbol, listed):
    """Map a watchlist name onto what the exchange lists.

    Tries the name as given, then the other quote suffix (USD <-> USDT). Returns None when
    neither is listed. If `listed` is empty (the listing could not be read) the name is
    passed through untouched.
    """
    name = symbol.upper()
    if not listed or name in listed:
        return name
    if name.endswith("USDT"):
        other = name[:-1]
    elif name.endswith("USD"):
        other = name + "T"
    else:
        return None
    return other if other in listed else None


def candles_to_frame(rows, resolution, as_of):
    """API candle rows -> OHLCV frame indexed by UTC open time, closed candles only."""
    df = pd.DataFrame(list(rows or []))
    if df.empty or "time" not in df.columns:
        return pd.DataFrame(columns=OHLCV)

    df = df.reindex(columns=["time"] + OHLCV).apply(pd.to_numeric, errors="coerce")
    df = df.dropna(subset=["time", "close"])
    step = RESOLUTION_MINUTES[resolution] * 60
    df = df[df["time"] + step <= as_of]
    df = df.drop_duplicates(subset="time").sort_values("time")
    df.index = pd.to_datetime(df["time"].astype("int64"), unit="s", utc=True).rename("date")
    return df[OHLCV]


def perpetual_symbols(client):
    """Every perpetual the exchange lists, upper-cased."""
    tickers = client.get("/v2/tickers", {"contract_types": "perpetual_futures"}) or []
    return {str(t["symbol"]).upper() for t in tickers if t.get("symbol")}


def fetch_candles(client, symbol, resolution, count, as_of=None):
    """The last `count` closed candles ending at `as_of` (epoch seconds, default now)."""
    if resolution not in RESOLUTION_MINUTES:
        raise ValueError(f"unsupported resolution {resolution!r}")
    as_of = int(time.time()) if as_of is None else int(as_of)
    # Ask for one extra because the newest row is usually still forming and gets dropped.
    wanted = min(int(count) + 1, MAX_CANDLES_PER_CALL)
    start = as_of - RESOLUTION_MINUTES[resolution] * 60 * wanted
    rows = client.get("/v2/history/candles",
                      {"symbol": symbol, "resolution": resolution, "start": start, "end": as_of})
    return candles_to_frame(rows, resolution, as_of)
