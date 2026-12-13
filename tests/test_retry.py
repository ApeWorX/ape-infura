from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import pytest
from requests import HTTPError, Response

from ape_infura.config import InfuraConfig
from ape_infura.retry import (
    RateLimitRetryError,
    RetryingHTTPProvider,
    connect_websocket,
    parse_retry_after,
    retry_delay,
)


def _http_error(status: int, headers: dict | None = None) -> HTTPError:
    response = Response()
    response.status_code = status
    response.headers.update(headers or {})
    return HTTPError(f"{status} error", response=response)


@pytest.fixture(autouse=True)
def _default_retry_settings(monkeypatch):
    # CI tunes the retry settings via the environment; these tests use the defaults.
    for name in ("MAX_RETRIES", "BACKOFF_BASE", "BACKOFF_MAX", "BACKOFF_JITTER"):
        monkeypatch.delenv(f"APE_INFURA_{name}", raising=False)


@pytest.fixture
def sleeps(mocker):
    return mocker.patch("time.sleep")


@pytest.fixture
def config():
    return InfuraConfig(backoff_jitter=0)


def _provider(mocker, config, outcomes):
    provider = RetryingHTTPProvider("https://example.invalid", retry_config=config)
    post = mocker.patch.object(provider, "_post", side_effect=outcomes)
    return provider, post


def test_http_retries_429_then_succeeds(mocker, sleeps, config):
    provider, post = _provider(mocker, config, [_http_error(429), _http_error(503), b"{}"])
    assert provider._make_request("eth_blockNumber", b"{}") == b"{}"
    assert post.call_count == 3
    assert [c.args[0] for c in sleeps.call_args_list] == [0.5, 1.0]


def test_http_retries_all_methods(mocker, sleeps, config):
    # web3's built-in retry only covers an allowlist that excludes this method.
    provider, post = _provider(mocker, config, [_http_error(429), b"{}"])
    assert provider._make_request("eth_sendTransaction", b"{}") == b"{}"
    assert post.call_count == 2


def test_http_honors_retry_after(mocker, sleeps, config):
    provider, post = _provider(mocker, config, [_http_error(429, {"Retry-After": "3"}), b"{}"])
    provider._make_request("eth_chainId", b"{}")
    assert sleeps.call_args_list[0].args[0] == 3.0


def test_http_retry_after_is_capped(mocker, sleeps, config):
    provider, _ = _provider(mocker, config, [_http_error(429, {"Retry-After": "600"}), b"{}"])
    provider._make_request("eth_chainId", b"{}")
    assert sleeps.call_args_list[0].args[0] == config.backoff_max


def test_http_backoff_is_capped_and_jittered(mocker, sleeps):
    config = InfuraConfig(backoff_jitter=0.25)
    mocker.patch("ape_infura.retry.random.uniform", return_value=0.1)
    provider, _ = _provider(mocker, config, [_http_error(429)] * 5 + [b"{}"])
    provider._make_request("eth_chainId", b"{}")
    delays = [c.args[0] for c in sleeps.call_args_list]
    assert delays == pytest.approx([0.6, 1.1, 2.1, 4.1, 8.1])


def test_http_exhaustion_raises_clear_error(mocker, sleeps, config):
    provider, post = _provider(mocker, config, [_http_error(429)] * 10)
    with pytest.raises(RateLimitRetryError, match="still failed after 5 retries"):
        provider._make_request("eth_chainId", b"{}")
    assert post.call_count == 6


def test_http_does_not_retry_other_errors(mocker, sleeps, config):
    provider, post = _provider(mocker, config, [_http_error(401)])
    with pytest.raises(HTTPError):
        provider._make_request("eth_chainId", b"{}")
    assert post.call_count == 1


def test_http_max_retries_zero_disables_retries(mocker, sleeps):
    provider, post = _provider(mocker, InfuraConfig(max_retries=0), [_http_error(429)])
    with pytest.raises(RateLimitRetryError, match="after 0 retries"):
        provider._make_request("eth_chainId", b"{}")
    assert post.call_count == 1


def test_batch_request_retries(mocker, sleeps, config):
    provider, post = _provider(mocker, config, [_http_error(429), b"[]"])
    assert provider.make_batch_request([("eth_chainId", [])]) == []
    assert post.call_count == 2


def test_parse_retry_after():
    assert parse_retry_after({"retry-after": "2"}) == 2.0
    assert parse_retry_after({}) is None
    assert parse_retry_after(None) is None
    assert parse_retry_after({"Retry-After": "soon"}) is None
    future = datetime.now(timezone.utc) + timedelta(seconds=30)
    parsed = parse_retry_after({"Retry-After": format_datetime(future, usegmt=True)})
    assert parsed is not None
    assert 25 <= parsed <= 30


def test_retry_delay_defaults():
    config = InfuraConfig()
    assert config.max_retries == 5
    for attempt in range(8):
        delay = retry_delay(attempt, config)
        assert delay <= config.backoff_max + config.backoff_jitter


class _BadStatusError(Exception):
    def __init__(self, status_code, headers=None):
        super().__init__(f"Handshake status {status_code}")
        self.status_code = status_code
        self.resp_headers = headers or {}


class _FakeWebSocket:
    outcomes: list = []
    instances = 0

    def __init__(self):
        type(self).instances += 1

    def connect(self, uri, **kwargs):
        outcome = type(self).outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        self.uri = uri


@pytest.fixture
def fake_ws():
    _FakeWebSocket.instances = 0
    return _FakeWebSocket


def test_websocket_retries_429_then_succeeds(sleeps, config, fake_ws):
    fake_ws.outcomes = [_BadStatusError(429), "ok"]
    ws = connect_websocket("wss://example.invalid", config=config, websocket_factory=fake_ws)
    assert isinstance(ws, fake_ws)
    assert fake_ws.instances == 2
    assert sleeps.call_count == 1


def test_websocket_honors_retry_after(sleeps, config, fake_ws):
    fake_ws.outcomes = [_BadStatusError(503, {"Retry-After": "2"}), "ok"]
    connect_websocket("wss://example.invalid", config=config, websocket_factory=fake_ws)
    assert sleeps.call_args_list[0].args[0] == 2.0


def test_websocket_exhaustion_raises_clear_error(sleeps, config, fake_ws):
    fake_ws.outcomes = [_BadStatusError(429) for _ in range(10)]
    with pytest.raises(RateLimitRetryError, match="websocket handshake.*after 5 retries"):
        connect_websocket("wss://example.invalid", config=config, websocket_factory=fake_ws)
    assert fake_ws.instances == 6


def test_websocket_does_not_retry_other_errors(sleeps, config, fake_ws):
    fake_ws.outcomes = [_BadStatusError(401)]
    with pytest.raises(_BadStatusError):
        connect_websocket("wss://example.invalid", config=config, websocket_factory=fake_ws)
    assert fake_ws.instances == 1
