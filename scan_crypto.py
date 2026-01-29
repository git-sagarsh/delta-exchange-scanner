import pandas as pd
import time
import argparse
from datetime import datetime
from src.config_crypto import ScannerConfig
from src.delta_data import DeltaDataFetcher
from src.indicators import (
    calculate_hurst, calculate_z_score, calculate_adx, calculate_atr,
    calculate_candle_pressure, detect_fair_value_gaps, detect_liquidity_sweep,
    calculate_vwap_metrics, check_ohl_drive
)
from src.utils import Colors

# ==============================================================================
# CONFIGURATION
# ==============================================================================
RISK_REWARD_TARGET = 2.0
ATR_SL_MULTIPLIER = 1.5
KELLY_FRACTION = 0.25
MAX_RISK_PER_TRADE = 6.0
DEFAULT_WIN_RATE = 0.45


def parse_arguments():
    parser = argparse.ArgumentParser(description='Delta Institutional Scanner')
    parser.add_argument('--time', type=str, help='Backtest Time: "YYYY-MM-DD HH:MM"', default=None)
    return parser.parse_args()


def get_trend_state(df):
    if df.empty or len(df) < 20: return 0
    price = df['close'].iloc[-1]
    ema20 = df['close'].rolling(20).mean().iloc[-1]
    return 1 if price > ema20 else -1


def calculate_quality_score(z_score, hurst, adx, align_score, pressure, inst_context, signal_type):
    score = 50

    # 1. Alignment
    if signal_type == "BUY":
        if align_score == 3:
            score += 25  # Strong Trend
        elif align_score == 1:
            score += 10  # Scalp
        elif align_score == -1:
            score += 15  # Resumption (▼▲▼ -> 4H aligned)
    elif signal_type == "SELL":
        if align_score == -3:
            score += 25
        elif align_score == -1:
            score += 10
        elif align_score == 1:
            score += 15

    # 2. Institutional Bonuses
    if inst_context['fvg']: score += 15
    if inst_context['sweep']: score += 20
    if inst_context['drive']: score += 10
    if inst_context['vwap_valid']: score += 5

    # 3. Technicals
    if pressure > 0.65 and signal_type == "BUY": score += 10
    if pressure < 0.35 and signal_type == "SELL": score += 10
    if adx > 25: score += 5
    if hurst > 0.60: score += 5

    return min(max(int(score), 0), 100)


def calculate_trade_params(price, atr, signal_type):
    if signal_type == "BUY":
        sl = price - (ATR_SL_MULTIPLIER * atr)
        tp = price + (RISK_REWARD_TARGET * ATR_SL_MULTIPLIER * atr)
    elif signal_type == "SELL":
        sl = price + (ATR_SL_MULTIPLIER * atr)
        tp = price - (RISK_REWARD_TARGET * ATR_SL_MULTIPLIER * atr)
    else:
        return 0, 0, 0, 0.0
    rr = abs(tp - price) / abs(price - sl) if abs(price - sl) > 0 else 0
    return price, sl, tp, rr


def run_crypto_scan():
    args = parse_arguments()
    backtest_ts = None
    if args.time:
        try:
            dt_obj = datetime.strptime(args.time, "%Y-%m-%d %H:%M")
            backtest_ts = int(dt_obj.timestamp())
            now_str = f"{args.time} [BACKTEST]"
            print(f"\n{Colors.YELLOW}⚠️  LOADING MARKET STATE FROM: {args.time}{Colors.RESET}")
        except ValueError:
            print(f"{Colors.RED}❌ Error: Incorrect time format.{Colors.RESET}")
            return
    else:
        now_str = datetime.now().strftime("%H:%M")

    WIDTH = 148
    print("=" * WIDTH)
    print(f" DELTA SCANNER v19.3 [RESUMPTION LOGIC] | {now_str}")
    print("=" * WIDTH)

    header = (
        f" {'SYMBOL':<9} {'SIGNAL':<12} {'CONTEXT':<12} {'15m|1H|4H':<12} {'Q':<3} | "
        f"{'METRICS (Z/V/H/P)':<35} | {'TRADE LEVELS':<34} | {'RISK'}"
    )
    print(header)
    print("-" * WIDTH)

    fetcher = DeltaDataFetcher()
    scanned = 0
    found = 0
    start_time = time.time()

    for symbol in ScannerConfig.WATCHLIST:
        try:
            scanned += 1
            df_15m = fetcher.get_historical_data(symbol, resolution="15m", candles=300, end_timestamp=backtest_ts)
            df_1h = fetcher.get_historical_data(symbol, resolution="1h", candles=100, end_timestamp=backtest_ts)
            df_4h = fetcher.get_historical_data(symbol, resolution="4h", candles=100, end_timestamp=backtest_ts)

            if df_15m.empty:
                print(f" {symbol:<9} {Colors.DIM}Skipping{Colors.RESET}")
                continue

            price = df_15m['close'].iloc[-1]
            t_15 = get_trend_state(df_15m)
            t_1h = get_trend_state(df_1h)
            t_4h = get_trend_state(df_4h)

            align_score = t_15 + t_1h + t_4h
            arrow_map = {1: f"{Colors.GREEN}▲{Colors.RESET}", -1: f"{Colors.RED}▼{Colors.RESET}", 0: "-"}
            raw_arrows = f"{arrow_map[t_15]}  {arrow_map[t_1h]}  {arrow_map[t_4h]}"
            align_str = f"{raw_arrows}     "

            hurst = calculate_hurst(df_15m['close']).value
            z_score = calculate_z_score(df_15m, period=20)
            adx = calculate_adx(df_15m)
            atr = calculate_atr(df_15m)
            pressure = calculate_candle_pressure(df_15m)

            fvg_data = detect_fair_value_gaps(df_15m)
            sweep_data = detect_liquidity_sweep(df_15m)
            vwap_data = calculate_vwap_metrics(df_15m)
            drive_type = check_ohl_drive(df_15m.iloc[-1])

            avg_vol = df_15m['volume'].rolling(20).mean().iloc[-1]
            rvol = df_15m['volume'].iloc[-1] / avg_vol if avg_vol > 0 else 0

            inst_context = {'fvg': False, 'sweep': False, 'drive': False, 'vwap_valid': True}
            context_label = "WAIT"

            if vwap_data['zone'] == 'EXTREME_PREMIUM': inst_context['vwap_valid'] = False
            if vwap_data['zone'] == 'EXTREME_DISCOUNT': inst_context['vwap_valid'] = False

            signal = "NEUTRAL"
            signal_type = "NONE"

            # ------------------------------------------------------------------
            # STRATEGY BIAS LOGIC (Improved)
            # ------------------------------------------------------------------
            bias = "NONE"

            # 1. STRONG: All timeframes align (▲▲▲ or ▼▼▼)
            if abs(align_score) == 3:
                bias = "STRONG"

            # 2. SCALP: 15m & 1H align, but 4H disagrees (▲▲▼ or ▼▼▲)
            #    Trading the immediate momentum against the macro trend.
            elif t_15 == t_1h and t_15 != 0:
                bias = "SCALP"

            # 3. RESUMPTION: 15m matches 4H, but 1H disagrees (▼▲▼ or ▲▼▲)
            #    Crucial for catching the end of a pullback.
            elif t_15 == t_4h and t_15 != 0:
                bias = "RESUME"

            # ------------------------------------------------------------------
            # SIGNAL GENERATION
            # ------------------------------------------------------------------
            if bias != "NONE":
                # Direction follows the 15m (Execution) timeframe
                direction = t_15

                # --- Z-SCORE LIMITS (The Safety Valve) ---
                if bias == "STRONG":
                    z_limit = 2.5  # Room to run
                elif bias == "RESUME":
                    z_limit = 1.5  # Moderate room
                else:  # SCALP (Counter-Trend)
                    z_limit = 1.0  # STRICT limit. Don't chase.

                has_fvg = (direction == 1 and fvg_data['type'] == 'BULLISH') or \
                          (direction == -1 and fvg_data['type'] == 'BEARISH')
                has_drive = (direction == 1 and drive_type == 'BULLISH_DRIVE') or \
                            (direction == -1 and drive_type == 'BEARISH_DRIVE')

                if has_fvg:
                    inst_context['fvg'] = True
                    context_label = "FVG_TEST"
                if has_drive:
                    inst_context['drive'] = True
                    context_label = "OHL_DRIVE"

                # ENTRY CHECKS
                if direction == 1:  # Bull
                    # Fix: Even FVG needs some pressure (no P=0.00 buys)
                    is_pressure_ok = pressure > 0.45 or (has_fvg and pressure > 0.25) or has_drive
                    is_z_ok = z_score < z_limit

                    if is_z_ok:
                        if is_pressure_ok and inst_context['vwap_valid']:
                            signal = f"{bias}_BUY"
                            signal_type = "BUY"
                            if context_label == "WAIT": context_label = "GO"
                    else:
                        if context_label == "WAIT": context_label = "EXTENDED"

                elif direction == -1:  # Bear
                    is_pressure_ok = pressure < 0.55 or (has_fvg and pressure < 0.75) or has_drive
                    is_z_ok = z_score > -z_limit

                    if is_z_ok:
                        if is_pressure_ok and inst_context['vwap_valid']:
                            signal = f"{bias}_SELL"
                            signal_type = "SELL"
                            if context_label == "WAIT": context_label = "GO"
                    else:
                        if context_label == "WAIT": context_label = "EXTENDED"

            # --- SWEEP LOGIC (Reversal King) ---
            if sweep_data['has_sweep']:
                inst_context['sweep'] = True
                if sweep_data['type'] == 'BULLISH_SWEEP':
                    signal = "SWEEP_BUY"
                    signal_type = "BUY"
                    context_label = "LIQ_GRAB"
                elif sweep_data['type'] == 'BEARISH_SWEEP':
                    signal = "SWEEP_SELL"
                    signal_type = "SELL"
                    context_label = "LIQ_GRAB"

            # Output Formatting
            quality = calculate_quality_score(z_score, hurst, adx, align_score, pressure, inst_context, signal_type)
            est_win_rate = DEFAULT_WIN_RATE + ((quality - 50) / 200)
            entry, sl, tp, rr = calculate_trade_params(price, atr, signal_type)

            kelly_pct = 0.0
            if signal_type != "NONE":
                found += 1
                k = (est_win_rate - ((1 - est_win_rate) / rr))
                kelly_pct = min(max(k * KELLY_FRACTION * 100, 0.0), MAX_RISK_PER_TRADE)

            c_sig = Colors.GREEN if "BUY" in signal else (Colors.RED if "SELL" in signal else Colors.DIM)

            def fmt(v, f="{:.1f}"):
                return "-" if str(v) == 'nan' else f.format(v)

            metrics = f"Z:{fmt(z_score)} V:{fmt(rvol)} H:{fmt(hurst, '{:.2f}')} P:{pressure:.2f}"

            if signal != "NEUTRAL":
                levels = f"E:{entry:.2f} S:{sl:.2f} T:{tp:.2f}"
                risk = f"K:{kelly_pct:.1f}%"
            else:
                levels = "-"
                risk = "-"
                c_sig = Colors.DIM

            sig_disp = signal.replace("STRONG_", "STR_").replace("SCALP_", "SCL_").replace("RESUME_", "RES_")

            row_str = (
                f" {symbol:<9} {c_sig}{sig_disp:<12}{Colors.RESET} {context_label:<12} "
                f"{align_str} {quality:<3} | "
                f"{metrics:<35} | {levels:<34} | {risk}"
            )
            print(row_str)

        except Exception as e:
            print(f" {symbol:<9} Data Error: {e}")

    elapsed = time.time() - start_time
    print("-" * WIDTH)
    print(f" [KEY] RES: Trend Resumption | SCL: Counter-Trend | EXTENDED: Z-Score Limit Hit")


if __name__ == "__main__":
    run_crypto_scan()