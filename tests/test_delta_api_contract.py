"""Delta Exchange India public-API contract the scanner depends on (github.com/delta-exchange/slate, _rest_api.md):
candles are {time, open, high, low, close, volume} dicts, option tickers carry `oi` and a C|P-UND-STRIKE-DDMMYY symbol."""
import pandas as pd
import pytest

from delta_scanner import market as dd
from delta_scanner import options as do

H = 3600


class _Resp:
    def __init__(self, body, code=200):
        self._b, self.status_code = body, code

    def json(self):
        return self._b


class _Session:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, params=None, headers=None, timeout=None):
        self.calls.append((url, dict(params or {}), dict(headers or {}), timeout))
        for frag, fn in self.routes.items():
            if url.endswith(frag):
                return _Resp(fn(params or {}))
        return _Resp({"success": False}, 404)


def _candles(start, n, step, newest_first=True):
    rows = [{"time": start + i * step, "open": 100 + i, "high": 101 + i, "low": 99 + i, "close": 100.5 + i, "volume": 10 + i}
            for i in range(n)]
    return rows[::-1] if newest_first else rows


def test_base_asset_keeps_the_t_in_btc_and_eth():
    assert dd.base_asset("BTCUSD") == "BTC" and dd.base_asset("ETHUSD") == "ETH" and dd.base_asset("XRPUSDT") == "XRP"


def test_resolve_symbol_maps_the_quote_suffix_and_says_when_unlisted():
    listed = {"BTCUSD", "XRPUSD"}
    assert dd.resolve_symbol("XRPUSDT", listed) == "XRPUSD"
    assert dd.resolve_symbol("btcusd", listed) == "BTCUSD"
    assert dd.resolve_symbol("FOOUSD", listed) is None
    assert dd.resolve_symbol("FOOUSD", set()) == "FOOUSD"            # listing unreadable: scan as written


def test_candles_are_read_by_time_sorted_oldest_first_and_only_closed():
    as_of = 1_000 * H + 1_800                                         # half way through the 1000th hourly candle
    df = dd.candles_to_frame(_candles(990 * H, 11, H), "1h", as_of)
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert df.index.is_monotonic_increasing and df.index.tz is not None
    assert df.index[-1] == pd.Timestamp(999 * H, unit="s", tz="UTC")  # the forming 1000th candle is dropped
    assert df["close"].iloc[-1] == 100.5 + 9 and len(df) == 10


def test_fetcher_uses_the_india_host_a_timeout_and_one_extra_candle():
    s = _Session({"/v2/history/candles": lambda p: {"success": True, "result": _candles(p["start"], 5, 300)}})
    f = dd.DeltaDataFetcher(session=s)
    as_of = 2_000_000_100
    df = f.get_historical_data("BTCUSD", "5m", candles=3, end_timestamp=as_of)
    url, params, headers, timeout = s.calls[0]
    assert url == "https://api.india.delta.exchange/v2/history/candles" and timeout and headers["User-Agent"]
    assert params["end"] == as_of and params["start"] == as_of - 4 * 300
    assert not df.empty and (df.index.astype("int64") // 10**9 + 300 <= as_of).all()


def test_fetcher_failure_is_an_empty_frame_with_a_reason():
    f = dd.DeltaDataFetcher(session=_Session({}))
    assert f.get_historical_data("BTCUSD", "5m", 10, 2_000_000_000).empty and "HTTP 404" in f.last_error


def _tickers():
    return [
        {"symbol": "C-BTC-70000-010826", "contract_type": "call_options", "strike_price": "70000", "oi": "120"},
        {"symbol": "C-BTC-72000-010826", "contract_type": "call_options", "strike_price": "72000", "oi": "300"},
        {"symbol": "C-BTC-72000-020826", "contract_type": "call_options", "strike_price": "72000", "oi": "50"},
        {"symbol": "P-BTC-68000-010826", "contract_type": "put_options", "strike_price": "68000", "oi": "400"},
        {"symbol": "P-BTC-66000-010826", "contract_type": "put_options", "strike_price": "66000", "oi": "100"},
        {"symbol": "C-ETH-3000-010826", "contract_type": "call_options", "strike_price": "3000", "oi": "999"},
        {"symbol": "BTCUSD", "contract_type": "perpetual_futures", "oi": "5"},
    ]


def test_option_symbols_parse_and_foreign_rows_are_ignored():
    assert do.parse_option_symbol("C-BTC-66400-010824") == {"type": "CE", "und": "BTC", "strike": 66400.0, "expiry": "2024-08-01"}
    assert do.parse_option_symbol("BTCUSD") is None
    df = do.chain_frame(_tickers(), "BTC")
    assert len(df) == 5 and set(df["type"]) == {"CE", "PE"} and df["oi"].sum() == 970


def test_walls_sum_open_interest_per_strike_and_pcr_reads_oi():
    s = _Session({"/v2/tickers": lambda p: {"success": True, "result": _tickers()}})
    a = do.DeltaOptionsAnalyzer(session=s)
    out = a.analyze_options_confluence("BTC", spot_price=68_100.0, price_change_pct=0.01)
    assert out["walls"] == {"call_wall": 72000.0, "put_wall": 68000.0}
    assert out["pcr"] == pytest.approx(500 / 470)
    assert out["buildup"] == "LONG_BUILDUP" and out["overall_sentiment"] == "BULLISH"    # long buildup + sitting on the put wall
    assert s.calls[0][1] == {"contract_types": "call_options,put_options"}
    a.get_gamma_walls("BTC")
    assert len(s.calls) == 1                                          # one tickers call per scan (cached)


def test_no_open_interest_is_no_reading_not_a_neutral_pcr():
    zero = [dict(t, oi="0") for t in _tickers()]
    a = do.DeltaOptionsAnalyzer(session=_Session({"/v2/tickers": lambda p: {"success": True, "result": zero}}))
    assert a.analyze_options_confluence("BTC", 68_000.0, 0.0) is None
