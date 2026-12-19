"""Minimal client for the public Delta Exchange REST API. No key, read-only."""
import time

import requests

from delta_scanner import config

_RETRY_STATUSES = {429, 500, 502, 503, 504}
_MAX_WAIT_S = 10.0


class DeltaAPIError(RuntimeError):
    """The API could not be reached, or it answered with an error."""


class DeltaUnreachable(DeltaAPIError):
    """No reply at all: no network, a wrong host, a proxy or firewall in the way."""


class DeltaClient:
    def __init__(self, base_url=None, session=None, timeout=15.0, retries=2, backoff=1.0):
        self.base_url = (base_url or config.BASE_URL).rstrip("/")
        self.session = session or requests.Session()
        self.timeout = timeout
        self.retries = retries
        self.backoff = backoff
        self.headers = {"Accept": "application/json", "User-Agent": config.USER_AGENT}

    def get(self, path, params=None):
        """GET `path` and return the `result` field of the reply.

        Rate limits, server errors and dropped connections are retried a couple of times;
        anything else raises DeltaAPIError straight away. If the last attempt got no reply at
        all the error is a DeltaUnreachable.
        """
        url = f"{self.base_url}{path}"
        error = f"{path}: no attempt made"
        answered = False
        for attempt in range(self.retries + 1):
            wait = self.backoff * 2 ** attempt
            try:
                reply = self.session.get(url, params=params, headers=self.headers, timeout=self.timeout)
            except requests.RequestException as exc:
                error = f"no reply from {self.base_url} ({type(exc).__name__})"
                answered = False
            else:
                answered = True
                if reply.status_code == 200:
                    return self._result(path, reply)
                error = f"HTTP {reply.status_code} on {path}"
                if reply.status_code not in _RETRY_STATUSES:
                    break
                wait = self._rate_limit_wait(reply) or wait
            if attempt < self.retries:
                time.sleep(min(wait, _MAX_WAIT_S))
        raise DeltaAPIError(error) if answered else DeltaUnreachable(error)

    @staticmethod
    def _rate_limit_wait(reply):
        # On a 429 Delta says how long until the window resets, in milliseconds.
        try:
            return float(reply.headers["X-RATE-LIMIT-RESET"]) / 1000
        except (AttributeError, KeyError, TypeError, ValueError):
            return None

    @staticmethod
    def _result(path, reply):
        try:
            body = reply.json()
        except ValueError:
            raise DeltaAPIError(f"{path}: reply was not JSON") from None
        if not isinstance(body, dict) or not body.get("success"):
            detail = body.get("error") if isinstance(body, dict) else body
            raise DeltaAPIError(f"{path}: {str(detail or body)[:160]}")
        return body.get("result")
