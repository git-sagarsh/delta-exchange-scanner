import pandas as pd
import requests
import numpy as np
from src.config_crypto import DeltaConfig


class DeltaOptionsAnalyzer:
    def __init__(self):
        self.base_url = DeltaConfig.BASE_URL

    def _fetch_active_options(self, underlying):
        """Helper to fetch operational option contracts for a symbol."""
        try:
            params = {
                "contract_types": "call_options,put_options",
                "state": "operational"
            }
            url = f"{self.base_url}/v2/products"
            response = requests.get(url, params=params)

            if response.status_code != 200: return []

            products = response.json().get('result', [])
            # Filter for specific underlying (e.g. "BTC")
            return [
                p for p in products
                if p.get('underlying_asset', {}).get('symbol') == underlying
            ]
        except Exception:
            return []

    def get_gamma_walls(self, underlying="BTC"):
        """Identifies strikes with highest Open Interest."""
        try:
            options = self._fetch_active_options(underlying)
            if not options: return None

            # Get Ticker Data (OI)
            ticker_url = f"{self.base_url}/v2/tickers"
            t_res = requests.get(ticker_url)
            if t_res.status_code != 200: return None

            all_tickers = {t['symbol']: t for t in t_res.json().get('result', [])}

            chain_data = []
            for opt in options:
                sym = opt['symbol']
                if sym in all_tickers:
                    chain_data.append({
                        'strike': float(opt['strike_price']),
                        'type': 'CE' if 'call' in opt['contract_type'] else 'PE',
                        'oi': float(all_tickers[sym].get('open_interest', 0))
                    })

            df = pd.DataFrame(chain_data)
            if df.empty: return None

            calls = df[df['type'] == 'CE']
            puts = df[df['type'] == 'PE']

            call_wall = calls.loc[calls['oi'].idxmax()]['strike'] if not calls.empty else 0
            put_wall = puts.loc[puts['oi'].idxmax()]['strike'] if not puts.empty else 0

            return {'call_wall': call_wall, 'put_wall': put_wall}
        except Exception:
            return None

    def analyze_options_confluence(self, symbol, spot_price, price_change_pct):
        """
        The Missing Method!
        Synthesizes PCR, Gamma Walls, and OI Buildup for Crypto.
        """
        try:
            # 1. Fetch Chain
            options = self._fetch_active_options(symbol)
            if not options: return None

            ticker_url = f"{self.base_url}/v2/tickers"
            t_res = requests.get(ticker_url)
            if t_res.status_code != 200: return None

            all_tickers = {t['symbol']: t for t in t_res.json().get('result', [])}

            chain_data = []
            total_call_oi = 0
            total_put_oi = 0

            for opt in options:
                sym = opt['symbol']
                if sym in all_tickers:
                    oi = float(all_tickers[sym].get('open_interest', 0))
                    if 'call' in opt['contract_type']:
                        total_call_oi += oi
                    else:
                        total_put_oi += oi

                    chain_data.append({
                        'strike': float(opt['strike_price']),
                        'oi': oi,
                        'type': 'CE' if 'call' in opt['contract_type'] else 'PE'
                    })

            # 2. PCR Analysis
            pcr = total_put_oi / total_call_oi if total_call_oi > 0 else 1.0
            pcr_sentiment = 'NEUTRAL'
            if pcr > 1.2:
                pcr_sentiment = 'BULLISH'  # More Puts sold (Support)
            elif pcr < 0.6:
                pcr_sentiment = 'BEARISH'  # More Calls sold (Resistance)

            # 3. Buildup Analysis (Simplified for Crypto)
            # In Crypto, High Funding + Price Up = Longs paying Shorts (Bullish)
            # We use PCR + Price Trend as a proxy
            buildup_pattern = "NONE"
            if price_change_pct > 0:
                if pcr > 1.0:
                    buildup_pattern = "LONG_BUILDUP"
                else:
                    buildup_pattern = "SHORT_COVERING"
            elif price_change_pct < 0:
                if pcr < 0.8:
                    buildup_pattern = "SHORT_BUILDUP"
                else:
                    buildup_pattern = "LONG_UNWINDING"

            # 4. Gamma Walls
            walls = self.get_gamma_walls(symbol)
            if not walls: walls = {'call_wall': 0, 'put_wall': 0}

            # 5. Confluence Score
            score = 0
            if pcr_sentiment == 'BULLISH': score += 1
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
                'buildup': buildup_pattern
            }

        except Exception as e:
            print(f"Options Analysis Error ({symbol}): {e}")
            return None