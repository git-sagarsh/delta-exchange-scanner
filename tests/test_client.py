import pytest
import requests

from delta_scanner import client as client_module
from delta_scanner.client import DeltaAPIError, DeltaClient, DeltaUnreachable
from tests.fakes import FakeReply, FakeSession, ok


@pytest.fixture
def naps(monkeypatch):
    """Record sleeps instead of taking them."""
    taken = []
    monkeypatch.setattr(client_module.time, "sleep", taken.append)
    return taken


def test_get_returns_the_result_field():
    session = FakeSession({"/v2/tickers": lambda p: ok([{"symbol": "BTCUSD"}])})
    assert DeltaClient(session=session).get("/v2/tickers", {"a": 1}) == [{"symbol": "BTCUSD"}]

    call = session.calls[0]
    assert call["url"] == "https://api.india.delta.exchange/v2/tickers"
    assert call["params"] == {"a": 1}
    assert call["timeout"] == 15.0
    assert call["headers"]["User-Agent"].startswith("delta-exchange-scanner/")


def test_a_404_fails_without_retrying(naps):
    session = FakeSession({})
    with pytest.raises(DeltaAPIError, match="HTTP 404"):
        DeltaClient(session=session).get("/v2/nope")
    assert len(session.calls) == 1 and naps == []


def test_a_rate_limit_waits_for_the_reset_then_retries(naps):
    replies = [FakeReply({}, status=429, headers={"X-RATE-LIMIT-RESET": "2500"}), FakeReply(ok("fine"))]
    session = FakeSession({"/v2/tickers": lambda p: replies.pop(0)})
    assert DeltaClient(session=session).get("/v2/tickers") == "fine"
    assert naps == [2.5]


def test_server_errors_are_retried_with_backoff_then_give_up(naps):
    session = FakeSession({"/v2/tickers": lambda p: FakeReply({}, status=503)})
    with pytest.raises(DeltaAPIError, match="HTTP 503"):
        DeltaClient(session=session, retries=2, backoff=1.0).get("/v2/tickers")
    assert len(session.calls) == 3
    assert naps == [1.0, 2.0]


def test_a_dropped_connection_is_retried(naps):
    attempts = []

    def flaky(params):
        attempts.append(params)
        if len(attempts) == 1:
            raise requests.ConnectionError("reset")
        return ok(42)

    assert DeltaClient(session=FakeSession({"/v2/x": flaky})).get("/v2/x") == 42
    assert len(naps) == 1


def test_an_api_level_error_is_raised_with_its_message():
    session = FakeSession({"/v2/x": lambda p: {"success": False, "error": {"code": "bad_schema"}}})
    with pytest.raises(DeltaAPIError, match="bad_schema"):
        DeltaClient(session=session).get("/v2/x")


def test_a_non_json_reply_is_an_api_error():
    session = FakeSession({"/v2/x": lambda p: FakeReply(ValueError("not json"))})
    with pytest.raises(DeltaAPIError, match="not JSON"):
        DeltaClient(session=session).get("/v2/x")


def test_no_reply_at_all_is_reported_as_unreachable():
    def dead(params):
        raise requests.ConnectionError("refused")

    session = FakeSession({"/v2/x": dead})
    with pytest.raises(DeltaUnreachable, match="no reply from"):
        DeltaClient(session=session, backoff=0).get("/v2/x")
    assert len(session.calls) == 3


def test_an_http_error_is_not_unreachable():
    session = FakeSession({"/v2/x": lambda params: FakeReply({}, status=403)})
    with pytest.raises(DeltaAPIError) as caught:
        DeltaClient(session=session, backoff=0).get("/v2/x")
    assert not isinstance(caught.value, DeltaUnreachable)
