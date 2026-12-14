import os

import pytest
from ape.exceptions import RateLimitRetryError
from ape.utils import RetrySettings
from ape_ethereum.retry import RetryingHTTPProvider

from ape_infura.config import InfuraConfig


@pytest.fixture(autouse=True)
def _no_ci_retry_env(monkeypatch):
    # CI tunes the retry settings via the environment; these tests use the defaults.
    for name in list(os.environ):
        if name.startswith("APE_INFURA_RETRY"):
            monkeypatch.delenv(name, raising=False)


@pytest.fixture
def infura(networks, offline_infura_key):
    return networks.ethereum.sepolia.get_provider("infura")


def test_infura_defaults():
    retry = InfuraConfig().retry
    assert isinstance(retry, RetrySettings)
    assert retry.max_retries == 5
    assert retry.min_retry_delay == 500
    assert retry.max_retry_delay == 8_000
    assert retry.retry_jitter == 250
    assert retry.retry_status_codes == [429, 503]


def test_config_flows_into_provider(infura):
    assert infura.retry_settings == InfuraConfig().retry
    assert infura.retry_settings.max_retries == 5


def test_provider_settings_override(networks, offline_infura_key):
    provider = networks.ethereum.sepolia.get_provider(
        "infura", provider_settings={"retry": {"max_retries": 2}}
    )
    assert provider.retry_settings.max_retries == 2
    # Unspecified values keep Infura's defaults.
    assert provider.retry_settings.min_retry_delay == 500
    assert provider.retry_settings.max_retry_delay == 8_000


def test_nested_env_override_keeps_infura_defaults(monkeypatch):
    monkeypatch.setenv("APE_INFURA_RETRY__MAX_RETRIES", "9")
    retry = InfuraConfig().retry
    assert retry.max_retries == 9
    assert retry.min_retry_delay == 500
    assert retry.max_retry_delay == 8_000


def test_connect_installs_retrying_http_provider(mocker, infura):
    mocker.patch.object(type(infura), "_needs_poa_middleware", False)
    mocker.patch.object(
        type(infura), "client_version", new_callable=mocker.PropertyMock, return_value="Geth"
    )
    infura.connect()
    try:
        candidates = getattr(infura.web3.provider, "providers", [infura.web3.provider])
        found = []
        for candidate in candidates:
            try:
                instance = candidate() if callable(candidate) else candidate
            except Exception:  # noqa: BLE001
                continue
            if isinstance(instance, RetryingHTTPProvider):
                found.append(instance)

        assert found
        assert found[0].retry_settings == infura.retry_settings
    finally:
        infura.disconnect()


class _BadStatusError(Exception):
    def __init__(self, status_code: int):
        super().__init__(f"Handshake status {status_code}")
        self.status_code = status_code
        self.resp_headers: dict = {}


def _fake_websocket(outcomes: list):
    class FakeWebSocket:
        calls = 0

        def connect(self, uri, **kwargs):
            FakeWebSocket.calls += 1
            if outcomes:
                raise outcomes.pop(0)

    return FakeWebSocket


def test_connect_websocket_retries_rate_limited_handshake(mocker, infura, monkeypatch):
    mocker.patch("ape.utils.rpc.time.sleep")
    fake = _fake_websocket([_BadStatusError(429)])
    monkeypatch.setattr("websocket.WebSocket", fake)
    assert isinstance(infura.connect_websocket(), fake)
    assert fake.calls == 2


def test_connect_websocket_exhaustion(mocker, infura, monkeypatch):
    mocker.patch("ape.utils.rpc.time.sleep")
    fake = _fake_websocket([_BadStatusError(429)] * 20)
    monkeypatch.setattr("websocket.WebSocket", fake)
    with pytest.raises(RateLimitRetryError, match="websocket handshake"):
        infura.connect_websocket()

    assert fake.calls == infura.retry_settings.max_retries + 1
