import time
import pandas as pd
from src.config_crypto import ScannerConfig, CryptoThresholds
from src.delta_data import DeltaDataFetcher
from src.delta_options import DeltaOptionsAnalyzer
# We reuse YOUR existing logic files
from src.indicators import calculate_hurst, calculate_z_score, calculate_adx
from src.utils import Colors


def run_crypto_scan():
    print(f"{Colors.BOLD}🚀 Starting Delta Exchange Institutional Scan...{Colors.RESET}")

    fetcher = DeltaDataFetcher()
    opt_analyzer = DeltaOptionsAnalyzer()

    results = []

    for symbol in ScannerConfig.WATCHLIST:
        try:
            # 1. Fetch Data
            df = fetcher.get_historical_data(symbol, resolution=ScannerConfig.TIMEFRAME)

            if df.empty or len(df) < 50:
                print(f"Skipping {symbol} (Insufficient Data)")
                continue

            current_price = df['close'].iloc[-1]

            # 2. Apply v17.3 Technicals (Using your existing indicators.py logic)
            # Note: We call the functions directly assuming indicators.py is in src/
            hurst_res = calculate_hurst(df['close'])
            z_score = calculate_z_score(df, period=20)
            adx = calculate_adx(df)

            # Simple Relative Volume
            avg_vol = df['volume'].rolling(20).mean().iloc[-1]
            cur_vol = df['volume'].iloc[-1]
            rvol = cur_vol / avg_vol if avg_vol > 0 else 0

            # 3. Crypto Specific Scoring
            signal = "NEUTRAL"

            # Hurst Filter: Only trade trending regimes
            if hurst_res.value > CryptoThresholds.HURST_TRENDING:
                if z_score < -2.0:
                    signal = "OVERSOLD (BUY)"
                elif z_score > 2.0:
                    signal = "OVERBOUGHT (SELL)"
                elif rvol > 3.0 and z_score > 1.0:
                    signal = "MOMENTUM BREAKOUT"

            # 4. Options Confluence (Only for BTC/ETH)
            gamma_note = ""
            if "BTC" in symbol or "ETH" in symbol:
                base = "BTC" if "BTC" in symbol else "ETH"
                walls = opt_analyzer.get_gamma_walls(base)
                if walls:
                    cw = walls['call_wall']
                    pw = walls['put_wall']
                    gamma_note = f" [Walls: {int(pw)} | {int(cw)}]"

            # 5. Output Row
            # Color logic based on your utils.py
            c_sig = Colors.GREEN if "BUY" in signal or "BREAKOUT" in signal else (
                Colors.RED if "SELL" in signal else Colors.DIM)

            print(
                f"{symbol:<10} | {c_sig}{signal:<18}{Colors.RESET} | Z:{z_score:>4.1f} | H:{hurst_res.value:.2f} | Vol:{rvol:.1f}x {gamma_note}")

        except Exception as e:
            print(f"Error analyzing {symbol}: {e}")


if __name__ == "__main__":
    run_crypto_scan()