"""
Utilities for Delta Scanner
Handles ANSI Colors and formatted Table Output.
"""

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
    # --- VISUAL CONFIGURATION ---
    # [FIX] Set to empty string to remove extra spaces at the start
    LEFT_PAD = ""

    # Column Widths (Total: ~148 chars)
    W_SYM = 9
    W_SIG = 10
    W_CTX = 11
    W_ALN = 10      # Matches "L|M|P|H" (7 chars + padding)
    W_Q   = 3
    W_MET = 41
    W_LVL = 39
    W_RSK = 6

    TOTAL_WIDTH = 148

    @staticmethod
    def print_line(char="-"):
        print(f"{ConsoleUI.LEFT_PAD}{Colors.DIM}{char * ConsoleUI.TOTAL_WIDTH}{Colors.RESET}")

    @staticmethod
    def print_double_line():
        print(f"{ConsoleUI.LEFT_PAD}{Colors.BOLD}{'=' * ConsoleUI.TOTAL_WIDTH}{Colors.RESET}")

    @staticmethod
    def header(title, subtitle):
        ConsoleUI.print_double_line()
        print(f"{ConsoleUI.LEFT_PAD}{Colors.BOLD}{Colors.CYAN}{title:<105}{Colors.RESET} | {subtitle}")
        ConsoleUI.print_double_line()

        # Header Construction
        h_str = (
            f"{ConsoleUI.LEFT_PAD}"
            f"{'SYMBOL':<{ConsoleUI.W_SYM}} {'SIGNAL':<{ConsoleUI.W_SIG}} {'CONTEXT':<{ConsoleUI.W_CTX}} "
            f"{' L|M|P|H':<{ConsoleUI.W_ALN}} {'Q':<{ConsoleUI.W_Q}} | "
            f"{'METRICS (Z/V/H/P)':<{ConsoleUI.W_MET}} | {'TRADE LEVELS':<{ConsoleUI.W_LVL}} | {'RISK':<{ConsoleUI.W_RSK}}"
        )
        print(f"{Colors.BOLD}{h_str}{Colors.RESET}")
        ConsoleUI.print_line()

    @staticmethod
    def format_row(sym, signal, context, align_str, qual, metrics, levels, risk):
        # Color Logic
        c_sig = Colors.DIM
        if "BUY" in signal: c_sig = Colors.GREEN
        elif "SELL" in signal: c_sig = Colors.RED

        c_ctx = Colors.RESET
        if "FVG" in context or "GRAB" in context: c_ctx = Colors.YELLOW
        elif "DRIVE" in context: c_ctx = Colors.MAGENTA

        # Row Construction
        row = (
            f"{ConsoleUI.LEFT_PAD}"
            f"{sym:<{ConsoleUI.W_SYM}} {c_sig}{signal:<{ConsoleUI.W_SIG}}{Colors.RESET} "
            f"{c_ctx}{context:<{ConsoleUI.W_CTX}}{Colors.RESET} {align_str} "
            f"{qual:<{ConsoleUI.W_Q}} | {metrics:<{ConsoleUI.W_MET}} | {levels:<{ConsoleUI.W_LVL}} | {risk:<{ConsoleUI.W_RSK}}"
        )
        print(row)