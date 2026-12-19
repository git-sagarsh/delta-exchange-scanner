"""Prints a scan as a table, one row per symbol, with a short summary underneath."""
import math
import re
import sys

from delta_scanner import config

_ANSI = re.compile(r"\x1b\[[0-9;]*m")
_CODES = {
    "red": "\033[91m", "green": "\033[92m", "yellow": "\033[93m", "cyan": "\033[96m",
    "bold": "\033[1m", "dim": "\033[2m",
}
_RESET = "\033[0m"

# The last three columns are set off with a bar.
_COLUMNS = (
    ("SYMBOL", 9), ("SIGNAL", 11), ("CONTEXT", 11), ("L|M|P|H", 9), ("Q", 3),
    ("METRICS (Z/V/A/H/P/O)", 43), ("TRADE LEVELS", 35), ("RISK", 6),
)
_BARRED = 3
_ARROWS = {1: ("▲", "green"), -1: ("▼", "red"), 0: ("▬", "dim")}
_PLAIN_ARROWS = {1: ("^", "green"), -1: ("v", "red"), 0: ("-", "dim")}
_SHORT = {"IMPULSE": "IMP", "INTRADAY": "DAY", "RESUME": "RES"}

HIGH_QUALITY = 75


def short_signal(signal):
    """IMPULSE_BUY -> IMP_BUY, so the column stays narrow."""
    for long, short in _SHORT.items():
        signal = signal.replace(long, short)
    return signal


def price_decimals(price):
    """Decimals needed to show five significant digits, and never fewer than two.

    67000 -> 2, 2.1375 -> 4, 0.13254 -> 5. Two decimals is fine for BTC and useless for DOGE.
    """
    if not price > 0:
        return 2
    return min(max(2, 4 - math.floor(math.log10(price))), 10)


def levels_text(setup):
    if not setup.has_levels:
        return "-"
    d = price_decimals(setup.entry)
    return f"E:{setup.entry:.{d}f} S:{setup.stop:.{d}f} T:{setup.target:.{d}f}"


def risk_text(setup):
    return f"K:{setup.risk_pct:.1f}%" if setup.has_levels else "-"


def _pad(text, width):
    """Left-justify to `width` visible characters; colour codes don't count."""
    visible = len(_ANSI.sub("", text))
    return text + " " * max(0, width - visible)


class Console:
    def __init__(self, color=True, out=None):
        self.color = color
        self.out = out or sys.stdout
        self.width = sum(w for _, w in _COLUMNS) + len(_COLUMNS) - 1 + 2 * _BARRED
        self.arrows = _ARROWS if self._can_print("▲▼▬") else _PLAIN_ARROWS

    def _can_print(self, text):
        # A Windows console on a legacy code page cannot encode the arrow glyphs.
        try:
            text.encode(getattr(self.out, "encoding", None) or "utf-8")
        except (UnicodeEncodeError, LookupError):
            return False
        return True

    def paint(self, text, *styles):
        if not self.color or not styles:
            return str(text)
        return "".join(_CODES[s] for s in styles) + str(text) + _RESET

    def line(self, text=""):
        print(text, file=self.out)

    def _join(self, cells):
        padded = [_pad(cell, width) for cell, (_, width) in zip(cells, _COLUMNS, strict=True)]
        plain, barred = padded[:-_BARRED], padded[-_BARRED:]
        return " | ".join([" ".join(plain)] + barred)

    def header(self, title):
        rule = self.paint("=" * self.width, "bold")
        self.line(rule)
        self.line(self.paint(title, "bold", "cyan"))
        self.line(rule)
        self.line(self.paint(self._join([name for name, _ in _COLUMNS]), "bold"))
        self.line(self.paint("-" * self.width, "dim"))

    def note(self, symbol, text):
        """A symbol that could not be scanned."""
        self.line(f"{symbol:<9} {self.paint(text, 'dim')}")

    def row(self, setup):
        signal = short_signal(setup.signal)
        signal_style = {"BUY": "green", "SELL": "red"}.get(setup.side, "dim")
        if "FVG" in setup.context or "GRAB" in setup.context:
            context = self.paint(setup.context, "yellow")
        elif "DRIVE" in setup.context:
            context = self.paint(setup.context, "cyan")
        else:
            context = setup.context

        arrows = " " + " ".join(self.paint(*self.arrows[t]) for t in setup.trends)
        self.line(self._join([
            setup.symbol, self.paint(signal, signal_style), context, arrows, str(setup.quality),
            self._metrics(setup), levels_text(setup), risk_text(setup),
        ]))

    def _metrics(self, s):
        def mark(text, good, bad=False):
            return self.paint(text, "green" if good else "red" if bad else "dim")

        return " ".join([
            "Z:" + mark(f"{s.z_score:.1f}", abs(s.z_score) > 2.0),
            "V:" + mark(f"{s.rel_volume:.1f}", s.rel_volume > 1.5),
            "A:" + mark(str(int(s.adx)), s.adx > 25),
            "H:" + mark(f"{s.hurst:.2f}", s.hurst > 0.60, s.hurst < 0.45),
            "P:" + mark(f"{s.pressure:.2f}", s.pressure > 0.65, s.pressure < 0.35),
            "O:" + mark(s.options, "B" in s.options, "S" in s.options),
        ])

    def footer(self, setups):
        self.line(self.paint("=" * self.width, "bold"))
        self.line()

        self.line(self.paint(f"Best setups (quality {HIGH_QUALITY}+):", "bold"))
        best = [s for s in setups if s.side != "NONE" and s.quality >= HIGH_QUALITY]
        for s in best:
            symbol = self.paint(f"{s.symbol:<9}", "green" if s.side == "BUY" else "red")
            self.line(f"  {symbol} {short_signal(s.signal)} [{s.context}], quality {s.quality}")
        if not best:
            self.line("  " + self.paint("none", "dim"))

        cap = config.MAX_RISK_PCT
        self.line()
        self.line(self.paint(f"Sizing (quarter-Kelly on an assumed win rate, capped at {cap:g}%):", "bold"))
        sized = [s for s in setups if s.has_levels]
        for s in sized:
            symbol = self.paint(f"{s.symbol:<9}", "green" if s.side == "BUY" else "red")
            self.line(f"  {symbol} risk {s.risk_pct:.1f}% of capital, entry {s.entry:.{price_decimals(s.entry)}f}")
        if not sized:
            self.line("  " + self.paint("nothing to size", "dim"))
