"""The whole scan from the command line, run against a fake Delta API."""
import json
from datetime import datetime, timezone

import pytest
import requests

from delta_scanner import cli, config, market
from delta_scanner.client import DeltaClient
from tests.fakes import FakeReply, FakeSession, ok, option_tickers, rising_candles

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


def run_scan(monkeypatch, capsys, argv=(), candles=rising, chain=tickers):
    session = FakeSession({CANDLES: candles, TICKERS: chain})
    monkeypatch.setattr(cli, "DeltaClient", lambda: DeltaClient(session=session, backoff=0))
    monkeypatch.setattr(config, "WATCHLIST", ["BTCUSD", "XRPUSDT", "FOOUSD"])
    assert cli.main(list(argv)) == 0
    return session, capsys.readouterr().out


def test_live_scan_resolves_names_and_reads_the_option_chain(monkeypatch, capsys):
    session, out = run_scan(monkeypatch, capsys)

    assert "FOOUSD    not a listed perpetual" in out
    assert "no data" not in out
    assert {p["symbol"] for p in session.params_for(CANDLES)} == {"BTCUSD", "XRPUSD"}
    # one chain call covers every symbol
    chain_calls = [p for p in session.params_for(TICKERS) if p["contract_types"] != "perpetual_futures"]
    assert len(chain_calls) == 1


def test_as_of_run_stops_at_the_given_time_and_skips_options(monkeypatch, capsys):
    session, out = run_scan(monkeypatch, capsys, ["--time", "2026-11-20 10:00"])

    assert "as of 2026-11-20 10:00 Asia/Kolkata" in out
    assert all(p["contract_types"] == "perpetual_futures" for p in session.params_for(TICKERS))
    # 10:00 IST is 04:30 UTC
    expected = int(datetime(2026, 11, 20, 4, 30, tzinfo=timezone.utc).timestamp())
    assert {p["end"] for p in session.params_for(CANDLES)} == {expected}


def test_flat_candles_give_a_row_without_levels(monkeypatch, capsys):
    _, out = run_scan(monkeypatch, capsys, ["--time", "2026-11-20 10:00"], candles=flat)
    btc = next(line for line in out.splitlines() if line.startswith("BTCUSD"))
    assert "E:" not in btc and btc.rstrip().endswith("| -")


def test_a_symbol_whose_candles_fail_is_skipped_not_fatal(monkeypatch, capsys):
    def btc_only(params):
        if params["symbol"] != "BTCUSD":
            return {"success": False, "error": "unavailable"}
        return rising(params)

    _, out = run_scan(monkeypatch, capsys, candles=btc_only)
    assert "XRPUSD    no data" in out and "unavailable" in out
    assert any(line.startswith("BTCUSD") and "Z:" in line for line in out.splitlines())


def test_scan_carries_on_without_the_option_chain(monkeypatch, capsys, caplog):
    def no_chain(params):
        if params.get("contract_types") == "perpetual_futures":
            return tickers(params)
        return FakeReply({}, status=404)

    _, out = run_scan(monkeypatch, capsys, chain=no_chain)
    assert "option chain" in caplog.text
    assert any(line.startswith("BTCUSD") and "O:N" in line for line in out.splitlines())


def test_a_malformed_time_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--time", "yesterday"])
    assert exit_info.value.code == 2
    assert "YYYY-MM-DD HH:MM" in capsys.readouterr().err


def test_symbols_option_replaces_the_watchlist(monkeypatch, capsys):
    session, out = run_scan(monkeypatch, capsys, ["--symbols", "xrpusd, BTCUSD"])
    assert [p["symbol"] for p in session.params_for(CANDLES)][::4] == ["XRPUSD", "BTCUSD"]
    assert "FOOUSD" not in out


def test_json_output(monkeypatch, capsys):
    _, out = run_scan(monkeypatch, capsys, ["--json"])
    data = json.loads(out)

    assert data["as_of"] is None
    assert data["skipped"] == [{"symbol": "FOOUSD", "reason": "not a listed perpetual"}]
    assert [s["symbol"] for s in data["setups"]] == ["BTCUSD", "XRPUSD"]
    btc = data["setups"][0]
    assert set(btc["trends"]) == {"ltf", "mtf", "pri", "htf"}
    assert btc["option_read"]["call_wall"] == 72000.0
    assert data["setups"][1]["option_read"] is None          # no XRP chain in the fake


def test_version(capsys):
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.startswith("delta-scanner ")


def test_colour_is_off_when_asked_or_when_not_a_terminal(monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: True, raising=False)
    assert cli._use_color(cli.parse_args([]))
    assert not cli._use_color(cli.parse_args(["--no-color"]))

    monkeypatch.setenv("NO_COLOR", "1")
    assert not cli._use_color(cli.parse_args([]))

    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setattr(cli.sys.stdout, "isatty", lambda: False, raising=False)
    assert not cli._use_color(cli.parse_args([]))


def dead(params):
    raise requests.ConnectionError("refused")


def test_an_unreachable_exchange_is_one_error_line_and_exit_1(monkeypatch, capsys):
    session = FakeSession({CANDLES: dead, TICKERS: dead})
    monkeypatch.setattr(cli, "DeltaClient", lambda: DeltaClient(session=session, backoff=0))

    assert cli.main([]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "no reply from" in captured.err and "DELTA_BASE_URL" in captured.err
    # gave up after the first request's retries, not once per symbol
    assert len(session.calls) == 3


def test_losing_the_exchange_mid_scan_stops_the_scan(monkeypatch, capsys):
    def btc_then_dead(params):
        if params["symbol"] != "BTCUSD":
            raise requests.ConnectionError("reset")
        return rising(params)

    session = FakeSession({CANDLES: btc_then_dead, TICKERS: tickers})
    monkeypatch.setattr(cli, "DeltaClient", lambda: DeltaClient(session=session, backoff=0))
    monkeypatch.setattr(config, "WATCHLIST", ["BTCUSD", "XRPUSD"])

    assert cli.main([]) == 1
    captured = capsys.readouterr()
    assert any(line.startswith("BTCUSD") for line in captured.out.splitlines())
    assert "no reply from" in captured.err


def test_exit_status_is_1_when_nothing_could_be_scanned(monkeypatch, capsys):
    session = FakeSession({CANDLES: rising, TICKERS: tickers})
    monkeypatch.setattr(cli, "DeltaClient", lambda: DeltaClient(session=session, backoff=0))

    assert cli.main(["--symbols", "FOOUSD"]) == 1
    assert "FOOUSD    not a listed perpetual" in capsys.readouterr().out


def test_a_bad_time_zone_setting_is_explained(monkeypatch):
    monkeypatch.setattr(config, "TIMEZONE", "Mars/Olympus")
    with pytest.raises(SystemExit, match="SCANNER_TZ is 'Mars/Olympus'"):
        cli.main([])
