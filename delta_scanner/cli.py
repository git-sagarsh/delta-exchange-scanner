"""Command line entry point."""
import argparse
import logging
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from delta_scanner import __version__, config
from delta_scanner.client import DeltaClient
from delta_scanner.report import Console
from delta_scanner.scanner import Skipped, scan

_TIME_FORMAT = "%Y-%m-%d %H:%M"


def _moment(text):
    """'2026-11-20 10:00' in the scanner's time zone -> epoch seconds."""
    try:
        naive = datetime.strptime(text, _TIME_FORMAT)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected 'YYYY-MM-DD HH:MM', got {text!r}") from None
    return int(naive.replace(tzinfo=ZoneInfo(config.TIMEZONE)).timestamp())


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="delta-scanner",
        description="Multi-timeframe scanner for Delta Exchange India perpetuals.",
    )
    parser.add_argument(
        "--time", dest="as_of", type=_moment, metavar="'YYYY-MM-DD HH:MM'",
        help=f"scan as of a past moment ({config.TIMEZONE} time), using only candles closed by then",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

    zone = ZoneInfo(config.TIMEZONE)
    if args.as_of is None:
        when = datetime.now(zone).strftime("%H:%M %Z")
    else:
        when = f"as of {datetime.fromtimestamp(args.as_of, zone).strftime(_TIME_FORMAT)} {config.TIMEZONE}"

    console = Console(color=sys.stdout.isatty())
    console.header(f"DELTA SCANNER {__version__}  |  {when}")
    setups = []
    for item in scan(DeltaClient(), as_of=args.as_of):
        if isinstance(item, Skipped):
            console.note(item.symbol, item.reason)
        else:
            setups.append(item)
            console.row(item)
    console.footer(setups)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
