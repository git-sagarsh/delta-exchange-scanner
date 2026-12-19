import pandas as pd
import pytest

from delta_scanner import market
from delta_scanner.client import DeltaAPIError, DeltaClient
from tests.fakes import HOUR, FakeSession, ok, rising_candles


def test_base_asset_only_strips_the_quote():
    assert market.base_asset("BTCUSD") == "BTC"
    assert market.base_asset("ETHUSD") == "ETH"
    assert market.base_asset("xrpusdt") == "XRP"


def test_resolve_symbol():
    listed = {"BTCUSD", "XRPUSD", "SOLUSDT"}
    assert market.resolve_symbol("btcusd", listed) == "BTCUSD"
    assert market.resolve_symbol("XRPUSDT", listed) == "XRPUSD"
    assert market.resolve_symbol("SOLUSD", listed) == "SOLUSDT"
    assert market.resolve_symbol("FOOUSD", listed) is None
    assert market.resolve_symbol("FOOINR", listed) is None


def test_resolve_symbol_passes_names_through_when_the_listing_is_unknown():
    assert market.resolve_symbol("FOOUSD", set()) == "FOOUSD"


def test_frame_is_oldest_first_and_drops_the_forming_candle():
    # half way through the candle that opened at hour 1000
    as_of = 1000 * HOUR + 1800
    df = market.candles_to_frame(rising_candles(990 * HOUR, 11, HOUR), "1h", as_of)

    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert len(df) == 10
    assert df.index.is_monotonic_increasing
    assert df.index[-1] == pd.Timestamp(999 * HOUR, unit="s", tz="UTC")
    assert df["close"].iloc[-1] == 109.5


def test_frame_tolerates_junk_rows():
    rows = [
        {"time": 1 * HOUR, "open": "100", "high": "101", "low": "99", "close": "100.5", "volume": "7"},
        {"time": 1 * HOUR, "open": "100", "high": "101", "low": "99", "close": "100.5", "volume": "7"},
        {"time": 2 * HOUR, "open": 101, "high": 102, "low": 100, "close": None, "volume": 3},
        {"time": None, "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1},
    ]
    df = market.candles_to_frame(rows, "1h", 10 * HOUR)
    assert len(df) == 1 and df["close"].iloc[0] == 100.5

    assert market.candles_to_frame([], "1h", 10 * HOUR).empty
    assert market.candles_to_frame(None, "1h", 10 * HOUR).empty


def test_fetch_candles_asks_for_one_extra_and_returns_closed_ones():
    session = FakeSession({"/v2/history/candles": lambda p: ok(rising_candles(p["start"], 5, 300))})
    as_of = 2_000_000_100
    df = market.fetch_candles(DeltaClient(session=session), "BTCUSD", "5m", 3, as_of)

    params = session.calls[0]["params"]
    assert params == {"symbol": "BTCUSD", "resolution": "5m", "start": as_of - 4 * 300, "end": as_of}
    closes_at = df.index.astype("int64") // 10**9 + 300
    assert not df.empty and (closes_at <= as_of).all()


def test_fetch_candles_rejects_unknown_resolutions():
    with pytest.raises(ValueError, match="7m"):
        market.fetch_candles(DeltaClient(session=FakeSession({})), "BTCUSD", "7m", 10)


def test_fetch_candles_raises_when_the_api_fails():
    with pytest.raises(DeltaAPIError):
        market.fetch_candles(DeltaClient(session=FakeSession({})), "BTCUSD", "5m", 10, 2_000_000_000)


def test_perpetual_symbols():
    tickers = [{"symbol": "btcusd"}, {"symbol": "ETHUSD"}, {"symbol": None}, {}]
    session = FakeSession({"/v2/tickers": lambda p: ok(tickers)})
    assert market.perpetual_symbols(DeltaClient(session=session)) == {"BTCUSD", "ETHUSD"}
    assert session.calls[0]["params"] == {"contract_types": "perpetual_futures"}
