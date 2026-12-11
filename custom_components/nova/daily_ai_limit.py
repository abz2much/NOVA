"""The daily AI limit: a cap on the tokens Nova sends to cloud AI providers
in one day (setting ``ai_daily_token_limit``, 0 is off, the default).

providers.activity.execute_chat() asks check() before every call. Once
today's total reaches the limit, a call to a provider that does not run at
home is refused with DailyLimitReached until local midnight, when the day's
total starts again from 0. The phones set up for Nova's alerts get one
message the first time that happens each day.

What counts is what Provider Activity recorded: tokens in and out, as the
providers reported them, for every role but the exempt ones. A call whose
provider reports no usage adds nothing. The total is read before a call,
so the call that crosses the limit still finishes.

Never counted or refused (EXEMPT_ROLES): camera image analysis and camera
reasoning (the alarm and intrusion checks rely on them), sentinel alerts,
and connection tests. A model at home (Ollama, or a custom endpoint on the
local network) is never counted or refused.

A refusal is Nova's own choice, not a provider failure: callers must not
count it against the connection breaker. refused_since() tells a caller
whether a refusal happened during its turn.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime
from typing import Optional

from .providers.errors import ProviderError, ProviderErrorKind

_LOGGER = logging.getLogger(__name__)

SETTING = "ai_daily_token_limit"
MAX_LIMIT = 1_000_000_000
EXEMPT_ROLES = frozenset({"vision", "camera_reasoning", "sentinel", "connection_test"})

# Process state, as the connection breaker keeps its own: the day the
# phones were last told, and when a call was last refused (monotonic).
_STATE: dict = {"told": None, "refused": None}


class DailyLimitReached(ProviderError):
    """A cloud call refused because today's AI limit is reached."""

    def __init__(self, provider: str = ""):
        super().__init__(ProviderErrorKind.DAILY_LIMIT, provider)


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def limit(hass) -> int:
    """The limit in tokens; 0 (off) for a missing or unusable value."""
    from .world import setting
    raw = setting(hass, SETTING, 0)
    if isinstance(raw, bool):
        return 0
    try:
        value = int(float(raw))
    except (TypeError, ValueError):
        return 0
    return value if 0 < value <= MAX_LIMIT else 0


def counts(location: str, role: str) -> bool:
    """Whether a call with this location and role is counted and can be refused."""
    return location != "local" and role not in EXEMPT_ROLES


async def used_today(hass) -> int:
    """Today's counted tokens. 0 when Provider Activity can't be read."""
    from . import provider_activity
    db_path = provider_activity.db_path_for(hass)
    if db_path is None:
        return 0
    day = _today()
    return int(await hass.async_add_executor_job(
        provider_activity.cloud_tokens_on, day, EXEMPT_ROLES, db_path))


async def check(hass, provider: str, location: str, role: str) -> None:
    """Raise DailyLimitReached when this call would go over today's limit.
    Anything that fails while checking lets the call through."""
    if not counts(location, role):
        return
    try:
        cap = limit(hass)
        if not cap or await used_today(hass) < cap:
            return
    except Exception as exc:
        _LOGGER.debug("daily AI limit: check skipped: %s", exc)
        return
    try:
        _STATE["refused"] = time.monotonic()
        await _tell_once(hass, cap)
    except Exception as exc:
        _LOGGER.debug("daily AI limit: message not sent: %s", exc)
    raise DailyLimitReached(provider)


def mark(hass) -> float:
    """A point in time to pass to refused_since() later."""
    return time.monotonic()


def refused_since(hass, start: float) -> bool:
    """Whether a call was refused for the limit at or after `start`."""
    last: Optional[float] = _STATE.get("refused")
    return last is not None and last >= start


def count_agent_failure(hass, start: float) -> bool:
    """For a chat or voice turn whose agent failed: count it against the
    agent breaker and return True, unless the limit refused a call during
    the turn. Then the provider is fine, nothing is counted, and False
    comes back."""
    if refused_since(hass, start):
        return False
    from . import connectivity
    connectivity.record_failure()
    return True


def limit_reply(addr: str) -> str:
    """The reply when the limit stopped a turn Nova's offline commands
    can't answer. `addr` is ", <honorific>" or ""."""
    return (f"I've reached today's daily AI limit{addr}, so I can't handle that until "
            "midnight. I can still control your devices, report status and run scenes.")


async def _tell_once(hass, cap: int) -> None:
    day = _today()
    if _STATE.get("told") == day:
        return
    _STATE["told"] = day
    from .delivery import PUSH_ALWAYS, DeliveryRequest
    message = (f"Nova reached today's AI limit of {cap:,} tokens. Cloud AI is paused "
               "until midnight. Until then chat and voice answer from Nova's offline "
               "commands, and camera checks and alerts carry on.")
    await _deliver(hass, DeliveryRequest(
        source="ai_limit", message=message, urgency="medium", title="Nova",
        push=PUSH_ALWAYS, phone_only=True, dedup_key=f"ai_limit:{day}"))


async def _deliver(hass, req) -> None:
    from .delivery import async_deliver
    await async_deliver(hass, req)
