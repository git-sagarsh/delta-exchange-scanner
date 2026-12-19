"""The whole scan against a fake Delta India API: names resolve against the perpetual list, every timeframe is fetched by `time`,
BTC reaches the options leg (it was mangled to 'BC'), and a backtest never reads the live option chain."""
import sys
from datetime import datetime, timezone

import scan_crypto
from src import delta_data as dd
from src import delta_options as do
from tests.test_delta_api_contract import _Session, _candles, _tickers

H = 3600


def _routes(now):
    def candles(p):
        step = dd.RESOLUTION_MINUTES[p["resolution"]] * 60
        n = (p["end"] - p["start"]) // step
        return {"success": True, "result": _candles(p["start"], n, step)}

    def tickers(p):
        if p.get("contract_types") == "perpetual_futures":
            return {"success": True, "result": [{"symbol": "BTCUSD"}, {"symbol": "XRPUSD"}]}
        return {"success": True, "result": _tickers()}
    return {"/v2/history/candles": candles, "/v2/tickers": tickers}


def _run(monkeypatch, capsys, argv):
    s = _Session(_routes(0))
    monkeypatch.setattr(scan_crypto, "DeltaDataFetcher", lambda: dd.DeltaDataFetcher(session=s))
    monkeypatch.setattr(scan_crypto, "DeltaOptionsAnalyzer", lambda: do.DeltaOptionsAnalyzer(session=s))
    monkeypatch.setattr(scan_crypto.ScannerConfig, "WATCHLIST", ["BTCUSD", "XRPUSDT", "FOOUSD"])
    monkeypatch.setattr(sys, "argv", ["scan_crypto.py", *argv])
    scan_crypto.run_fractal_scan()
    return s, capsys.readouterr().out


def test_live_scan_resolves_names_and_reads_the_btc_chain(monkeypatch, capsys):
    s, out = _run(monkeypatch, capsys, [])
    assert "FOOUSD" in out and "not listed on Delta India" in out
    assert "Error" not in out and "No Data" not in out
    syms = {c[1].get("symbol") for c in s.calls if c[0].endswith("/v2/history/candles")}
    assert syms == {"BTCUSD", "XRPUSD"}
    assert any(c[1].get("contract_types") == "call_options,put_options" for c in s.calls)


def test_backtest_uses_closed_candles_and_no_live_chain(monkeypatch, capsys):
    s, out = _run(monkeypatch, capsys, ["--time", "2026-11-20 10:00"])
    assert "BACKTEST" in out and "Asia/Kolkata" in out and "Error" not in out
    assert not any(c[1].get("contract_types") == "call_options,put_options" for c in s.calls)
    ends = {c[1]["end"] for c in s.calls if c[0].endswith("/v2/history/candles")}
    assert ends == {int(datetime(2026, 11, 20, 4, 30, tzinfo=timezone.utc).timestamp())}       # 10:00 IST = 04:30 UTC
