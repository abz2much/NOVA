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


def _checked(hass: HomeAssistant, entity_id: str) -> set[str]:
    """What Home Assistant checks for a command to this entity: itself and,
    for a group, its members, as most groups pass the command on to them. A
    scene lists its devices the same way but may be started by itself."""
    from homeassistant.helpers.group import expand_entity_ids
    found: set[str] = set()
    todo = [entity_id]
    while todo:
        for eid in expand_entity_ids(hass, [todo.pop()]):
            if eid in found:
                continue
            found.add(eid)
            state = None if eid.startswith("scene.") else hass.states.get(eid)
            members = state.attributes.get("entity_id") if state else None
            if isinstance(members, (list, tuple)):
                todo.extend(members)
    return found


async def not_allowed(hass: HomeAssistant, entity_ids: Iterable[str]) -> set[str]:
    """Which of these the person asking may not control. For commands sent
    without waiting: Home Assistant refuses those too, but only in its log."""
    context = current()
    if context is None or context.user_id is None:
        return set()
    from homeassistant.auth.permissions.const import POLICY_CONTROL
    user = await hass.auth.async_get_user(context.user_id)
    return {eid for eid in entity_ids
            if user is None or not all(user.permissions.check_entity(member, POLICY_CONTROL)
                                       for member in _checked(hass, eid))}


async def refusal(hass: HomeAssistant, entity_ids: list[str]) -> str:
    """A sentence naming the ones the person asking may not control, or ""."""
    denied = await not_allowed(hass, entity_ids)
    names = []
    for eid in entity_ids:
        if eid in denied:
            state = hass.states.get(eid)
            names.append(state.name if state else eid)
    if not names:
        return ""
    if len(names) > 4:
        listed = f"{', '.join(names[:3])} or {len(names) - 3} more"
    else:
        listed = " or ".join(names)
    return f"You are not allowed to control {listed} in Home Assistant."
