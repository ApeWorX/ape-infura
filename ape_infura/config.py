from ape.api.config import PluginConfig
from pydantic_settings import SettingsConfigDict


class InfuraConfig(PluginConfig):
    """
    Settings for retrying requests that Infura rate-limits (HTTP 429) or
    reports as temporarily unavailable (HTTP 503).

    Configure in ``ape-config.yaml``::

        infura:
          max_retries: 5
          backoff_base: 0.5
          backoff_max: 8.0
    """

    max_retries: int = 5
    """How many times to retry a rate-limited request before giving up."""

    backoff_base: float = 0.5
    """Seconds to wait before the first retry. Doubles on each later retry."""

    backoff_max: float = 8.0
    """Upper bound, in seconds, on the wait before any single retry."""

    backoff_jitter: float = 0.25
    """Up to this many seconds of random jitter are added to each wait."""

    model_config = SettingsConfigDict(extra="allow", env_prefix="APE_INFURA_")
