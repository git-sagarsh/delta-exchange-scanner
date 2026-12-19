"""Runs a scan: fetch each symbol's candles and hand them to signals.analyse."""
import logging
from dataclasses import dataclass

from delta_scanner import config, market, options, signals
from delta_scanner.client import DeltaAPIError, DeltaUnreachable

log = logging.getLogger(__name__)


@dataclass
class Skipped:
    symbol: str
    reason: str


def resolve_watchlist(client, names):
    """Split `names` into the symbols the exchange lists and the names it doesn't know."""
    try:
        listed = market.perpetual_symbols(client)
    except DeltaUnreachable:
        raise
    except DeltaAPIError as exc:
        log.warning("could not read the perpetual list (%s); using the watchlist as written", exc)
        listed = set()

    symbols, unknown = [], []
    for name in names:
        symbol = market.resolve_symbol(name, listed)
        if symbol is None:
            unknown.append(name)
        elif symbol not in symbols:
            symbols.append(symbol)
    return symbols, unknown


def _option_tickers(client):
    try:
        return options.fetch_option_tickers(client)
    except DeltaUnreachable:
        raise
    except DeltaAPIError as exc:
        log.warning("could not read the option chain (%s); scanning without it", exc)
        return []


def scan(client, names=None, as_of=None):
    """Yield a Setup for each symbol that could be read and a Skipped for each that could not.

    `as_of` (epoch seconds) replays the scan at a past moment, using only candles that had
    closed by then. The exchange serves no historical option chain, so an as-of scan runs
    without the options read rather than borrowing today's.

    Raises DeltaUnreachable if the exchange stops answering. Carrying on would only repeat
    the same timeout for every remaining symbol.
    """
    symbols, unknown = resolve_watchlist(client, names or config.WATCHLIST)
    for name in unknown:
        yield Skipped(name, "not a listed perpetual")

    tickers = None
    for symbol in symbols:
        try:
            frames = {
                role: market.fetch_candles(client, symbol, resolution, count, as_of)
                for role, (resolution, count) in config.TIMEFRAMES.items()
            }
        except DeltaUnreachable:
            raise
        except DeltaAPIError as exc:
            yield Skipped(symbol, f"no data ({exc})")
            continue
        if frames["ltf"].empty or frames["pri"].empty:
            yield Skipped(symbol, "no closed candles yet")
            continue

        option_read = None
        if as_of is None:
            if tickers is None:
                tickers = _option_tickers(client)
            last = frames["ltf"].iloc[-1]
            change = (last["close"] - last["open"]) / last["open"]
            option_read = options.read_options(tickers, market.base_asset(symbol), last["close"], change)

        yield signals.analyse(symbol, frames, option_read)
