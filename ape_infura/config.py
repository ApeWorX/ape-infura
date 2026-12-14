from ape.api.config import PluginConfig
from ape.utils import RetrySettings
from pydantic import Field
from pydantic_settings import SettingsConfigDict


class InfuraConfig(PluginConfig):
    """
    Settings for the Infura provider.

    Infura rate-limits requests that exceed your plan's credits-per-second
    throughput (HTTP ``429``). Ape retries those requests, and requests that
    Infura reports as temporarily unavailable (HTTP ``503``), with exponential
    backoff and jitter.

    Configure the retries in ``ape-config.yaml`` (delays are in milliseconds)::

        infura:
          retry:
            max_retries: 8
            max_retry_delay: 30000

    Or with environment variables, either as JSON or per setting::

        APE_INFURA_RETRY='{"max_retries": 8}'
        APE_INFURA_RETRY__MAX_RETRIES=8
    """

    retry: RetrySettings = Field(
        default_factory=lambda: RetrySettings(
            max_retries=5,
            min_retry_delay=500,
            max_retry_delay=8_000,
            retry_jitter=250,
        )
    )
    """How Ape retries requests that Infura rate-limits."""

    model_config = SettingsConfigDict(
        extra="allow", env_prefix="APE_INFURA_", env_nested_delimiter="__"
    )
