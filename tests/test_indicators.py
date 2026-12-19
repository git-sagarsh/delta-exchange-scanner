import numpy as np
import pandas as pd
import pytest

from delta_scanner import indicators as ind


def frame(rows):
    """rows of (open, high, low, close[, volume]) -> candle frame"""
    data = [(o, h, low, c, v[0] if v else 10.0) for o, h, low, c, *v in rows]
    return pd.DataFrame(data, columns=["open", "high", "low", "close", "volume"])


def quiet(n, price=100.0):
    """n candles that go nowhere, each 1 wide"""
    return [(price, price + 0.5, price - 0.5, price)] * n


def ar1_prices(phi, n=200, seed=7):
    rng = np.random.default_rng(seed)
    returns = np.zeros(n)
    for i in range(1, n):
        returns[i] = phi * returns[i - 1] + rng.normal(0, 0.001)
    return pd.Series(100 * np.exp(np.cumsum(returns)))


def test_hurst_separates_trending_from_mean_reverting():
    assert ind.hurst(ar1_prices(0.8)) > 0.6
    assert ind.hurst(ar1_prices(-0.8)) < 0.45


def test_hurst_is_neutral_without_enough_to_measure():
    assert ind.hurst(pd.Series(np.linspace(100, 110, 29))) == 0.5
    assert ind.hurst(pd.Series([100.0] * 200)) == 0.5
    assert ind.hurst(pd.Series([100.0, -1.0] * 100)) == 0.5


def test_z_score_of_a_straight_line():
    df = frame([(c, c, c, c) for c in range(1, 21)])
    # mean of 1..20 is 10.5, sample std is 5.916
    assert ind.z_score(df) == pytest.approx((20 - 10.5) / 5.9161, abs=1e-4)
    assert ind.z_score(df.iloc[:19]) == 0.0
    assert ind.z_score(frame(quiet(25))) == 0.0


def test_atr_is_the_mean_true_range():
    assert ind.atr(frame(quiet(20))) == pytest.approx(1.0)
    # a gap up makes the true range reach back to the previous close
    gapped = quiet(19) + [(105.0, 105.5, 104.5, 105.0)]
    assert ind.atr(frame(gapped)) == pytest.approx((13 * 1.0 + 5.5) / 14)
    assert ind.atr(frame(quiet(14))) == 0.0
    assert ind.atr(frame([(100, 100, 100, 100)] * 30)) == 0.0


def test_adx_is_high_in_a_trend_and_low_in_chop():
    trend = [(100 + i, 101 + i, 99.5 + i, 100.8 + i) for i in range(60)]
    chop = [(100, 101, 99, 100.5) if i % 2 else (100.5, 101.2, 99.2, 100) for i in range(60)]
    assert ind.adx(frame(trend)) > 60
    assert ind.adx(frame(chop)) < 20
    assert ind.adx(frame(trend[:18])) == 0.0


def test_candle_pressure():
    assert ind.candle_pressure(frame([(100, 102, 98, 102)])) == 1.0
    assert ind.candle_pressure(frame([(100, 102, 98, 98)])) == 0.0
    assert ind.candle_pressure(frame([(100, 102, 98, 101)])) == 0.75
    assert ind.candle_pressure(frame([(100, 100, 100, 100)])) == 0.5


def test_open_drive():
    assert ind.open_drive(frame([(100, 103, 100, 102)])) == 1
    assert ind.open_drive(frame([(100, 100.04, 97, 98)])) == -1
    assert ind.open_drive(frame([(100, 102, 98, 101)])) == 0


def test_vwap_distance():
    # typical prices 100 and 110, volumes 1 and 3 -> vwap 107.5, close 110
    df = frame([(100, 100, 100, 100, 1), (110, 110, 110, 110, 3)])
    assert ind.vwap_distance_pct(df) == pytest.approx((110 - 107.5) / 107.5 * 100)
    assert ind.vwap_distance_pct(frame([(100, 101, 99, 100, 0)] * 5)) == 0.0


def test_fair_value_gap():
    up = quiet(4) + [(100.6, 101.2, 100.5, 101.0), (101.0, 101.6, 100.9, 101.5)]
    down = quiet(4) + [(99.4, 99.5, 98.8, 99.0), (99.0, 99.1, 98.4, 98.5)]
    assert ind.fair_value_gap(frame(up)) == 1        # 100.9 low against a 100.5 high: 0.4%
    assert ind.fair_value_gap(frame(down)) == -1
    assert ind.fair_value_gap(frame(quiet(6))) == 0


def test_fair_value_gap_ignores_small_gaps():
    tiny = quiet(4) + [(100.5, 100.8, 100.5, 100.7), (100.7, 100.9, 100.6, 100.8)]
    assert ind.fair_value_gap(frame(tiny)) == 0      # 0.1% is under the 0.3% minimum


def test_liquidity_sweep():
    # dips under the nine-candle low, closes green, wick longer than body
    bull = quiet(10) + [(100.0, 100.3, 98.9, 100.2)]
    bear = quiet(10) + [(100.0, 101.1, 99.7, 99.8)]
    assert ind.liquidity_sweep(frame(bull)) == 1
    assert ind.liquidity_sweep(frame(bear)) == -1


def test_liquidity_sweep_needs_a_rejection_wick():
    # new low but the candle is mostly body
    weak = quiet(10) + [(99.45, 100.4, 99.4, 100.3)]
    assert ind.liquidity_sweep(frame(weak)) == 0
    assert ind.liquidity_sweep(frame(quiet(9))) == 0
