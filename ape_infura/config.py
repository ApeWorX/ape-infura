from typing import Any, Literal

from ape.api.config import PluginConfig
from ape.utils import RetrySettings
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_settings import SettingsConfigDict

InfuraPlan = Literal["free", "developer", "team"]

# Retry presets per Infura plan.
#
# Infura limits throughput in credits per second, per plan
# (https://docs.infura.io/get-started/pricing):
#
#     free (Core):   500 credits/s
#     developer:   4,000 credits/s
#     team:       40,000 credits/s
#
# A throughput limit (HTTP 429) clears as soon as the per-second window resets, so
# waiting about a second is enough on every plan. What differs is how likely a
# client is to be limited and how quickly it can afford to try again:
#
# * "free" has the smallest budget (about 6 "eth_call" requests per second at
#   80 credits each), so requests are the most likely to be limited and to stay
#   limited while other requests share the key. It keeps the original defaults:
#   start at 500 ms and back off up to 8 s.
# * "developer" has 8x the throughput of free, so collisions clear sooner:
#   start at 250 ms and cap waits at 4 s.
# * "team" has 80x the throughput of free, so a short pause is usually enough:
#   start at 100 ms and cap waits at 2 s.
#
# Every preset retries up to 5 times. Higher plans get shorter delays rather than
# more retries, so a genuinely stuck request still fails in bounded time.
PLAN_RETRY_PRESETS: dict[str, RetrySettings] = {
    "free": RetrySettings(
        max_retries=5,
        min_retry_delay=500,
        max_retry_delay=8_000,
        retry_jitter=250,
    ),
    "developer": RetrySettings(
        max_retries=5,
        min_retry_delay=250,
        max_retry_delay=4_000,
        retry_jitter=125,
    ),
    "team": RetrySettings(
        max_retries=5,
        min_retry_delay=100,
        max_retry_delay=2_000,
        retry_jitter=50,
    ),
}


class RetryOverrides(BaseModel):
    """
    Retry settings a user set explicitly. Unset fields (None) fall back to the
    preset for the configured plan.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    min_retry_delay: int | None = Field(default=None, ge=0)
    retry_backoff_factor: float | None = Field(default=None, ge=1)
    max_retry_delay: int | None = Field(default=None, ge=0)
    max_retries: int | None = Field(default=None, ge=0)
    retry_jitter: int | None = Field(default=None, ge=0)
    retry_status_codes: list[int] | None = None
    respect_retry_after: bool | None = None

    @model_validator(mode="before")
    @classmethod
    def _accept_retry_settings(cls, value: Any) -> Any:
        if isinstance(value, RetrySettings):
            # A fully specified RetrySettings sets every field.
            return value.model_dump()
        return value


class InfuraConfig(PluginConfig):
    """
    Settings for the Infura provider.

    Infura rate-limits requests that exceed your plan's credits-per-second
    throughput (HTTP 429). Ape retries those requests, and requests that
    Infura reports as temporarily unavailable (HTTP 503), with exponential
    backoff and jitter.

    Set your Infura plan as a shortcut for retry settings suited to it::

        infura:
          plan: developer

    Or set individual retry settings (delays are in milliseconds). Anything you
    set here overrides the plan's preset::

        infura:
          plan: developer
          retry:
            max_retries: 8

    Environment variables work too::

        APE_INFURA_PLAN=team
        APE_INFURA_RETRY__MAX_RETRIES=8
    """

    plan: InfuraPlan | None = None
    """
    Your Infura plan ("free", "developer" or "team"), used as a shortcut for
    retry settings. "None" behaves like "free".
    """

    retry: RetryOverrides = Field(default_factory=RetryOverrides)
    """Retry settings that override the preset for the configured plan."""

    model_config = SettingsConfigDict(
        extra="allow", env_prefix="APE_INFURA_", env_nested_delimiter="__"
    )

    def get_retry_settings(self) -> RetrySettings:
        """
        The retry settings Ape uses: the preset for the configured plan, with any
        explicitly configured retry fields applied on top.
        """
        preset = PLAN_RETRY_PRESETS[self.plan or "free"]
        overrides = self.retry.model_dump(exclude_none=True)
        return RetrySettings.model_validate({**preset.model_dump(), **overrides})
