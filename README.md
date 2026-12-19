# delta-exchange-scanner

[![CI](https://github.com/git-sagarsh/delta-exchange-scanner/actions/workflows/ci.yml/badge.svg)](https://github.com/git-sagarsh/delta-exchange-scanner/actions/workflows/ci.yml)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A command-line scanner for crypto perpetual futures on [Delta Exchange India](https://www.delta.exchange/).
It reads four timeframes per symbol (5m, 15m, 1h, 4h), checks how the trends line up, looks for
fair value gaps and liquidity sweeps on the entry timeframe, reads the option chain's open interest
where there is one, and prints one row per symbol.

It uses public market data only. There is no API key, no account and no order placement anywhere in
the code.

```text
$ delta-scanner --time "2026-12-18 21:30"
============================================================================================================================================
DELTA SCANNER 1.5.0  |  as of 2026-12-18 21:30 Asia/Kolkata
============================================================================================================================================
SYMBOL    SIGNAL      CONTEXT     L|M|P|H   Q   | METRICS (Z/V/A/H/P/O)                       | TRADE LEVELS                        | RISK
--------------------------------------------------------------------------------------------------------------------------------------------
BTCUSD    IMP_BUY     OHL_DRIVE    ▲ ▲ ▲ ▲  99  | Z:1.6 V:0.9 A:40 H:0.58 P:0.95 O:N          | E:45354.00 S:44981.73 T:46284.67    | K:5.0%
ETHUSD    NEUTRAL     VWAP_FAR     ▲ ▲ ▲ ▲  65  | Z:1.9 V:1.4 A:48 H:0.45 P:0.97 O:N          | -                                   | -
XRPUSD    IMP_BUY     OHL_DRIVE    ▲ ▲ ▲ ▲  99  | Z:1.5 V:1.4 A:41 H:0.61 P:1.00 O:N          | E:0.76680 S:0.76114 T:0.78094       | K:5.0%
BNBUSD    IMP_BUY     OHL_DRIVE    ▲ ▲ ▲ ▲  99  | Z:1.7 V:0.1 A:42 H:0.37 P:0.92 O:N          | E:441.81 S:439.72 T:447.03          | K:5.0%
DOGEUSD   NEUTRAL     VWAP_FAR     ▲ ▲ ▲ ▲  60  | Z:1.8 V:1.8 A:37 H:0.67 P:0.97 O:N          | -                                   | -
LTCUSD    IMP_BUY     GO           ▲ ▲ ▲ ▲  90  | Z:0.6 V:0.8 A:24 H:0.57 P:1.00 O:N          | E:40.880 S:40.641 T:41.477          | K:5.0%
AVAXUSD   NEUTRAL     VWAP_FAR     ▲ ▲ ▲ ▲  65  | Z:1.5 V:0.0 A:33 H:0.54 P:0.50 O:N          | -                                   | -
LINKUSD   NEUTRAL     VWAP_FAR     ▲ ▲ ▲ ▲  70  | Z:1.7 V:0.3 A:40 H:0.68 P:1.00 O:N          | -                                   | -
SOLUSD    IMP_BUY     GO           ▲ ▲ ▲ ▲  95  | Z:1.5 V:1.1 A:41 H:0.56 P:0.93 O:N          | E:56.308 S:55.884 T:57.367          | K:5.0%
============================================================================================================================================

Best setups (quality 75+):
  BTCUSD    IMP_BUY [OHL_DRIVE], quality 99
  XRPUSD    IMP_BUY [OHL_DRIVE], quality 99
  BNBUSD    IMP_BUY [OHL_DRIVE], quality 99
  LTCUSD    IMP_BUY [GO], quality 90
  SOLUSD    IMP_BUY [GO], quality 95

Sizing (quarter-Kelly on an assumed win rate, capped at 5%):
  BTCUSD    risk 5.0% of capital, entry 45354.00
  XRPUSD    risk 5.0% of capital, entry 0.76680
  BNBUSD    risk 5.0% of capital, entry 441.81
  LTCUSD    risk 5.0% of capital, entry 40.880
  SOLUSD    risk 5.0% of capital, entry 56.308
```

## Install

Python 3.10 or newer.

```bash
git clone https://github.com/git-sagarsh/delta-exchange-scanner.git
cd delta-exchange-scanner
pip install -e .
```

That gives you a `delta-scanner` command. `python -m delta_scanner` does the same thing.

## Usage

```bash
delta-scanner                                # scan the built-in watchlist now
delta-scanner --symbols BTCUSD,ETHUSD        # scan your own list
delta-scanner --time "2026-11-20 10:00"      # what the scan would have shown at that moment
delta-scanner --json > scan.json             # machine-readable
delta-scanner --no-color | tee scan.txt      # plain text
```

`--time` is read in `Asia/Kolkata` unless you set `SCANNER_TZ`. An as-of scan uses only candles
that had closed by that moment, so it cannot peek at later prices. It runs without the options read,
because the exchange does not serve a historical option chain and borrowing today's would be wrong.

Symbols are checked against the exchange's live perpetual list. A `USDT` spelling is mapped to the
`USD` contract Delta India actually lists, and anything it doesn't list is reported, not guessed.

### From Python

```python
from delta_scanner.client import DeltaClient
from delta_scanner.scanner import Skipped, scan

for item in scan(DeltaClient(), names=["BTCUSD", "SOLUSD"]):
    if isinstance(item, Skipped):
        print(item.symbol, "skipped:", item.reason)
    elif item.side != "NONE":
        print(item.symbol, item.signal, item.quality, item.entry, item.stop, item.target)
```

`delta_scanner.signals.analyse()` is the pure part: give it four candle frames and it returns the
same `Setup` without touching the network, which is what the tests use.

## Reading the table

| Column | Meaning |
|---|---|
| `SIGNAL` | `IMP`, `RES`, `DAY`, `SCALP` or `SWEEP`, with `_BUY` / `_SELL`. `NEUTRAL` when nothing qualifies. |
| `CONTEXT` | Why: `GO` (clean), `FVG_TEST`, `OHL_DRIVE`, `LIQ_GRAB`. Or why not: `WAIT`, `EXTENDED` (z-score too far), `VWAP_FAR`, `OPT_DIV` (options lean the other way). |
| `L\|M\|P\|H` | Trend on the 5m, 15m, 1h and 4h frames: price above or below its 20-candle mean. |
| `Q` | Quality, 0 to 99. Starts at 50 and moves with alignment and confirmation. |
| `Z` | Z-score of the last 5m close against its 20-candle mean. |
| `V` | Last candle's volume relative to the 20-candle average. |
| `A` | ADX(14), Wilder's. |
| `H` | Hurst exponent by rescaled range. Above 0.5 trending, below mean-reverting. |
| `P` | Where the last candle closed in its range: 1.0 at the high, 0.0 at the low. |
| `O` | Option read: `B`/`S` bullish or bearish, `+`/`-` when two of its three readings agree, `N` for none. |
| `TRADE LEVELS` | Entry at the last close, stop 1.5 ATR away, target 2.5 times the stop distance. |
| `RISK` | Quarter-Kelly on an assumed win rate, capped at 5%. See the caveat below. |

## How a signal is made

Each timeframe's trend is up, down, or flat when price sits on the mean. The combination picks
the setup:

| Setup | Trends | Idea |
|---|---|---|
| `IMPULSE` | all four agree | trend continuation |
| `RESUME` | 5m and 4h agree, 1h is against them | a pullback ending |
| `INTRADAY` | 5m, 15m and 1h agree, 4h does not | intraday move against the bigger picture |
| `SCALP` | 5m and 15m agree, 1h is against them | short counter-move |

A setup becomes a signal when:

- the z-score is inside the setup's cap (2.5 for impulse, 2.0 for resume, 1.5 otherwise), so price is not already stretched;
- the last candle closed in the right part of its range, or there is a fair value gap or an open-drive candle in the trade's direction;
- the last hourly close is within 3% of VWAP;
- the option chain does not lean the other way.

A **liquidity sweep** is separate. If the last 5m candle takes out the low of the previous nine,
closes green and leaves a lower wick longer than its body, that is a `SWEEP_BUY` whatever the
trends say (mirrored for sells).

The **option read** only exists for underlyings with a listed chain (BTC and ETH at the time of
writing). It scores three things: the put/call open-interest ratio, whether price and positioning
are building in the same direction, and whether spot is within 1% of the strike holding the most
put or call open interest.

All of this lives in [`delta_scanner/signals.py`](delta_scanner/signals.py) and
[`delta_scanner/options.py`](delta_scanner/options.py), and the thresholds are in
[`delta_scanner/config.py`](delta_scanner/config.py).

## Does it make money?

I don't have evidence that it does, and you should assume it doesn't.

I ran the rules from version 1.4 over Delta's 5-minute history from 2020 to 2026. Before fees they
came out roughly flat, which means that after fees they lose. Version 1.5 fixes a few direction bugs
and has not been through the same test.

So treat this as a screen: a quick way to see which contracts have their timeframes lined up and
where the option open interest sits. Two things in the output deserve extra suspicion:

- **Quality** is a hand-built score. Nothing has shown that an 85 does better than a 60.
- **Risk** uses a made-up win rate (45% at quality 50). With a 2.5R target the 5% cap is reached
  from quality 46 upwards, so in practice it says 5% for almost every signal. It is not a position
  sizing recommendation.

## Configuration

| Variable | Default | |
|---|---|---|
| `DELTA_BASE_URL` | `https://api.india.delta.exchange` | API host. The global host lists different contracts. |
| `SCANNER_TZ` | `Asia/Kolkata` | Time zone for `--time` and the header clock. |
| `DELTA_USER_AGENT` | `delta-exchange-scanner/<version>` | Sent with every request. |
| `NO_COLOR` | unset | Any value turns colour off. |

The watchlist, timeframes and thresholds are constants in `delta_scanner/config.py`.

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check .
```

The tests never touch the network: `tests/fakes.py` stands in for the API. Bug reports and pull
requests are welcome. If a number in the table looks wrong, the output of `--json` for that symbol
is the most useful thing to attach.

## Disclaimer

This is a personal project. It is not affiliated with or endorsed by Delta Exchange. Nothing it
prints is financial advice; crypto derivatives are leveraged and you can lose more than you expect.

## License

[MIT](LICENSE)
