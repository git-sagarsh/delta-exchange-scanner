import io
import re

import pytest

from delta_scanner import report
from delta_scanner.signals import Setup

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def setup(**overrides):
    values = dict(
        symbol="BTCUSD", signal="IMPULSE_BUY", side="BUY", context="GO", quality=85, trends=(1, 1, 1, -1),
        price=67000.0, z_score=1.2, rel_volume=1.8, adx=31.4, hurst=0.62, pressure=0.7, options="B+",
        entry=67000.0, stop=66500.0, target=68250.0, risk_pct=5.0,
    )
    values.update(overrides)
    return Setup(**values)


def neutral():
    return setup(symbol="XRPUSD", signal="NEUTRAL", side="NONE", context="WAIT", quality=55,
                 entry=None, stop=None, target=None, risk_pct=0.0)


def render(color, *calls):
    out = io.StringIO()
    console = report.Console(color=color, out=out)
    for method, *args in calls:
        getattr(console, method)(*args)
    return out.getvalue().splitlines()


def test_short_signal():
    assert report.short_signal("IMPULSE_BUY") == "IMP_BUY"
    assert report.short_signal("INTRADAY_SELL") == "DAY_SELL"
    assert report.short_signal("RESUME_BUY") == "RES_BUY"
    assert report.short_signal("SWEEP_BUY") == "SWEEP_BUY"


def test_levels_and_risk_text():
    assert report.levels_text(setup()) == "E:67000.00 S:66500.00 T:68250.00"
    assert report.risk_text(setup()) == "K:5.0%"
    assert report.levels_text(neutral()) == "-"
    assert report.risk_text(neutral()) == "-"


def test_cheap_coins_keep_enough_decimals_to_tell_the_levels_apart():
    doge = setup(symbol="DOGEUSD", price=0.13254, entry=0.13254, stop=0.13104, target=0.13629)
    assert report.levels_text(doge) == "E:0.13254 S:0.13104 T:0.13629"
    xrp = setup(symbol="XRPUSD", price=2.1375, entry=2.1375, stop=2.1225, target=2.175)
    assert report.levels_text(xrp) == "E:2.1375 S:2.1225 T:2.1750"


@pytest.mark.parametrize("price, decimals", [
    (67000, 2), (999.5, 2), (67.12, 3), (2.1375, 4), (0.13254, 5), (0.0000213, 9), (0, 2),
])
def test_price_decimals(price, decimals):
    assert report.price_decimals(price) == decimals


def test_row_content():
    (line,) = render(False, ("row", setup()))
    assert line.startswith("BTCUSD    IMP_BUY     GO")
    assert "▲ ▲ ▲ ▼" in line
    assert "Z:1.2 V:1.8 A:31 H:0.62 P:0.70 O:B+" in line
    assert "E:67000.00 S:66500.00 T:68250.00" in line and line.rstrip().endswith("K:5.0%")


def test_columns_line_up_under_the_header():
    lines = render(False, ("header", "title"), ("row", setup()), ("row", neutral()))
    header, rows = lines[3], lines[5:]
    bars = [i for i, ch in enumerate(header) if ch == "|" and header[i - 1] == " "][-3:]
    for line in rows:
        assert [line[i] for i in bars] == ["|", "|", "|"]


def test_colour_only_adds_escape_codes():
    plain = render(False, ("header", "title"), ("row", setup()), ("footer", [setup(), neutral()]))
    coloured = render(True, ("header", "title"), ("row", setup()), ("footer", [setup(), neutral()]))
    assert coloured != plain
    assert [ANSI.sub("", line) for line in coloured] == plain


def test_footer_lists_the_best_setups_and_what_can_be_sized():
    text = "\n".join(render(False, ("footer", [setup(), setup(symbol="ETHUSD", quality=60), neutral()])))
    best, sizing = text.split("Sizing")
    assert "BTCUSD" in best and "ETHUSD" not in best and "XRPUSD" not in best
    assert "BTCUSD" in sizing and "ETHUSD" in sizing and "XRPUSD" not in sizing


def test_footer_with_nothing_to_show():
    text = "\n".join(render(False, ("footer", [neutral()])))
    assert "none" in text and "nothing to size" in text


def test_note_for_a_skipped_symbol():
    (line,) = render(False, ("note", "FOOUSD", "not listed on Delta India"))
    assert line == "FOOUSD    not listed on Delta India"


def test_arrows_fall_back_to_ascii_on_a_legacy_code_page():
    raw = io.BytesIO()
    out = io.TextIOWrapper(raw, encoding="cp1252")
    report.Console(color=False, out=out).row(setup())
    out.flush()
    assert b" ^ ^ ^ v " in raw.getvalue()
