"""The whole scan, run against a fake Delta API."""
import sys
from datetime import datetime, timezone

from delta_scanner import cli, config, market
from delta_scanner.client import DeltaClient
from tests.fakes import FakeSession, ok, option_tickers, rising_candles

CANDLES = "/v2/history/candles"
TICKERS = "/v2/tickers"


def candle_count(params):
    step = market.RESOLUTION_MINUTES[params["resolution"]] * 60
    return (params["end"] - params["start"]) // step, step


def rising(params):
    count, step = candle_count(params)
    return ok(rising_candles(params["start"], count, step))


def flat(params):
    count, step = candle_count(params)
    return ok([
        {"time": params["start"] + i * step, "open": 100, "high": 100, "low": 100, "close": 100, "volume": 5}
        for i in range(count)
    ])


def tickers(params):
    if params.get("contract_types") == "perpetual_futures":
        return ok([{"symbol": "BTCUSD"}, {"symbol": "XRPUSD"}])
    return ok(option_tickers())


def run_scan(monkeypatch, capsys, argv=(), candles=rising):
    session = FakeSession({CANDLES: candles, TICKERS: tickers})
    monkeypatch.setattr(cli, "DeltaClient", lambda: DeltaClient(session=session, backoff=0))
    monkeypatch.setattr(config, "WATCHLIST", ["BTCUSD", "XRPUSDT", "FOOUSD"])
    monkeypatch.setattr(sys, "argv", ["delta-scanner", *argv])
    cli.main()
    return session, capsys.readouterr().out


def test_live_scan_resolves_names_and_reads_the_option_chain(monkeypatch, capsys):
    session, out = run_scan(monkeypatch, capsys)

    assert "FOOUSD" in out and "not listed on Delta India" in out
    assert "Error" not in out and "No Data" not in out
    assert {p["symbol"] for p in session.params_for(CANDLES)} == {"BTCUSD", "XRPUSD"}
    # one chain call covers every symbol
    chain_calls = [p for p in session.params_for(TICKERS) if p["contract_types"] != "perpetual_futures"]
    assert len(chain_calls) == 1


def test_as_of_run_stops_at_the_given_time_and_skips_options(monkeypatch, capsys):
    session, out = run_scan(monkeypatch, capsys, ["--time", "2026-11-20 10:00"])

    assert "BACKTEST" in out and "Asia/Kolkata" in out and "Error" not in out
    assert all(p["contract_types"] == "perpetual_futures" for p in session.params_for(TICKERS))
    # 10:00 IST is 04:30 UTC
    expected = int(datetime(2026, 11, 20, 4, 30, tzinfo=timezone.utc).timestamp())
    assert {p["end"] for p in session.params_for(CANDLES)} == {expected}


def test_flat_candles_give_a_row_without_levels(monkeypatch, capsys):
    _, out = run_scan(monkeypatch, capsys, ["--time", "2026-11-20 10:00"], candles=flat)

    assert "Error" not in out and "division" not in out
    assert "BTCUSD" in out and "E:" not in out


def test_a_symbol_whose_candles_fail_is_skipped_not_fatal(monkeypatch, capsys):
    def btc_only(params):
        if params["symbol"] != "BTCUSD":
            return {"success": False, "error": "unavailable"}
        return rising(params)

    _, out = run_scan(monkeypatch, capsys, candles=btc_only)
    assert "XRPUSD" in out and "No Data" in out and "unavailable" in out
    assert "Error" not in out
