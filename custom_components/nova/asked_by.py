"""Who asked (13.0.0): the Home Assistant context of the request being handled.

A command sent for a person passes ``context=asked_by.current()``, so Home
Assistant's history names them and their own permissions apply. Work Nova
starts by itself has no request and passes no context. Tasks a request starts
(the check that a command landed, and its one retry) keep that request's.
"""
from __future__ import annotations

import contextlib
import contextvars
from typing import TYPE_CHECKING, Iterable, Iterator, Optional

if TYPE_CHECKING:
    from homeassistant.core import Context, HomeAssistant

NOT_ALLOWED = "You are not allowed to control this in Home Assistant."

_REQUEST: contextvars.ContextVar[Optional[Context]] = contextvars.ContextVar(
    "nova_asked_by", default=None)


@contextlib.contextmanager
def request(context: Optional[Context]) -> Iterator[None]:
    """Inside the block, commands belong to this request."""
    token = _REQUEST.set(context)
    try:
        yield
    finally:
        _REQUEST.reset(token)


def current() -> Optional[Context]:
    return _REQUEST.get()


async def not_allowed(hass: HomeAssistant, entity_ids: Iterable[str]) -> set[str]:
    """Which of these the person asking may not control. For commands sent
    without waiting: Home Assistant refuses those too, but only in its log."""
    context = current()
    if context is None or context.user_id is None:
        return set()
    from homeassistant.auth.permissions.const import POLICY_CONTROL
    user = await hass.auth.async_get_user(context.user_id)
    return {eid for eid in entity_ids
            if user is None or not user.permissions.check_entity(eid, POLICY_CONTROL)}
