# delta-exchange-scanner

[![CI](https://github.com/git-sagarsh/delta-exchange-scanner/actions/workflows/ci.yml/badge.svg)](https://github.com/git-sagarsh/delta-exchange-scanner/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/git-sagarsh/delta-exchange-scanner)](https://github.com/git-sagarsh/delta-exchange-scanner/releases)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

A terminal scanner for crypto perpetual futures on [Delta Exchange India](https://www.delta.exchange/).
One command, one row per contract: which way the 5m, 15m, 1h and 4h trends point, whether there is
a setup, and where the entry, stop and target would sit.

**No API key, no account, nothing to configure.** It reads public market data and cannot place an
order.

![A scan of nine perpetuals: signal, context, trend arrows, metrics and trade levels for each](docs/scan.svg)

## What it looks at

- **Four timeframes at once**: trend on 5m, 15m, 1h and 4h, and how they line up.
- **Fair value gaps and liquidity sweeps** on the entry timeframe, the two smart-money-concepts
  (SMC / ICT) patterns people usually mark by hand.
- **Option open interest**: put/call ratio and the strikes holding the most call and put OI, for
  the underlyings that have a chain (BTC and ETH).
- **Stretch filters**: z-score and distance from VWAP, so it doesn't flag a move that has already
  happened.
- **Replay**: `--time` shows what the scan said at any past moment, using only candles that had
  closed by then.
- **JSON output** for scripts, alerts and spreadsheets.

## Quick start

Python 3.10 or newer, on Windows, macOS or Linux.

```bash
pip install git+https://github.com/git-sagarsh/delta-exchange-scanner.git
delta-scanner
```

That's it. The first line needs git installed. If you'd rather have the source to edit:

```bash
git clone https://github.com/git-sagarsh/delta-exchange-scanner.git
cd delta-exchange-scanner
pip install -e .
```

A scan of the default nine contracts takes about eight seconds.

## Usage

```bash
delta-scanner                                # scan the built-in watchlist now
delta-scanner --symbols BTCUSD,ETHUSD        # scan your own list
delta-scanner --time "2026-11-20 10:00"      # what the scan showed at that moment
delta-scanner --json > scan.json             # machine-readable
delta-scanner --no-color | tee scan.txt      # plain text
python -m delta_scanner                      # same thing, without the installed command
```

- `--time` is read in `Asia/Kolkata` unless you set `SCANNER_TZ`. A replay runs without the options
  read, because the exchange does not serve a historical option chain and borrowing today's would
  be wrong.
- Symbols are checked against the exchange's live list. A `USDT` spelling is mapped to the `USD`
  contract Delta India lists, and a name it doesn't list is reported, not guessed.
- Colour turns itself off when the output is piped or `NO_COLOR` is set.

<details>
<summary>The same scan as plain text</summary>

```text
$ delta-scanner --time "2026-12-18 21:30"
============================================================================================================================================
DELTA SCANNER 1.5.1  |  as of 2026-12-18 21:30 Asia/Kolkata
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

</details>

### Exit status

| Status | Meaning |
|---|---|
| 0 | At least one symbol was scanned. |
| 1 | Nothing could be scanned: the exchange did not answer, or no name was a listed perpetual. |
| 2 | Bad arguments. |

## Settings

There is no setup step. No API key, no broker login, no `.env` file. The scanner only calls
public endpoints, and there is no code in it that could send an order.

Four optional environment variables change how it runs:

| Variable | Default | What it does |
|---|---|---|
| `DELTA_BASE_URL` | `https://api.india.delta.exchange` | API host. See [Other exchanges](#other-exchanges). |
| `SCANNER_TZ` | `Asia/Kolkata` | Time zone for `--time` and the clock in the header. Any IANA name, such as `Europe/London`. |
| `DELTA_USER_AGENT` | `delta-exchange-scanner/<version>` | Sent with every request. |
| `NO_COLOR` | unset | Any value turns colour off. |

```bash
SCANNER_TZ=UTC delta-scanner --time "2026-11-20 04:30"        # bash, zsh
```

```powershell
$env:SCANNER_TZ = "UTC"; delta-scanner --time "2026-11-20 04:30"   # PowerShell
```

Behind a corporate proxy, the usual `HTTPS_PROXY` variable is honoured.

The watchlist, the timeframes and every threshold are constants in
[`delta_scanner/config.py`](delta_scanner/config.py). Edit them in a cloned copy; a config file is
on the [roadmap](#roadmap).

## Other exchanges

**The scanner works with Delta Exchange only.** It will not read Binance, Bybit, OKX or any other
exchange, because each one has its own API. Pointing `DELTA_BASE_URL` at one of them gives
`no data (HTTP 403 ...)` or similar for every symbol and exit status 1.

What does work:

- **Delta Exchange global** (`DELTA_BASE_URL=https://api.delta.exchange`). It lists `USDT`
  contracts instead of `USD` ones, and several are thinly traded, so expect flat candles and odd
  readings on the smaller names.
- **Your own candles.** The rules don't care where data comes from. `analyse()` takes four pandas
  frames with `open`, `high`, `low`, `close` and `volume` columns, oldest row first, closed candles
  only:

  ```python
  from delta_scanner.signals import analyse

  setup = analyse("BTCUSDT", {"ltf": df_5m, "mtf": df_15m, "pri": df_1h, "htf": df_4h})
  print(setup.signal, setup.quality, setup.entry, setup.stop, setup.target)
  ```

  Give it at least 20 rows per frame; 300 for the 5m frame matches what the scanner uses.

A built-in Binance source is tracked in [#20](https://github.com/git-sagarsh/delta-exchange-scanner/issues/20).

## From Python

```python
from delta_scanner.client import DeltaClient
from delta_scanner.scanner import Skipped, scan

for item in scan(DeltaClient(), names=["BTCUSD", "SOLUSD"]):
    if isinstance(item, Skipped):
        print(item.symbol, "skipped:", item.reason)
    elif item.side != "NONE":
        print(item.symbol, item.signal, item.quality, item.entry, item.stop, item.target)
```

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

The **option read** only exists for underlyings with a listed chain. It scores three things: the
put/call open-interest ratio, whether price and positioning are building in the same direction,
and whether spot is within 1% of the strike holding the most put or call open interest.

All of this lives in [`delta_scanner/signals.py`](delta_scanner/signals.py) and
[`delta_scanner/options.py`](delta_scanner/options.py).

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

A [built-in backtest](https://github.com/git-sagarsh/delta-exchange-scanner/issues/19),
so anyone can check this for themselves, is on the roadmap.

## Troubleshooting

| You see | What it means |
|---|---|
| `no reply from https://... (ConnectionError)` | The exchange could not be reached. Check the connection, any VPN or proxy, and `DELTA_BASE_URL` if you set it. |
| `not a listed perpetual` | The exchange has no perpetual by that name. Delta India names look like `BTCUSD`. |
| `no data (HTTP 4xx ...)` | The host answered but refused the request. Usually `DELTA_BASE_URL` points somewhere that isn't Delta. |
| `SCANNER_TZ is '...', which is not a time zone name` | Use an IANA name such as `Asia/Kolkata` or `UTC`. |
| `^ v -` instead of arrows | The terminal can't print the arrow characters. Nothing is wrong. |
| `delta-scanner: command not found` | pip's scripts folder isn't on `PATH`. Run `python -m delta_scanner` instead. |

I have only run it from India. If the API answers differently from where you are, please
[open an issue](https://github.com/git-sagarsh/delta-exchange-scanner/issues/new/choose).

## Roadmap

Open for anyone to pick up. The first three are small and marked
[good first issue](https://github.com/git-sagarsh/delta-exchange-scanner/labels/good%20first%20issue).

- [`--watch`: rescan every N minutes](https://github.com/git-sagarsh/delta-exchange-scanner/issues/21)
- [`--csv` output](https://github.com/git-sagarsh/delta-exchange-scanner/issues/22)
- [`--all`: scan every listed perpetual](https://github.com/git-sagarsh/delta-exchange-scanner/issues/23)
- [Backtest command](https://github.com/git-sagarsh/delta-exchange-scanner/issues/19)
- [Candles from other exchanges, Binance first](https://github.com/git-sagarsh/delta-exchange-scanner/issues/20)
- [Fetch several symbols at once](https://github.com/git-sagarsh/delta-exchange-scanner/issues/18)
- [Watchlist and thresholds from a config file](https://github.com/git-sagarsh/delta-exchange-scanner/issues/24)
- [Publish to PyPI](https://github.com/git-sagarsh/delta-exchange-scanner/issues/25)

## Contributing

Pull requests are welcome, small ones especially. [CONTRIBUTING.md](CONTRIBUTING.md) has the
details; the short version:

```bash
pip install -e ".[dev]"
pytest
ruff check .
```

The tests never touch the network, so they run anywhere in about a second. Questions and ideas go
in [Discussions](https://github.com/git-sagarsh/delta-exchange-scanner/discussions).

If the scanner is useful to you, a star helps other Delta traders find it.

## Disclaimer

This is a personal project. It is not affiliated with or endorsed by Delta Exchange. Nothing it
prints is financial advice; crypto derivatives are leveraged and you can lose more than you expect.

## License

[MIT](LICENSE)
