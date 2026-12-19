"""Stand-ins for the Delta API, shared by the tests."""

HOUR = 3600


class FakeReply:
    def __init__(self, body, status=200, headers=None):
        self.body = body
        self.status_code = status
        self.headers = headers or {}

    def json(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


class FakeSession:
    """Replaces requests.Session.

    `routes` maps the end of a URL to a function of the query params. The function returns
    either a JSON body or a FakeReply. Anything unrouted is a 404.
    """

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, params=None, headers=None, timeout=None):
        params = dict(params or {})
        self.calls.append({"url": url, "params": params, "headers": dict(headers or {}), "timeout": timeout})
        for suffix, handler in self.routes.items():
            if url.endswith(suffix):
                reply = handler(params)
                return reply if isinstance(reply, FakeReply) else FakeReply(reply)
        return FakeReply({"success": False}, status=404)

    def params_for(self, suffix):
        return [c["params"] for c in self.calls if c["url"].endswith(suffix)]


def ok(result):
    return {"success": True, "result": result}


def rising_candles(start, count, step):
    """`count` candles climbing one point each, newest first like the API sends them."""
    rows = [
        {"time": start + i * step, "open": 100 + i, "high": 101 + i, "low": 99 + i,
         "close": 100.5 + i, "volume": 10 + i}
        for i in range(count)
    ]
    return rows[::-1]


def option_tickers():
    return [
        {"symbol": "C-BTC-70000-010826", "strike_price": "70000", "oi": "120"},
        {"symbol": "C-BTC-72000-010826", "strike_price": "72000", "oi": "300"},
        {"symbol": "C-BTC-72000-020826", "strike_price": "72000", "oi": "50"},
        {"symbol": "P-BTC-68000-010826", "strike_price": "68000", "oi": "400"},
        {"symbol": "P-BTC-66000-010826", "strike_price": "66000", "oi": "100"},
        {"symbol": "C-ETH-3000-010826", "strike_price": "3000", "oi": "999"},
        {"symbol": "BTCUSD", "oi": "5"},
    ]
