# Changelog

## 1.5.1 - 2026-12-19

### Changed signals

- `RESUME` and `SCALP` need the hourly trend to run against the trade. A flat or unreadable
  hourly trend used to pass, which produced signals on thinly traded contracts.

### Fixed

- With no connection the scan waited through retries for every symbol and then exited 0. It now
  stops at the first request that gets no reply, with one line saying so.
- Exit status is 0 when at least one symbol was scanned, 1 when none was and 2 for bad
  arguments. It was always 0.
- A bad `SCANNER_TZ` is a one-line error, not a traceback.
- `tzdata` is a declared dependency on Windows.

### Added

- CI on Python 3.10 to 3.14, and on macOS.
- README: settings, other exchanges, troubleshooting and a roadmap.

## 1.5.0 - 2026-12-19

### Changed signals

These change what the scanner reports compared with 1.4.

- An open-drive candle only confirms a trade in its own direction. A candle that opened on its
  high and sold off used to count as confirmation for a buy.
- No setup when the 5m trend cannot be read (fewer than 20 candles). It used to be treated as a
  downtrend.
- Price sitting exactly on its 20-candle mean is no trend. It used to be a downtrend.
- A setup held back because price is far from VWAP says `VWAP_FAR` in the context column.

### Fixed

- A symbol whose candles are completely flat (ATR of zero) crashed its row with a division by
  zero. It now shows without trade levels.
- Trade levels for low-priced coins were rounded to two decimals, so entry and stop could print
  as the same number. Levels keep five significant digits.
- A malformed `--time` is a usage error with exit code 2. It used to print a message and exit 0.
- Indicators no longer swallow every exception and return a neutral value.

### Added

- `--symbols`, `--json`, `--no-color` and `--version`.
- `delta-scanner` console command, and `python -m delta_scanner`.
- `scan()` and `analyse()` can be imported and used without the command line.
- Retries with backoff on rate limits, server errors and dropped connections.
- ASCII trend arrows on consoles that cannot print the Unicode ones.
- Tests for the indicators, the rules, the API client and the command line, run in CI on Linux
  and Windows.

### Removed

- pydantic and python-dotenv, which nothing used any more, and three unused indicators.
- Reading API keys from the environment. The scanner only calls public endpoints.

## 1.4.0

- Use the Delta Exchange India host and its USD contract names.
- Use closed candles only, so an as-of scan cannot see later prices.
- Read option open interest from the live chain instead of a placeholder.
