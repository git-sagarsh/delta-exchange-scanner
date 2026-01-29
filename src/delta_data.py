import requests
import pandas as pd
import time
from src.config_crypto import DeltaConfig


class DeltaDataFetcher:
    def __init__(self):
        self.base_url = DeltaConfig.BASE_URL
        self.headers = {
            "Accept": "application/json",
            "Content-Type": "application/json"
        }

    def get_historical_data(self, symbol, resolution="1h", candles=100):
        """
        Fetches OHLCV from Delta Exchange.
        """
        end_time = int(time.time())
        res_map = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "4h": 240, "1d": 1440}
        minutes = res_map.get(resolution, 60)
        start_time = end_time - (minutes * 60 * candles)

        params = {
            "symbol": symbol,
            "resolution": resolution,
            "start": start_time,
            "end": end_time
        }

        try:
            url = f"{self.base_url}/v2/history/candles"
            response = requests.get(url, params=params, headers=self.headers)

            # [DEBUG] Print raw response if status is bad
            if response.status_code != 200:
                print(f"⚠️ API Error {symbol}: {response.status_code} - {response.text}")
                return pd.DataFrame()

            data = response.json()

            if not data.get("success") or not data.get("result"):
                # [DEBUG] Print why it failed (e.g. Invalid Symbol)
                print(f"⚠️ No Data for {symbol}: {data}")
                return pd.DataFrame()

            df = pd.DataFrame(data['result'], columns=['ts', 'open', 'high', 'low', 'close', 'volume'])

            # Convert types
            cols = ['open', 'high', 'low', 'close', 'volume']
            df[cols] = df[cols].apply(pd.to_numeric)

            # Timestamp conversion
            df['date'] = pd.to_datetime(df['ts'], unit='s')
            df.set_index('date', inplace=True)
            df.sort_index(inplace=True)

            return df

        except Exception as e:
            print(f"❌ Exception fetching {symbol}: {e}")
            return pd.DataFrame()

    def get_ticker_info(self, symbol):
        try:
            url = f"{self.base_url}/v2/tickers"
            response = requests.get(url, headers=self.headers)
            if response.status_code == 200:
                tickers = response.json().get('result', [])
                for t in tickers:
                    if t['symbol'] == symbol:
                        return t
            return None
        except Exception:
            return None