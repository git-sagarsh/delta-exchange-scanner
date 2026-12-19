import pandas as pd
import pytest

from delta_scanner import signals
from delta_scanner.options import OptionRead


def candles(count, step, start=100.0):
    """A steady staircase: each candle opens on the previous close and moves by `step`,
    with half-point wicks either side."""
    rows, price = [], start
    for _ in range(count):
        close = price + step
        rows.append((price, max(price, close) + 0.5, min(price, close) - 0.5, close, 10.0))
        price = close
    return pd.DataFrame(rows, columns=["open", "high", "low", "close", "volume"])


def frames(ltf=0.1, mtf=0.1, pri=0.02, htf=0.1):
    return {"ltf": candles(300, ltf), "mtf": candles(100, mtf), "pri": candles(100, pri), "htf": candles(100, htf)}


def option_read(score):
    return OptionRead(score=score, pcr=1.0, call_wall=0.0, put_wall=0.0, buildup="NONE", contracts=10)


def test_trend():
    assert signals.trend(candles(30, 0.1)) == 1
    assert signals.trend(candles(30, -0.1)) == -1
    assert signals.trend(candles(19, 0.1)) == 0


@pytest.mark.parametrize("trends, kind", [
    ((1, 1, 1, 1), "IMPULSE"),
    ((-1, -1, -1, -1), "IMPULSE"),
    ((1, 1, -1, 1), "RESUME"),
    ((1, -1, -1, 1), "RESUME"),
    ((-1, -1, -1, 1), "INTRADAY"),
    ((1, 1, -1, -1), "SCALP"),
    ((1, -1, 1, -1), None),
])
def test_setup_kind(trends, kind):
    assert signals.setup_kind(trends) == kind


def score(side, alignment, **overrides):
    inputs = dict(fvg=False, sweep=False, drive=False, vwap_ok=True, option_score=0,
                  pressure=0.5, hurst=0.5, adx=10)
    inputs.update(overrides)
    return signals.quality_score(side, alignment, **inputs)


def test_quality_starts_at_50_plus_the_vwap_point():
    assert score("NONE", 0) == 55
    assert score("NONE", 0, vwap_ok=False) == 50


def test_quality_rewards_alignment_and_punishes_fighting_it():
    assert score("BUY", 4) == 80
    assert score("BUY", 2) == 65
    assert score("BUY", 1) == 55
    assert score("BUY", -2) == 35
    assert score("SELL", -4) == 80
    assert score("SELL", 2) == 35


def test_quality_counts_only_confirmation_on_the_trade_side():
    assert score("BUY", 4, option_score=1) == 90
    assert score("BUY", 4, option_score=-1) == 80
    assert score("SELL", -4, option_score=-1) == 90
    assert score("BUY", 4, pressure=0.7) == 90
    assert score("SELL", -4, pressure=0.7) == 80


def test_quality_is_capped():
    everything = score("BUY", 4, fvg=True, sweep=True, drive=True, option_score=1,
                       pressure=0.9, hurst=0.7, adx=40)
    assert everything == 99
    assert score("BUY", -4, vwap_ok=False) == 30


def test_trade_levels():
    assert signals.trade_levels(100.0, 2.0, "BUY") == (100.0, 97.0, 107.5)
    assert signals.trade_levels(100.0, 2.0, "SELL") == (100.0, 103.0, 92.5)
    assert signals.trade_levels(100.0, 0.0, "BUY") is None
    assert signals.trade_levels(100.0, 2.0, "NONE") is None


def test_kelly_risk():
    assert signals.kelly_risk_pct(10) == 0.0                     # 25% win rate has no edge at 2.5R
    assert signals.kelly_risk_pct(30) == pytest.approx(2.25)     # 35%: (0.35 - 0.65 / 2.5) / 4
    assert signals.kelly_risk_pct(90) == 5.0                     # capped


def test_all_four_timeframes_up_is_an_impulse_buy():
    setup = signals.analyse("BTCUSD", frames())

    assert (setup.signal, setup.side, setup.context) == ("IMPULSE_BUY", "BUY", "GO")
    assert setup.trends == (1, 1, 1, 1)
    # every candle spans 1.1, so ATR is 1.1: stop 1.65 under, target 4.125 over
    assert setup.entry == pytest.approx(setup.price)
    assert setup.stop == pytest.approx(setup.price - 1.65)
    assert setup.target == pytest.approx(setup.price + 4.125)
    assert setup.quality >= 80 and setup.risk_pct == 5.0


def test_all_four_down_is_an_impulse_sell():
    setup = signals.analyse("BTCUSD", frames(-0.1, -0.1, -0.02, -0.1))
    assert (setup.signal, setup.side) == ("IMPULSE_SELL", "SELL")
    assert setup.stop > setup.entry > setup.target


def test_options_leaning_the_other_way_block_the_signal():
    setup = signals.analyse("BTCUSD", frames(), option_read(-1))
    assert (setup.signal, setup.side, setup.context) == ("NEUTRAL", "NONE", "OPT_DIV")
    assert setup.options == "S" and not setup.has_levels


def test_options_agreeing_add_to_quality():
    plain = signals.analyse("BTCUSD", frames())
    backed = signals.analyse("BTCUSD", frames(), option_read(2))
    assert backed.options == "B+"
    assert backed.quality == min(plain.quality + 10, 99)


def test_price_far_from_vwap_is_not_chased():
    # the hourly frame has run 10% in 100 candles, so price is well above its VWAP
    setup = signals.analyse("BTCUSD", frames(pri=0.1))
    assert setup.side == "NONE" and setup.context == "VWAP_FAR"


def test_a_held_back_setup_never_keeps_a_go_ahead_context():
    # an open drive would normally read OHL_DRIVE, but the trade is not on
    setup = signals.analyse("BTCUSD", with_last_candle(frames(pri=0.1), 0.6, 0.0, 0.5))
    assert setup.side == "NONE" and setup.context == "VWAP_FAR"


def test_mixed_trends_give_nothing():
    setup = signals.analyse("BTCUSD", frames(0.1, -0.1, 0.02, -0.1))
    assert (setup.signal, setup.side, setup.context) == ("NEUTRAL", "NONE", "WAIT")
    assert setup.entry is None and setup.risk_pct == 0.0


def test_a_sweep_is_a_signal_against_the_trend():
    data = frames(-0.1, -0.1, -0.02, -0.1)
    ltf = data["ltf"]
    last_open = ltf["open"].iloc[-1]
    # new low by two points, then a close back above the open
    ltf.iloc[-1] = [last_open, last_open + 0.3, last_open - 2.0, last_open + 0.2, 10.0]

    setup = signals.analyse("BTCUSD", data)
    assert (setup.signal, setup.side, setup.context) == ("SWEEP_BUY", "BUY", "LIQ_GRAB")
    assert setup.stop < setup.entry < setup.target


def test_flat_candles_have_no_levels():
    flat = pd.DataFrame([(100.0, 100.0, 100.0, 100.0, 5.0)] * 100,
                        columns=["open", "high", "low", "close", "volume"])
    setup = signals.analyse("BTCUSD", {role: flat for role in signals.ROLES})
    assert not setup.has_levels and setup.risk_pct == 0.0


def test_price_sitting_on_its_mean_has_no_trend():
    assert signals.trend(candles(30, 0.0)) == 0


def test_no_setup_without_a_trend_on_the_entry_timeframe():
    assert signals.setup_kind((0, 0, 1, 0)) is None
    assert signals.setup_kind((0, 0, -1, 1)) is None
    assert signals.setup_kind((0, 0, 0, 0)) is None


def with_last_candle(data, open_to_high, open_to_low, open_to_close):
    ltf = data["ltf"]
    start = ltf["open"].iloc[-1]
    ltf.iloc[-1] = [start, start + open_to_high, start - open_to_low, start + open_to_close, 10.0]
    return data


def test_an_open_drive_in_the_trade_direction_confirms_it():
    # opens on its low; the close is weak but the drive stands in for it
    setup = signals.analyse("BTCUSD", with_last_candle(frames(), 0.6, 0.0, 0.1))
    assert (setup.signal, setup.context) == ("IMPULSE_BUY", "OHL_DRIVE")


def test_an_open_drive_against_the_trade_does_not():
    # opens on its high and sells off: that is no reason to buy
    setup = signals.analyse("BTCUSD", with_last_candle(frames(), 0.0, 0.6, -0.5))
    assert setup.trends == (1, 1, 1, 1)
    assert (setup.signal, setup.side, setup.context) == ("NEUTRAL", "NONE", "WAIT")


def test_a_flat_hourly_trend_is_not_a_pullback():
    # RESUME and SCALP need the hourly trend against the trade, not merely missing
    assert signals.setup_kind((1, 1, 0, 1)) is None
    assert signals.setup_kind((-1, -1, 0, 1)) is None
    assert signals.setup_kind((1, 1, 1, 0)) == "INTRADAY"
