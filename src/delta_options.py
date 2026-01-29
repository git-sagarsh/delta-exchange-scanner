import pandas as pd
import requests
from src.config_crypto import DeltaConfig


class DeltaOptionsAnalyzer:
    def __init__(self):
        self.base_url = DeltaConfig.BASE_URL

    def get_gamma_walls(self, underlying="BTC"):
        try:
            # 1. Fetch Products
            url = f"{self.base_url}/v2/products"
            response = requests.get(url)
            products = response.json().get('result', [])

            # Filter for active options
            # Note: Delta options usually have symbol like "C-BTC-30000-150923"
            options = [
                p for p in products
                if p['contract_type'] in ['call_options', 'put_options']
                   and p['underlying_asset_symbol'] == underlying
                   and p['state'] == 'operational'
            ]

            if not options:
                return None

            # 2. Fetch Ticker Data (for Open Interest)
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
                    o_type = 'CE' if opt['contract_type'] == 'call_options' else 'PE'

                    chain_data.append({
                        'strike': strike,
                        'type': o_type,
                        'oi': oi
                    })

            df = pd.DataFrame(chain_data)
            if df.empty: return None

            # 3. Calculate Walls
            calls = df[df['type'] == 'CE']
            puts = df[df['type'] == 'PE']

            call_wall = calls.loc[calls['oi'].idxmax()]['strike'] if not calls.empty else 0
            put_wall = puts.loc[puts['oi'].idxmax()]['strike'] if not puts.empty else 0

            return {'call_wall': call_wall, 'put_wall': put_wall}

        except Exception as e:
            print(f"Options Error: {e}")
            return None