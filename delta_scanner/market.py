"""
Delta Exchange India market data (public REST, no key).

Contract of the candle endpoint (docs: github.com/delta-exchange/slate, `GET /v2/history/candles`):
    result = [{"time": <candle OPEN, epoch s>, "open", "high", "low", "close", "volume"}, ...], at most 2,000 rows per call.
The frame returned here is sorted oldest -> newest and holds CLOSED candles only: a candle is closed when
`time + resolution <= as_of`, where `as_of` is now (live) or the --time backtest instant. Keeping the forming candle would
score a bar that is not finished (live) or one that closed after the backtest instant (look-ahead).
"""
import re
import time
from typing import Iterable, Optional, Set

import pandas as pd
import requests

from delta_scanner.config_crypto import DeltaConfig

RESOLUTION_MINUTES = {"1m": 1, "3m": 3, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "2h": 120, "4h": 240, "6h": 360,
                      "1d": 1440, "1w": 10080}
MAX_CANDLES_PER_CALL = 2000
_QUOTE_SUFFIX = re.compile(r"(USDT|USD)$")


def base_asset(symbol: str) -> str:
    """'BTCUSD' -> 'BTC', 'XRPUSDT' -> 'XRP' (strips only the quote suffix; the old .replace('T', '') turned BTC into 'BC')."""
    return _QUOTE_SUFFIX.sub("", symbol.upper())


def resolve_symbol(symbol: str, listed: Set[str]) -> Optional[str]:
    """The symbol Delta India actually lists: as given, else the other quote suffix (USD <-> USDT); None when neither is listed.
    An empty `listed` (the listing could not be read) leaves the symbol as given."""
    s = symbol.upper()
    if not listed or s in listed:
        return s
    alt = s[:-1] if s.endswith("USDT") else (s + "T" if s.endswith("USD") else None)
    return alt if alt and alt in listed else None


def candles_to_frame(rows: Iterable[dict], resolution: str, as_of: int) -> pd.DataFrame:
    """Delta candle rows -> OHLCV frame indexed by UTC candle-open time, oldest first, closed candles only."""
    cols = ["open", "high", "low", "close", "volume"]
    df = pd.DataFrame(list(rows or []))
    if df.empty or "time" not in df.columns:
        return pd.DataFrame(columns=cols)
    df = df[["time"] + [c for c in cols if c in df.columns]].copy()
    df[["time"] + cols] = df[["time"] + cols].apply(pd.to_numeric, errors="coerce")
    df = df.dropna(subset=["time", "close"])
    step_s = RESOLUTION_MINUTES[resolution] * 60
    df = df[df["time"] + step_s <= as_of]                 # closed by as_of: no forming bar, no look-ahead in a backtest
    df = df.drop_duplicates(subset="time").sort_values("time")
    df["date"] = pd.to_datetime(df["time"].astype("int64"), unit="s", utc=True)
    return df.set_index("date")[cols]


class DeltaDataFetcher:
    def __init__(self, base_url: Optional[str] = None, session: Optional[requests.Session] = None, timeout_s: float = 15.0):
        self.base_url = (base_url or DeltaConfig.BASE_URL).rstrip("/")
        self.session = session or requests.Session()
        self.headers = {"Accept": "application/json", "User-Agent": DeltaConfig.USER_AGENT}
        self.timeout_s = timeout_s
        self.last_error = ""

    def _get(self, path: str, params: Optional[dict] = None):
        r = self.session.get(f"{self.base_url}{path}", params=params, headers=self.headers, timeout=self.timeout_s)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code} on {path}")
        body = r.json()
        if not body.get("success"):
            raise RuntimeError(f"{path}: {str(body.get('error') or body)[:160]}")
        return body.get("result")

    def perpetual_symbols(self) -> Set[str]:
        """Every perpetual Delta India lists (one unpaginated tickers call); empty when the listing cannot be read."""
        try:
            return {str(t.get("symbol")).upper() for t in (self._get("/v2/tickers", {"contract_types": "perpetual_futures"}) or [])
                    if t.get("symbol")}
        except Exception as e:                            # noqa: BLE001 - a failed listing must not stop the scan
            self.last_error = str(e)
            return set()

    def get_historical_data(self, symbol, resolution="1h", candles=300, end_timestamp=None):
        """Closed OHLCV candles ending at `end_timestamp` (epoch s; None = now). Empty frame on any failure (reason in last_error)."""
        if resolution not in RESOLUTION_MINUTES:
            raise ValueError(f"unsupported resolution {resolution!r}")
        as_of = int(end_timestamp) if end_timestamp is not None else int(time.time())
        n = min(int(candles) + 1, MAX_CANDLES_PER_CALL)  # one extra: the forming candle is dropped
        start = as_of - RESOLUTION_MINUTES[resolution] * 60 * n
        try:
            rows = self._get("/v2/history/candles", {"symbol": symbol, "resolution": resolution, "start": start, "end": as_of})
        except Exception as e:                            # noqa: BLE001
            self.last_error = f"{symbol} {resolution}: {e}"
            return pd.DataFrame()
        df = candles_to_frame(rows, resolution, as_of)
        if df.empty:
            self.last_error = f"{symbol} {resolution}: no closed candles"
        return df
