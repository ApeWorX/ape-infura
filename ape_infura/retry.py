"""Retry helpers for requests that Infura rate-limits."""

import random
import time
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, TypeVar

from ape.exceptions import ProviderError
from requests import HTTPError
from web3 import HTTPProvider

from ape_infura.config import InfuraConfig

RETRYABLE_STATUS_CODES = frozenset({429, 503})

T = TypeVar("T")


class RateLimitRetryError(ProviderError):
    """Raised when a request is still rate-limited after all retries."""


def parse_retry_after(headers: Mapping[str, Any] | None) -> float | None:
    """Return the Retry-After header in seconds, if present and valid."""
    if not headers:
        return None

    value = None
    for key, val in headers.items():
        if str(key).lower() == "retry-after":
            value = val
            break

    if value is None:
        return None

    value = str(value).strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass

    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None

    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())


def retry_delay(attempt: int, config: InfuraConfig, retry_after: float | None = None) -> float:
    """Seconds to wait before retry number 'attempt' (starting at 0)."""
    delay = min(config.backoff_max, config.backoff_base * 2**attempt)
    if retry_after is not None:
        delay = min(config.backoff_max, max(delay, retry_after))
    return delay + random.uniform(0, config.backoff_jitter)


def call_with_retry(
    func: Callable[[], T],
    config: InfuraConfig,
    get_rate_limit: Callable[[Exception], tuple[bool, Mapping[str, Any] | None]],
    describe: str,
    sleep: Callable[[float], None] | None = None,
) -> T:
    """
    Call 'func' and retry while 'get_rate_limit' says the error is a rate limit.
    """
    sleep = sleep or time.sleep
    attempt = 0
    while True:
        try:
            return func()
        except Exception as err:
            is_rate_limit, headers = get_rate_limit(err)
            if not is_rate_limit:
                raise

            if attempt >= config.max_retries:
                raise RateLimitRetryError(
                    f"{describe} was rate-limited (HTTP 429/503) and still failed after "
                    f"{config.max_retries} retries: {err}"
                ) from err

            sleep(retry_delay(attempt, config, parse_retry_after(headers)))
            attempt += 1


def _http_rate_limit(err: Exception) -> tuple[bool, Mapping[str, Any] | None]:
    if (
        isinstance(err, HTTPError)
        and err.response is not None
        and err.response.status_code in RETRYABLE_STATUS_CODES
    ):
        return True, err.response.headers
    return False, None


class RetryingHTTPProvider(HTTPProvider):
    """
    An HTTP provider that retries HTTP 429 and 503 responses with exponential
    backoff and jitter, honoring Retry-After when Infura sends it.
    """

    def __init__(self, *args, retry_config: InfuraConfig | None = None, **kwargs):
        super().__init__(*args, **kwargs)
        self.retry_config = retry_config or InfuraConfig()

    def _post(self, request_data: bytes) -> bytes:
        if (uri := self.endpoint_uri) is None:
            raise ValueError("No endpoint URI configured.")

        return self._request_session_manager.make_post_request(
            uri, request_data, **self.get_request_kwargs()
        )

    def _make_request(self, method, request_data: bytes) -> bytes:
        # Overrides HTTPProvider._make_request, whose built-in retry does not
        # add jitter or honor Retry-After and only covers allowlisted methods.
        return call_with_retry(
            lambda: self._post(request_data),
            self.retry_config,
            _http_rate_limit,
            f"Infura request '{method}'",
        )

    def make_batch_request(self, batch_requests):
        request_data = self.encode_batch_rpc_request(batch_requests)
        raw_response = call_with_retry(
            lambda: self._post(request_data),
            self.retry_config,
            _http_rate_limit,
            "Infura batch request",
        )
        return self.decode_rpc_response(raw_response)


def _ws_rate_limit(err: Exception) -> tuple[bool, Mapping[str, Any] | None]:
    status = getattr(err, "status_code", None)
    if status in RETRYABLE_STATUS_CODES:
        return True, getattr(err, "resp_headers", None)
    return False, None


def connect_websocket(
    uri: str,
    config: InfuraConfig | None = None,
    websocket_factory: Callable[[], Any] | None = None,
    sleep: Callable[[float], None] | None = None,
    **kwargs: Any,
) -> Any:
    """
    Open a websocket connection, retrying when the handshake is rejected with
    HTTP 429 or 503 (exponential backoff with jitter, honoring Retry-After).

    Returns the connected websocket. Raises RateLimitRetryError if the
    handshake is still rate-limited after all retries.
    """
    if websocket_factory is None:
        import websocket

        websocket_factory = websocket.WebSocket

    def connect() -> Any:
        ws = websocket_factory()
        ws.connect(uri, **kwargs)
        return ws

    return call_with_retry(
        connect,
        config or InfuraConfig(),
        _ws_rate_limit,
        "Infura websocket handshake",
        sleep=sleep,
    )
