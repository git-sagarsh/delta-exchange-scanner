import pandas as pd
import requests
from src.config_crypto import DeltaConfig


class DeltaOptionsAnalyzer:
    def __init__(self):
        self.base_url = DeltaConfig.BASE_URL

    def get_gamma_walls(self, underlying="BTC"):
        """
        Fetches Option Chain to find Gamma Walls.
        """
        try:
            # [FIX] Explicitly request Option contracts to avoid pagination limits
            params = {
                "contract_types": "call_options,put_options",
                "state": "operational"
            }
            url = f"{self.base_url}/v2/products"
            response = requests.get(url, params=params)

            if response.status_code != 200:
                return None

            products = response.json().get('result', [])

            # Filter for the specific underlying (e.g., "BTC")
            options = []
            for p in products:
                # Delta API nests symbol inside 'underlying_asset'
                u_asset = p.get('underlying_asset', {}).get('symbol')
                if u_asset == underlying:
                    options.append(p)

            if not options:
                return None

            # 2. Fetch Open Interest (Ticker Data)
            # We fetch ALL tickers to map them to the options
            ticker_url = f"{self.base_url}/v2/tickers"
            t_response = requests.get(ticker_url)
            if t_response.status_code != 200:
                return None

            all_tickers = {t['symbol']: t for t in t_response.json().get('result', [])}

            chain_data = []
            for opt in options:
                sym = opt['symbol']
                if sym in all_tickers:
                    strike = float(opt['strike_price'])
                    oi = float(all_tickers[sym].get('open_interest', 0))
                    # Contract type is 'call_options' or 'put_options'
                    o_type = 'CE' if 'call' in opt['contract_type'] else 'PE'

                    chain_data.append({
                        'strike': strike,
                        'type': o_type,
                        'oi': oi
                    })

            df = pd.DataFrame(chain_data)
            if df.empty: return None

            # 3. Calculate Walls (Max OI)
            calls = df[df['type'] == 'CE']
            puts = df[df['type'] == 'PE']

            call_wall = calls.loc[calls['oi'].idxmax()]['strike'] if not calls.empty else 0
            put_wall = puts.loc[puts['oi'].idxmax()]['strike'] if not puts.empty else 0

            return {'call_wall': call_wall, 'put_wall': put_wall}

        except Exception as e:
            # print(f"Options Error: {e}")
            return None