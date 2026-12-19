"""
Utilities for Delta Scanner v2.2
Optimized for 147-char Laptop Width with Smart ANSI Alignment.
"""
import re

class Colors:
    RESET = "\033[0m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN = "\033[96m"
    WHITE = "\033[97m"
    BOLD = "\033[1m"
    DIM = "\033[2m"

class ConsoleUI:
    LEFT_PAD = ""

    # --- OPTIMIZED WIDTHS (TOTAL: ~147 chars) ---
    W_SYM = 9
    W_SIG = 11
    W_CTX = 11
    W_ALN = 9
    W_Q   = 3
    # Metrics needs space for Z/V/A/H/P/O
    W_MET = 43
    W_LVL = 35
    W_RSK = 6

    # Sum + Separators (~13 chars) = ~140-145 chars
    TOTAL_WIDTH = 147

    @staticmethod
    def _visible_len(s: str) -> int:
        """Calculates length of string ignoring ANSI color codes."""
        ansi_escape = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
        return len(ansi_escape.sub('', str(s)))

    @staticmethod
    def pad_col(text: str, width: int) -> str:
        """Pads a string to specific visual width, respecting colors."""
        vis_len = ConsoleUI._visible_len(text)
        padding = max(0, width - vis_len)
        return text + (" " * padding)

    @staticmethod
    def print_line(char="-"):
        print(f"{ConsoleUI.LEFT_PAD}{Colors.DIM}{char * ConsoleUI.TOTAL_WIDTH}{Colors.RESET}")

    @staticmethod
    def print_double_line():
        print(f"{ConsoleUI.LEFT_PAD}{Colors.BOLD}{'=' * ConsoleUI.TOTAL_WIDTH}{Colors.RESET}")

    @staticmethod
    def header(title, subtitle):
        ConsoleUI.print_double_line()
        # Title alignment
        print(f"{ConsoleUI.LEFT_PAD}{Colors.BOLD}{Colors.CYAN}{title:<105}{Colors.RESET} | {subtitle}")
        ConsoleUI.print_double_line()

        # Header Construction (Standard python padding works here as headers have no colors)
        h_str = (
            f"{ConsoleUI.LEFT_PAD}"
            f"{'SYMBOL':<{ConsoleUI.W_SYM}} {'SIGNAL':<{ConsoleUI.W_SIG}} {'CONTEXT':<{ConsoleUI.W_CTX}} "
            f"{'L|M|P|H':<{ConsoleUI.W_ALN}} {'Q':<{ConsoleUI.W_Q}} | "
            f"{'METRICS (Z/V/A/H/P/O)':<{ConsoleUI.W_MET}} | {'TRADE LEVELS':<{ConsoleUI.W_LVL}} | {'RISK':<{ConsoleUI.W_RSK}}"
        )
        print(f"{Colors.BOLD}{h_str}{Colors.RESET}")
        ConsoleUI.print_line()

    @staticmethod
    def format_row(sym, signal, context, align_str, qual, metrics, levels, risk):
        # 1. Apply Colors to Status Columns
        c_sig = Colors.DIM
        if "BUY" in signal: c_sig = Colors.GREEN
        elif "SELL" in signal: c_sig = Colors.RED
        elif "SWEEP" in signal: c_sig = Colors.MAGENTA

        c_ctx = Colors.RESET
        if "FVG" in context or "GRAB" in context: c_ctx = Colors.YELLOW
        elif "DRIVE" in context: c_ctx = Colors.CYAN
        elif "SQUEEZE" in context: c_ctx = Colors.MAGENTA

        # 2. Construct Colored Strings
        s_sig = f"{c_sig}{signal}{Colors.RESET}"
        s_ctx = f"{c_ctx}{context}{Colors.RESET}"

        # 3. Use Smart Padding for Alignment
        row = (
            f"{ConsoleUI.LEFT_PAD}"
            f"{ConsoleUI.pad_col(sym, ConsoleUI.W_SYM)} "
            f"{ConsoleUI.pad_col(s_sig, ConsoleUI.W_SIG)} "
            f"{ConsoleUI.pad_col(s_ctx, ConsoleUI.W_CTX)} "
            f"{ConsoleUI.pad_col(align_str, ConsoleUI.W_ALN)} "
            f"{ConsoleUI.pad_col(str(qual), ConsoleUI.W_Q)} | "
            f"{ConsoleUI.pad_col(metrics, ConsoleUI.W_MET)} | "
            f"{ConsoleUI.pad_col(levels, ConsoleUI.W_LVL)} | "
            f"{ConsoleUI.pad_col(risk, ConsoleUI.W_RSK)}"
        )
        print(row)

    @staticmethod
    def print_footer(scan_results):
        ConsoleUI.print_double_line()
        print(f"\n{Colors.BOLD}=== v17.3 EXECUTIVE INTELLIGENCE ==={Colors.RESET}\n")

        whales = [r for r in scan_results if r['quality'] >= 75 and r['signal_type'] != "NONE"]
        print(f"{Colors.BOLD}[!] WHALE ACTIVITY (Quality >= 75):{Colors.RESET}")
        if not whales:
            print(f"  {Colors.DIM}(No high-conviction setups found){Colors.RESET}")
        else:
            for w in whales:
                c = Colors.GREEN if "BUY" in w['signal'] else Colors.RED
                print(f"  {c}{w['symbol']:<9}{Colors.RESET} [{w['context']}]: {w['signal']} | Conf: {w['quality']}%")

        print(f"\n{Colors.BOLD}Risk & Sizing (quarter-Kelly, capped at 5%):{Colors.RESET}")
        actionable = [r for r in scan_results if r['trade_active']]
        if not actionable:
             print(f"  {Colors.DIM}(No actionable trades){Colors.RESET}")
        else:
            for a in actionable:
                c = Colors.GREEN if "BUY" in a['signal'] else Colors.RED
                entry = a['levels'].split(' ')[0] if 'E:' in a['levels'] else 'Market'
                print(f"  {c}{a['symbol']:<9}{Colors.RESET}: Allocation {a['risk']} | Entry: {entry}")

        print(f"\n{Colors.DIM}[DONE] Single-pass scan completed successfully.{Colors.RESET}")