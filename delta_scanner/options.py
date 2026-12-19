"""Option-chain read for one underlying: put/call ratio and open-interest walls.

The whole chain comes from a single call, `GET /v2/tickers?contract_types=call_options,put_options`.
A ticker's symbol names the contract as {C|P}-{underlying}-{strike}-{DDMMYY}, for example
C-BTC-66400-010824, and its open interest is the `oi` field, in contracts.
"""
import re
from dataclasses import dataclass

import pandas as pd

_OPTION_SYMBOL = re.compile(r"^(?P<side>[CP])-(?P<und>[A-Z0-9]+)-(?P<strike>\d+(?:\.\d+)?)-(?P<expiry>\d{6})$")

# Spot within this fraction of a wall counts as "at the wall".
_NEAR_WALL = 0.01


@dataclass
class OptionRead:
    score: int          # above 0 bullish, below 0 bearish
    pcr: float          # put OI / call OI
    call_wall: float    # strike holding the most call OI, 0.0 if none
    put_wall: float
    buildup: str
    contracts: int

    @property
    def sentiment(self):
        if self.score > 0:
            return "BULLISH"
        return "BEARISH" if self.score < 0 else "NEUTRAL"

    @property
    def confluence(self):
        """Two or more of the three readings agree."""
        return abs(self.score) >= 2


def _number(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if number != number else number     # NaN


def parse_option_symbol(symbol):
    """'C-BTC-66400-010824' -> call on BTC, strike 66400, expiring 2024-08-01. None for anything else."""
    match = _OPTION_SYMBOL.match(str(symbol or "").upper())
    if not match:
        return None
    ddmmyy = match["expiry"]
    return {
        "type": "CE" if match["side"] == "C" else "PE",
        "und": match["und"],
        "strike": float(match["strike"]),
        "expiry": f"20{ddmmyy[4:6]}-{ddmmyy[2:4]}-{ddmmyy[0:2]}",
    }


def chain_frame(tickers, underlying):
    """Option tickers of one underlying as rows of strike / type / oi / expiry / symbol."""
    underlying = underlying.upper()
    rows = []
    for ticker in tickers or []:
        contract = parse_option_symbol(ticker.get("symbol"))
        if not contract or contract["und"] != underlying:
            continue
        rows.append({
            "strike": _number(ticker.get("strike_price")) or contract["strike"],
            "type": contract["type"],
            "oi": _number(ticker.get("oi")) or 0.0,
            "expiry": contract["expiry"],
            "symbol": ticker.get("symbol"),
        })
    return pd.DataFrame(rows, columns=["strike", "type", "oi", "expiry", "symbol"])


def oi_walls(chain):
    """Strike with the most open interest on each side, summed across expiries. 0.0 means no wall."""
    walls = {"call_wall": 0.0, "put_wall": 0.0}
    for side, key in (("CE", "call_wall"), ("PE", "put_wall")):
        by_strike = chain[chain["type"] == side].groupby("strike")["oi"].sum()
        if not by_strike.empty and by_strike.max() > 0:
            walls[key] = float(by_strike.idxmax())
    return walls


def fetch_option_tickers(client):
    return client.get("/v2/tickers", {"contract_types": "call_options,put_options"}) or []


def read_options(tickers, underlying, spot, last_change):
    """Score the chain of `underlying` from -3 to +3.

    Three readings, one point each:
      * put/call ratio, read the way option writers are positioned: heavy put OI (above 1.2)
        is support, heavy call OI (below 0.6) is resistance;
      * buildup: price rising with puts in the majority, or falling with calls well ahead;
      * spot sitting within 1% of the put wall (support) or the call wall (resistance).

    `last_change` is the latest candle's return and only its sign is used. Returns None when
    the underlying has no chain or either side has no open interest: no reading is better
    than a made-up neutral one.
    """
    chain = chain_frame(tickers, underlying)
    call_oi = float(chain.loc[chain["type"] == "CE", "oi"].sum())
    put_oi = float(chain.loc[chain["type"] == "PE", "oi"].sum())
    if call_oi <= 0 or put_oi <= 0:
        return None

    pcr = put_oi / call_oi
    walls = oi_walls(chain)
    score = 0

    if pcr > 1.2:
        score += 1
    elif pcr < 0.6:
        score -= 1

    buildup = "NONE"
    if last_change > 0:
        buildup = "LONG_BUILDUP" if pcr > 1.0 else "SHORT_COVERING"
    elif last_change < 0:
        buildup = "SHORT_BUILDUP" if pcr < 0.8 else "LONG_UNWINDING"
    if buildup == "LONG_BUILDUP":
        score += 1
    elif buildup == "SHORT_BUILDUP":
        score -= 1

    if walls["call_wall"] > 0 and abs(spot - walls["call_wall"]) / spot < _NEAR_WALL:
        score -= 1
    if walls["put_wall"] > 0 and abs(spot - walls["put_wall"]) / spot < _NEAR_WALL:
        score += 1

    return OptionRead(score=score, pcr=pcr, call_wall=walls["call_wall"], put_wall=walls["put_wall"],
                      buildup=buildup, contracts=len(chain))
