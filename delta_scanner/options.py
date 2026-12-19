"""
Delta Exchange India option-chain confluence (public REST, no key).

One call per scan: `GET /v2/tickers?contract_types=call_options,put_options` (unpaginated; `/v2/products` pages at 100 and takes
`states`, not `state`, so the old product walk saw a fraction of the chain). A ticker's symbol names the contract,
`{C|P}-{UND}-{STRIKE}-{DDMMYY}` (e.g. C-BTC-66400-010824), and its open interest is `oi` in contracts (there is no
`open_interest` field: reading it made every OI zero, every PCR 1.0 and every wall the first strike).
"""
import re
import time
from typing import Dict, List, Optional

import pandas as pd
import requests

from delta_scanner.config_crypto import DeltaConfig

OPTION_SYMBOL = re.compile(r"^(?P<cp>[CP])-(?P<und>[A-Z0-9]+)-(?P<strike>\d+(?:\.\d+)?)-(?P<exp>\d{6})$")


def _f(x) -> Optional[float]:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v else None


def parse_option_symbol(symbol: str) -> Optional[Dict[str, object]]:
    """'C-BTC-66400-010824' -> {'type': 'CE', 'und': 'BTC', 'strike': 66400.0, 'expiry': '2024-08-01'}; None for anything else."""
    m = OPTION_SYMBOL.match(str(symbol or "").upper())
    if not m:
        return None
    e = m.group("exp")
    return {"type": "CE" if m.group("cp") == "C" else "PE", "und": m.group("und"), "strike": float(m.group("strike")),
            "expiry": f"20{e[4:6]}-{e[2:4]}-{e[0:2]}"}


def chain_frame(tickers: List[dict], underlying: str) -> pd.DataFrame:
    """Option tickers of one underlying -> strike / type / oi (contracts) / expiry rows."""
    rows = []
    und = underlying.upper()
    for t in tickers or []:
        p = parse_option_symbol(t.get("symbol"))
        if not p or p["und"] != und:
            continue
        oi = _f(t.get("oi"))
        rows.append({"strike": _f(t.get("strike_price")) or p["strike"], "type": p["type"], "oi": oi if oi is not None else 0.0,
                     "expiry": p["expiry"], "symbol": t.get("symbol")})
    return pd.DataFrame(rows, columns=["strike", "type", "oi", "expiry", "symbol"])


def walls_from_chain(df: pd.DataFrame) -> Dict[str, float]:
    """Strike with the most open interest per side, summed over every live expiry; 0 when a side carries no OI (no wall)."""
    out = {"call_wall": 0.0, "put_wall": 0.0}
    for side, key in (("CE", "call_wall"), ("PE", "put_wall")):
        s = df[df["type"] == side].groupby("strike")["oi"].sum() if not df.empty else pd.Series(dtype=float)
        if not s.empty and s.max() > 0:
            out[key] = float(s.idxmax())
    return out


class DeltaOptionsAnalyzer:
    def __init__(self, base_url: Optional[str] = None, session: Optional[requests.Session] = None, timeout_s: float = 15.0,
                 cache_s: float = 60.0):
        self.base_url = (base_url or DeltaConfig.BASE_URL).rstrip("/")
        self.session = session or requests.Session()
        self.headers = {"Accept": "application/json", "User-Agent": DeltaConfig.USER_AGENT}
        self.timeout_s = timeout_s
        self.cache_s = cache_s
        self._cache: Optional[tuple] = None
        self.last_error = ""

    def _option_tickers(self) -> List[dict]:
        if self._cache and time.time() - self._cache[0] < self.cache_s:
            return self._cache[1]
        r = self.session.get(f"{self.base_url}/v2/tickers", params={"contract_types": "call_options,put_options"},
                             headers=self.headers, timeout=self.timeout_s)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code} on /v2/tickers")
        body = r.json()
        if not body.get("success"):
            raise RuntimeError(f"/v2/tickers: {str(body.get('error') or body)[:160]}")
        res = body.get("result") or []
        self._cache = (time.time(), res)
        return res

    def get_option_chain(self, underlying: str) -> pd.DataFrame:
        return chain_frame(self._option_tickers(), underlying)

    def get_gamma_walls(self, underlying="BTC"):
        """Identifies strikes with highest Open Interest."""
        try:
            df = self.get_option_chain(underlying)
            return walls_from_chain(df) if not df.empty else None
        except Exception as e:                            # noqa: BLE001
            self.last_error = str(e)
            return None

    def analyze_options_confluence(self, symbol, spot_price, price_change_pct):
        """
        Synthesizes PCR, Gamma Walls, and OI Buildup for Crypto. None when the chain cannot be read or carries no open interest
        (no reading, never a fabricated neutral).
        """
        try:
            df = self.get_option_chain(symbol)
        except Exception as e:                            # noqa: BLE001
            self.last_error = str(e)
            print(f"Options Analysis Error ({symbol}): {e}")
            return None
        if df.empty:
            return None
        total_call_oi = float(df.loc[df["type"] == "CE", "oi"].sum())
        total_put_oi = float(df.loc[df["type"] == "PE", "oi"].sum())
        if total_call_oi <= 0 or total_put_oi <= 0:
            return None

        # 1. PCR Analysis (contracts; a call and a put of one underlying share a contract size)
        pcr = total_put_oi / total_call_oi
        pcr_sentiment = 'NEUTRAL'
        if pcr > 1.2:
            pcr_sentiment = 'BULLISH'  # More Puts sold (Support)
        elif pcr < 0.6:
            pcr_sentiment = 'BEARISH'  # More Calls sold (Resistance)

        # 2. Buildup Analysis (Simplified for Crypto): PCR + price trend as a proxy
        buildup_pattern = "NONE"
        if price_change_pct > 0:
            buildup_pattern = "LONG_BUILDUP" if pcr > 1.0 else "SHORT_COVERING"
        elif price_change_pct < 0:
            buildup_pattern = "SHORT_BUILDUP" if pcr < 0.8 else "LONG_UNWINDING"

        # 3. Gamma Walls
        walls = walls_from_chain(df)

        # 4. Confluence Score
        score = 0
        if pcr_sentiment == 'BULLISH': score += 1
        if pcr_sentiment == 'BEARISH': score -= 1        # symmetric with BULLISH (the bearish reading was computed and never scored)
        if buildup_pattern == "LONG_BUILDUP": score += 1
        if buildup_pattern == "SHORT_BUILDUP": score -= 1

        # Check if near walls
        if walls['call_wall'] > 0 and abs(spot_price - walls['call_wall']) / spot_price < 0.01:
            score -= 1  # Resistance ahead
        if walls['put_wall'] > 0 and abs(spot_price - walls['put_wall']) / spot_price < 0.01:
            score += 1  # Support below

        overall = 'NEUTRAL'
        if score >= 1:
            overall = 'BULLISH'
        elif score <= -1:
            overall = 'BEARISH'

        return {
            'overall_sentiment': overall,
            'has_confluence': abs(score) >= 2,
            'pcr': pcr,
            'walls': walls,
            'buildup': buildup_pattern,
            'contracts': int(len(df)),
        }
