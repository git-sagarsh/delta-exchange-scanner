import pytest

from delta_scanner import options
from delta_scanner.client import DeltaClient
from tests.fakes import FakeSession, ok, option_tickers


def test_parse_option_symbol():
    assert options.parse_option_symbol("C-BTC-66400-010824") == {
        "type": "CE", "und": "BTC", "strike": 66400.0, "expiry": "2024-08-01",
    }
    assert options.parse_option_symbol("p-eth-2500.5-311226")["type"] == "PE"
    assert options.parse_option_symbol("BTCUSD") is None
    assert options.parse_option_symbol(None) is None


def test_chain_keeps_one_underlying():
    chain = options.chain_frame(option_tickers(), "btc")
    assert len(chain) == 5
    assert set(chain["type"]) == {"CE", "PE"}
    assert chain["oi"].sum() == 970


def test_walls_add_up_open_interest_across_expiries():
    chain = options.chain_frame(option_tickers(), "BTC")
    # 72000 holds 300 + 50 calls over two expiries
    assert options.oi_walls(chain) == {"call_wall": 72000.0, "put_wall": 68000.0}


def test_read_options_near_the_put_wall_in_a_rising_market():
    read = options.read_options(option_tickers(), "BTC", spot=68_100.0, last_change=0.01)
    assert read.pcr == pytest.approx(500 / 470)
    assert read.buildup == "LONG_BUILDUP"
    assert (read.call_wall, read.put_wall) == (72000.0, 68000.0)
    # long buildup + sitting on the put wall; the ratio itself is unremarkable
    assert read.score == 2 and read.sentiment == "BULLISH" and read.confluence
    assert read.contracts == 5


def test_read_options_scores_the_bearish_side_the_same_way():
    tickers = [
        {"symbol": "C-BTC-70000-010826", "oi": "900"},
        {"symbol": "P-BTC-60000-010826", "oi": "300"},
    ]
    read = options.read_options(tickers, "BTC", spot=69_800.0, last_change=-0.01)
    # ratio 0.33, short buildup, and price is under the call wall
    assert read.score == -3 and read.sentiment == "BEARISH" and read.confluence


def test_no_open_interest_is_no_reading():
    empty = [dict(t, oi="0") for t in option_tickers()]
    assert options.read_options(empty, "BTC", 68_000.0, 0.0) is None
    assert options.read_options(option_tickers(), "DOGE", 0.1, 0.0) is None
    assert options.read_options([], "BTC", 68_000.0, 0.0) is None


def test_fetch_option_tickers_is_one_call_for_both_sides():
    session = FakeSession({"/v2/tickers": lambda p: ok(option_tickers())})
    assert len(options.fetch_option_tickers(DeltaClient(session=session))) == 7
    assert session.calls[0]["params"] == {"contract_types": "call_options,put_options"}
