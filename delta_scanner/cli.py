import argparse
from datetime import datetime
from zoneinfo import ZoneInfo
from delta_scanner.config_crypto import ScannerConfig
from delta_scanner.market import DeltaDataFetcher, base_asset, resolve_symbol
from delta_scanner.options import DeltaOptionsAnalyzer
from delta_scanner.indicators import (
    calculate_hurst, calculate_z_score, calculate_adx, calculate_atr,
    calculate_candle_pressure, detect_fair_value_gaps, detect_liquidity_sweep,
    calculate_vwap_metrics, check_ohl_drive
)
from delta_scanner.console import Colors, ConsoleUI

# ==============================================================================
# CONFIGURATION
# ==============================================================================
RISK_REWARD_TARGET = 2.5
ATR_SL_MULTIPLIER = 1.5
KELLY_FRACTION = 0.25
MAX_RISK_PER_TRADE = 5.0
DEFAULT_WIN_RATE = 0.45


def parse_arguments():
    parser = argparse.ArgumentParser(description='Delta 4-Level Fractal Scanner')
    parser.add_argument('--time', type=str, default=None,
                        help=f'Backtest Time: "YYYY-MM-DD HH:MM" in {ScannerConfig.BACKTEST_TZ} (SCANNER_TZ); only candles closed by then are used')
    return parser.parse_args()


def get_trend_state(df):
    if df.empty or len(df) < 20: return 0
    price = df['close'].iloc[-1]
    sma20 = df['close'].rolling(20).mean().iloc[-1]          # a simple 20-bar mean (the variable used to say ema)
    return 1 if price > sma20 else -1


def calculate_quality_score(metrics, align_score, context, signal_type, opt_score):
    score = 50
    # Alignment Bonus
    if signal_type == "BUY":
        if align_score == 4:
            score += 25
        elif align_score >= 2:
            score += 10
        elif align_score <= 0:
            score -= 20
    elif signal_type == "SELL":
        if align_score == -4:
            score += 25
        elif align_score <= -2:
            score += 10
        elif align_score >= 0:
            score -= 20

    # Context Bonus
    if context['fvg']: score += 15
    if context['sweep']: score += 20
    if context['drive']: score += 10
    if context['vwap_valid']: score += 5

    # Options Bonus
    if opt_score > 0 and signal_type == "BUY": score += 10
    if opt_score < 0 and signal_type == "SELL": score += 10

    # Metrics Bonus
    p = metrics['pressure']
    if (signal_type == "BUY" and p > 0.65) or (signal_type == "SELL" and p < 0.35):
        score += 10
    if metrics['hurst'] > 0.60: score += 5
    if metrics['adx'] > 25: score += 5

    return min(max(int(score), 0), 99)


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


def main():
    args = parse_arguments()
    backtest_ts = None
    if args.time:
        try:
            dt_obj = datetime.strptime(args.time, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(ScannerConfig.BACKTEST_TZ))
            backtest_ts = int(dt_obj.timestamp())
            title_suffix = f"[BACKTEST: {args.time} {ScannerConfig.BACKTEST_TZ}]"
        except ValueError:
            print(f"{Colors.RED}❌ Date Error.{Colors.RESET}")
            return
    else:
        title_suffix = datetime.now(ZoneInfo(ScannerConfig.BACKTEST_TZ)).strftime("%H:%M %Z")

    ConsoleUI.header(f"DELTA FRACTAL SCANNER v20.6 {title_suffix}", "4-LEVEL ENGINE")

    fetcher = DeltaDataFetcher()
    opt_analyzer = DeltaOptionsAnalyzer()

    scan_results = []

    # Delta India's own perpetual list decides the names: a symbol it does not list is said, never a silent "No Data".
    listed = fetcher.perpetual_symbols()
    if not listed:
        print(f"{ConsoleUI.LEFT_PAD}{Colors.YELLOW}Perpetual list unreadable ({fetcher.last_error}); scanning the watchlist as written{Colors.RESET}")
    watchlist = []
    for name in ScannerConfig.WATCHLIST:
        sym = resolve_symbol(name, listed)
        if sym is None:
            print(f"{ConsoleUI.LEFT_PAD}{name:<9} {Colors.DIM}Skipping (not listed on Delta India){Colors.RESET}")
        elif sym not in watchlist:
            watchlist.append(sym)

    for symbol in watchlist:
        try:
            # 1. Fetch Data
            d_ltf = fetcher.get_historical_data(symbol, ScannerConfig.TF_LTF, 300, backtest_ts)
            d_mtf = fetcher.get_historical_data(symbol, ScannerConfig.TF_MTF, 100, backtest_ts)
            d_pri = fetcher.get_historical_data(symbol, ScannerConfig.TF_PRI, 100, backtest_ts)
            d_htf = fetcher.get_historical_data(symbol, ScannerConfig.TF_HTF, 100, backtest_ts)

            if d_ltf.empty or d_pri.empty:
                print(f"{ConsoleUI.LEFT_PAD}{symbol:<9} {Colors.DIM}Skipping (No Data: {fetcher.last_error}){Colors.RESET}")
                continue

            # 2. Options Analysis (live only: Delta serves no historical chain, so a backtest would read today's OI)
            base_sym = base_asset(symbol)
            opt_data = None
            if backtest_ts is None and base_sym in ["BTC", "ETH", "SOL", "XRP", "BNB"]:
                pct_chg = (d_ltf['close'].iloc[-1] - d_ltf['open'].iloc[-1]) / d_ltf['open'].iloc[-1]
                # Use getattr to prevent crash if method missing, returns None
                if hasattr(opt_analyzer, 'analyze_options_confluence'):
                    opt_data = opt_analyzer.analyze_options_confluence(base_sym, d_ltf['close'].iloc[-1], pct_chg)

            opt_code = "N"
            opt_score = 0
            if opt_data:
                sent = opt_data.get('overall_sentiment', 'NEUTRAL')
                if sent == 'BULLISH':
                    opt_code = "B+" if opt_data.get('has_confluence') else "B"
                    opt_score = 1
                elif sent == 'BEARISH':
                    opt_code = "S-" if opt_data.get('has_confluence') else "S"
                    opt_score = -1

            # 3. Technical Calculations
            t_ltf = get_trend_state(d_ltf)
            t_mtf = get_trend_state(d_mtf)
            t_pri = get_trend_state(d_pri)
            t_htf = get_trend_state(d_htf)
            align_score = t_ltf + t_mtf + t_pri + t_htf

            arrows = {1: f"{Colors.GREEN}▲{Colors.RESET}", -1: f"{Colors.RED}▼{Colors.RESET}",
                      0: f"{Colors.DIM}▬{Colors.RESET}"}
            raw_arrows = f"{arrows[t_ltf]} {arrows[t_mtf]} {arrows[t_pri]} {arrows[t_htf]}"
            align_str = f" {raw_arrows}"

            price = d_ltf['close'].iloc[-1]
            hurst = calculate_hurst(d_ltf['close']).value
            z_score = calculate_z_score(d_ltf, period=20)
            adx = calculate_adx(d_ltf)
            atr = calculate_atr(d_ltf)
            pressure = calculate_candle_pressure(d_ltf)

            fvg_data = detect_fair_value_gaps(d_ltf)
            sweep_data = detect_liquidity_sweep(d_ltf)
            drive_type = check_ohl_drive(d_ltf.iloc[-1])
            vwap_data = calculate_vwap_metrics(d_pri)

            avg_vol = d_ltf['volume'].rolling(20).mean().iloc[-1]
            rvol = d_ltf['volume'].iloc[-1] / avg_vol if avg_vol > 0 else 0

            # 4. Logic & Signals
            context = {'fvg': False, 'sweep': False, 'drive': False, 'vwap_valid': True}
            ctx_label = "WAIT"

            if vwap_data['zone'] == 'EXTREME_PREMIUM': context['vwap_valid'] = False
            if vwap_data['zone'] == 'EXTREME_DISCOUNT': context['vwap_valid'] = False

            signal = "NEUTRAL"
            sig_type = "NONE"
            bias = "NONE"

            if abs(align_score) == 4:
                bias = "IMPULSE"
            elif t_htf == t_ltf and t_htf != t_pri:
                bias = "RESUME"
            elif t_ltf == t_mtf == t_pri and t_ltf != 0:
                bias = "INTRADAY"
            elif t_ltf == t_mtf and t_ltf != t_pri:
                bias = "SCALP"

            if bias != "NONE":
                direction = t_ltf
                z_cap = 2.5 if bias == "IMPULSE" else (2.0 if bias == "RESUME" else 1.5)

                has_fvg = (direction == 1 and fvg_data['type'] == 'BULLISH') or \
                          (direction == -1 and fvg_data['type'] == 'BEARISH')

                if has_fvg:
                    context['fvg'] = True
                    ctx_label = "FVG_TEST"
                if drive_type != "NONE":
                    context['drive'] = True
                    ctx_label = "OHL_DRIVE"

                valid_z = (z_score < z_cap) if direction == 1 else (z_score > -z_cap)
                min_p = 0.45 if bias == "IMPULSE" else 0.60
                valid_p = (pressure > min_p) if direction == 1 else (pressure < (1 - min_p))

                opt_valid = True
                if direction == 1 and "S" in opt_code: opt_valid = False
                if direction == -1 and "B" in opt_code: opt_valid = False

                if has_fvg or context['drive']: valid_p = True

                if valid_z and valid_p and context['vwap_valid'] and opt_valid:
                    signal = f"{bias}_{'BUY' if direction == 1 else 'SELL'}"
                    sig_type = "BUY" if direction == 1 else "SELL"
                    if ctx_label == "WAIT": ctx_label = "GO"
                elif not valid_z:
                    ctx_label = "EXTENDED"
                elif not opt_valid:
                    ctx_label = "OPT_DIV"

            if sweep_data['has_sweep']:
                context['sweep'] = True
                ctx_label = "LIQ_GRAB"
                signal = "SWEEP_BUY" if sweep_data['type'] == 'BULLISH_SWEEP' else "SWEEP_SELL"
                sig_type = "BUY" if "BUY" in signal else "SELL"

            # 5. Quality & Trade Params
            metrics_dict = {'z': z_score, 'hurst': hurst, 'adx': adx, 'pressure': pressure}
            quality = calculate_quality_score(metrics_dict, align_score, context, sig_type, opt_score)
            entry, sl, tp, rr = calculate_trade_params(price, atr, sig_type)

            kelly = 0.0
            if sig_type != "NONE":
                win_prob = DEFAULT_WIN_RATE + ((quality - 50) / 200)
                k = (win_prob - ((1 - win_prob) / rr))
                kelly = min(max(k * KELLY_FRACTION * 100, 0.0), MAX_RISK_PER_TRADE)

            # 6. Formatting & Coloring
            sig_disp = signal.replace("IMPULSE", "IMP").replace("INTRADAY", "DAY").replace("RESUME", "RES")

            # --- COLOR CODING METRICS ---
            def c_val(v, is_good, is_bad=False):
                if is_good: return f"{Colors.GREEN}{v}{Colors.RESET}"
                if is_bad: return f"{Colors.RED}{v}{Colors.RESET}"
                return f"{Colors.DIM}{v}{Colors.RESET}"

            # Z-Score Color
            z_c = c_val(f"{z_score:.1f}", abs(z_score) > 2.0)
            # Volume Color
            v_c = c_val(f"{rvol:.1f}", rvol > 1.5)
            # ADX Color
            a_c = c_val(str(int(adx)), adx > 25)
            # Hurst Color
            h_c = c_val(f"{hurst:.2f}", hurst > 0.60, hurst < 0.45)
            # Pressure Color
            p_c = c_val(f"{pressure:.2f}", pressure > 0.65, pressure < 0.35)
            # Options Color
            o_c = c_val(opt_code, "B" in opt_code, "S" in opt_code)

            met_str = f"Z:{z_c} V:{v_c} A:{a_c} H:{h_c} P:{p_c} O:{o_c}"

            lvl_str = "-"
            risk_str = "-"
            if sig_type != "NONE":
                lvl_str = f"E:{entry:.2f} S:{sl:.2f} T:{tp:.2f}"
                risk_str = f"K:{kelly:.1f}%"

            scan_results.append({
                'symbol': symbol,
                'signal': sig_disp,
                'signal_type': sig_type,
                'context': ctx_label,
                'quality': quality,
                'risk': risk_str,
                'levels': lvl_str,
                'trade_active': sig_type != "NONE"
            })

            ConsoleUI.format_row(symbol, sig_disp, ctx_label, align_str, quality, met_str, lvl_str, risk_str)

        except Exception as e:
            print(f"{ConsoleUI.LEFT_PAD}{symbol:<9} {Colors.RED}Error: {e}{Colors.RESET}")

    ConsoleUI.print_footer(scan_results)


if __name__ == "__main__":
    main()