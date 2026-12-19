"""Command line entry point."""
import argparse
import json
import logging
import os
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from itertools import chain
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from delta_scanner import __version__, config
from delta_scanner.client import DeltaClient, DeltaUnreachable
from delta_scanner.report import Console
from delta_scanner.scanner import Skipped, scan
from delta_scanner.signals import ROLES

_TIME_FORMAT = "%Y-%m-%d %H:%M"


def _moment(text):
    """'2026-11-20 10:00' in the scanner's time zone -> epoch seconds."""
    try:
        naive = datetime.strptime(text, _TIME_FORMAT)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected 'YYYY-MM-DD HH:MM', got {text!r}") from None
    return int(naive.replace(tzinfo=ZoneInfo(config.TIMEZONE)).timestamp())


def _symbols(text):
    """'btcusd, ETHUSD' -> ['BTCUSD', 'ETHUSD']"""
    names = [name.strip().upper() for name in text.split(",") if name.strip()]
    if not names:
        raise argparse.ArgumentTypeError("expected at least one symbol")
    return names


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="delta-scanner",
        description="Multi-timeframe scanner for Delta Exchange India perpetuals.",
    )
    parser.add_argument(
        "--symbols", type=_symbols, metavar="BTCUSD,ETHUSD",
        help="perpetuals to scan, comma separated (default: the built-in watchlist)",
    )
    parser.add_argument(
        "--time", dest="as_of", type=_moment, metavar="'YYYY-MM-DD HH:MM'",
        help=f"scan as of a past moment ({config.TIMEZONE} time), using only candles closed by then",
    )
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    parser.add_argument(
        "--no-color", action="store_true",
        help="plain text (also the default when piped or when NO_COLOR is set)",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args(argv)


def _use_color(args):
    return not args.no_color and "NO_COLOR" not in os.environ and sys.stdout.isatty()


def _enable_windows_colors():
    """Older Windows consoles print colour codes as garbage until virtual terminal mode is on."""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)                 # stdout
        mode = ctypes.c_ulong()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except (AttributeError, OSError):
        pass


def _check_time_zone():
    try:
        ZoneInfo(config.TIMEZONE)
    except (ZoneInfoNotFoundError, ValueError):
        raise SystemExit(
            f"delta-scanner: SCANNER_TZ is {config.TIMEZONE!r}, which is not a time zone name like Asia/Kolkata"
        ) from None


def _print_table(results, as_of, color):
    """Print the table as rows arrive. Returns how many symbols were scanned."""
    # Read the first result before printing anything, so a dead connection gives one
    # error line and not an empty table.
    first = next(results, None)
    results = chain([] if first is None else [first], results)

    zone = ZoneInfo(config.TIMEZONE)
    if as_of is None:
        when = datetime.now(zone).strftime("%H:%M %Z")
    else:
        when = f"as of {datetime.fromtimestamp(as_of, zone).strftime(_TIME_FORMAT)} {config.TIMEZONE}"

    if color:
        _enable_windows_colors()
    console = Console(color=color)
    console.header(f"DELTA SCANNER {__version__}  |  {when}")
    setups = []
    for item in results:
        if isinstance(item, Skipped):
            console.note(item.symbol, item.reason)
        else:
            setups.append(item)
            console.row(item)
    console.footer(setups)
    return len(setups)


def _print_json(results, as_of):
    setups, skipped = [], []
    for item in results:
        if isinstance(item, Skipped):
            skipped.append(asdict(item))
        else:
            row = asdict(item)
            row["trends"] = dict(zip(ROLES, item.trends, strict=True))
            setups.append(row)
    print(json.dumps({
        "version": __version__,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "as_of": as_of,
        "setups": setups,
        "skipped": skipped,
    }, indent=2))
    return len(setups)


def main(argv=None):
    """Exit status: 0 if at least one symbol was scanned, 1 if none was, 2 for bad arguments."""
    _check_time_zone()
    args = parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")

    results = scan(DeltaClient(), names=args.symbols, as_of=args.as_of)
    try:
        if args.json:
            scanned = _print_json(results, args.as_of)
        else:
            scanned = _print_table(results, args.as_of, _use_color(args))
    except DeltaUnreachable as exc:
        print(f"delta-scanner: {exc}. Check your connection, and DELTA_BASE_URL if you set it.", file=sys.stderr)
        return 1
    return 0 if scanned else 1


if __name__ == "__main__":
    raise SystemExit(main())
