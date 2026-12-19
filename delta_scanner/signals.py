"""The decision logic: four candle frames in, one Setup out. No I/O in here.

Timeframes are named by role, shortest first: ltf (entries), mtf (momentum), pri (primary
trend) and htf (direction). The trend on each is simply price against its 20-candle mean.

How the four trends line up picks the kind of setup:

    IMPULSE    all four agree
    RESUME     ltf and htf agree, pri is against them (a pullback ending)
    INTRADAY   ltf, mtf and pri agree, htf does not
    SCALP      ltf and mtf agree, pri is against them

A setup becomes a signal when price is not already stretched (z-score, VWAP), the last
candle closed in the right part of its range or a gap or open drive stands in for that, and
the option chain does not lean the other way. A liquidity sweep is a signal in its own right
and overrides all of that.
"""
from dataclasses import dataclass
from typing import Optional

from delta_scanner import config
from delta_scanner import indicators as ind
from delta_scanner.options import OptionRead

ROLES = ("ltf", "mtf", "pri", "htf")


@dataclass
class Setup:
    symbol: str
    signal: str             # IMPULSE_BUY, RESUME_SELL, SWEEP_BUY ... or NEUTRAL
    side: str               # BUY, SELL or NONE
    context: str            # GO, FVG_TEST, OHL_DRIVE, LIQ_GRAB; or WAIT, EXTENDED, OPT_DIV, VWAP_FAR
    quality: int            # 0..99
    trends: tuple           # +1 / -1 / 0 for ltf, mtf, pri, htf
    price: float
    z_score: float
    rel_volume: float
    adx: float
    hurst: float
    pressure: float
    options: str = "N"      # B+, B, N, S, S-
    option_read: Optional[OptionRead] = None
    entry: Optional[float] = None
    stop: Optional[float] = None
    target: Optional[float] = None
    risk_pct: float = 0.0   # suggested risk as a percent of capital

    @property
    def has_levels(self):
        return self.entry is not None


def trend(df):
    """+1 above the 20-candle mean, -1 below it, 0 on it or with fewer than 20 candles."""
    if len(df) < 20:
        return 0
    close = df["close"]
    last, mean = close.iloc[-1], close.rolling(20).mean().iloc[-1]
    return int(last > mean) - int(last < mean)


def setup_kind(trends):
    ltf, mtf, pri, htf = trends
    if ltf == 0:
        # Every setup trades in the direction of the entry timeframe.
        return None
    if abs(sum(trends)) == 4:
        return "IMPULSE"
    if htf == ltf and pri == -ltf:
        return "RESUME"
    if ltf == mtf == pri:
        return "INTRADAY"
    if ltf == mtf and pri == -ltf:
        return "SCALP"
    return None


def quality_score(side, alignment, *, fvg, sweep, drive, vwap_ok, option_score, pressure, hurst, adx):
    """0..99. Starts at 50 and moves with how much lines up behind the trade."""
    score = 50
    sign = {"BUY": 1, "SELL": -1}.get(side, 0)

    if sign:
        aligned = alignment * sign
        if aligned == 4:
            score += 25
        elif aligned >= 2:
            score += 10
        elif aligned <= 0:
            score -= 20

    score += 15 * fvg + 20 * sweep + 10 * drive + 5 * vwap_ok

    if sign and option_score == sign:
        score += 10
    if (side == "BUY" and pressure > 0.65) or (side == "SELL" and pressure < 0.35):
        score += 10
    if hurst > 0.60:
        score += 5
    if adx > 25:
        score += 5

    return min(max(int(score), 0), 99)


def trade_levels(price, atr, side):
    """(entry, stop, target) with the stop 1.5 ATR away and the target 2.5 times that. None without an ATR."""
    if side not in ("BUY", "SELL") or not atr > 0:
        return None
    risk = config.ATR_STOP_MULT * atr
    reward = config.REWARD_TO_RISK * config.ATR_STOP_MULT * atr
    if side == "BUY":
        return price, price - risk, price + reward
    return price, price + risk, price - reward


def kelly_risk_pct(quality):
    """Quarter-Kelly risk for a 2.5R trade, capped at MAX_RISK_PCT.

    The win rate is a guess, not a measurement: 45% at quality 50, moving half a point per
    quality point. With these constants the cap is reached from quality 46 upwards, so nearly
    every signal shows the cap.
    """
    win = config.BASE_WIN_RATE + (quality - 50) / 200
    edge = win - (1 - win) / config.REWARD_TO_RISK
    return min(max(edge * config.KELLY_FRACTION * 100, 0.0), config.MAX_RISK_PCT)


def _option_code(option_read):
    if option_read is None or option_read.score == 0:
        return 0, "N"
    if option_read.score > 0:
        return 1, "B+" if option_read.confluence else "B"
    return -1, "S-" if option_read.confluence else "S"


def analyse(symbol, frames, option_read=None):
    """Read one symbol. `frames` maps each role in ROLES to its candle frame."""
    ltf, pri = frames["ltf"], frames["pri"]
    trends = tuple(trend(frames[role]) for role in ROLES)
    direction = trends[0]

    z = ind.z_score(ltf)
    pressure = ind.candle_pressure(ltf)
    gap = ind.fair_value_gap(ltf)
    sweep = ind.liquidity_sweep(ltf)
    drive = ind.open_drive(ltf)
    stretched = abs(ind.vwap_distance_pct(pri)) > config.VWAP_EXTREME_PCT
    option_score, option_code = _option_code(option_read)

    signal, side, context = "NEUTRAL", "NONE", "WAIT"
    with_gap = with_drive = False

    kind = setup_kind(trends)
    if kind:
        with_gap = gap == direction
        with_drive = drive == direction
        if with_gap:
            context = "FVG_TEST"
        if with_drive:
            context = "OHL_DRIVE"

        z_cap = {"IMPULSE": 2.5, "RESUME": 2.0}.get(kind, 1.5)
        min_pressure = 0.45 if kind == "IMPULSE" else 0.60
        if direction == 1:
            z_ok = z < z_cap
            pressure_ok = pressure > min_pressure
        else:
            z_ok = z > -z_cap
            pressure_ok = pressure < 1 - min_pressure
        # A gap or an open drive is confirmation enough without a strong close.
        pressure_ok = pressure_ok or with_gap or with_drive
        options_ok = option_score != -direction

        if z_ok and pressure_ok and options_ok and not stretched:
            side = "BUY" if direction == 1 else "SELL"
            signal = f"{kind}_{side}"
            if context == "WAIT":
                context = "GO"
        elif not z_ok:
            context = "EXTENDED"
        elif not options_ok:
            context = "OPT_DIV"
        elif stretched:
            context = "VWAP_FAR"

    if sweep:
        side = "BUY" if sweep == 1 else "SELL"
        signal = f"SWEEP_{side}"
        context = "LIQ_GRAB"

    hurst = ind.hurst(ltf["close"])
    adx = ind.adx(ltf)
    quality = quality_score(side, sum(trends), fvg=with_gap, sweep=bool(sweep), drive=with_drive,
                            vwap_ok=not stretched, option_score=option_score,
                            pressure=pressure, hurst=hurst, adx=adx)

    price = float(ltf["close"].iloc[-1])
    average_volume = ltf["volume"].rolling(20).mean().iloc[-1]
    setup = Setup(
        symbol=symbol, signal=signal, side=side, context=context, quality=quality, trends=trends,
        price=price, z_score=z, adx=adx, hurst=hurst, pressure=pressure,
        options=option_code, option_read=option_read,
        rel_volume=float(ltf["volume"].iloc[-1] / average_volume) if average_volume > 0 else 0.0,
    )
    levels = trade_levels(price, ind.atr(ltf), side)
    if levels:
        setup.entry, setup.stop, setup.target = levels
        setup.risk_pct = kelly_risk_pct(quality)
    return setup
