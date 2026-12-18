"""The fix runner: runs one allow-listed repair fix (9.13.0).

A repair's fix comes from the integration's current code each time, so an
update could change what an allow-listed kind does. Nova therefore runs its
own instance of Home Assistant's repairs flow manager whose flow creation
checks the class against the allow-list entry before the fix's first step
runs. Only options listed on the entry are chosen, and the flow is always
closed afterwards.
"""
from __future__ import annotations

import logging
from contextlib import suppress
from typing import Any, Optional

from .kinds import AllowEntry

_LOGGER = logging.getLogger(__name__)


class NotAllowListed(Exception):
    """The fix Home Assistant built is not the class on the allow-list."""


def flow_matches(flow: Any, entry: AllowEntry) -> bool:
    cls = type(flow)
    return (cls.__module__, cls.__name__) == (entry.flow_module, entry.flow_class)


def guarded_manager(hass, entry: AllowEntry):
    """A repairs flow manager that refuses any fix not of the entry's class."""
    from homeassistant.components.repairs import RepairsFlowManager

    class GuardedFlowManager(RepairsFlowManager):
        async def async_create_flow(self, handler_key, *, context=None, data=None):
            flow = await super().async_create_flow(handler_key, context=context, data=data)
            if not flow_matches(flow, entry):
                raise NotAllowListed(f"{type(flow).__module__}.{type(flow).__name__}")
            return flow

    return GuardedFlowManager(hass)


async def _open(hass, issue, entry: AllowEntry, manager) -> tuple[Any, Optional[dict]]:
    manager = manager or guarded_manager(hass, entry)
    try:
        # Both: up to 2026.9 the manager read the issue id from the data,
        # from 2026.10 from the context.
        started = await manager.async_init(
            issue.domain, context={"issue_id": issue.issue_id},
            data={"issue_id": issue.issue_id})
    except Exception as exc:
        _LOGGER.info("repairs: fix for %s not opened (%s: %s)", issue.domain, type(exc).__name__, exc)
        return manager, None
    return manager, started


def _ignored_now(hass, issue) -> bool:
    try:
        from homeassistant.helpers import issue_registry as ir
        now = ir.async_get(hass).async_get_issue(issue.domain, issue.issue_id)
    except Exception:
        return False
    return now is not None and now.dismissed_version is not None


def _close(manager, started: Optional[dict]) -> None:
    if started and started.get("flow_id"):
        with suppress(Exception):
            manager.async_abort(started["flow_id"])


def _offered(started: dict, entry: AllowEntry) -> list[str]:
    if str(started.get("type")) != "menu":   # FlowResultType is a StrEnum
        return []
    return [o for o in started.get("menu_options") or [] if o in entry.options]


async def options(hass, issue, entry: AllowEntry, *, manager=None) -> Optional[list[str]]:
    """The entry's options this fix offers right now; None when it won't open."""
    manager, started = await _open(hass, issue, entry, manager)
    if started is None:
        return None
    try:
        return _offered(started, entry)
    finally:
        _close(manager, started)


async def run(hass, issue, entry: AllowEntry, option: str, *, manager=None) -> str:
    """"fixed", "ignored", "aborted", "refused", "not_offered" or "failed"."""
    manager, started = await _open(hass, issue, entry, manager)
    if started is None:
        return "refused"
    try:
        if option not in _offered(started, entry):
            return "not_offered"
        try:
            done = await manager.async_configure(started["flow_id"], {"next_step_id": option})
        except Exception as exc:
            _LOGGER.warning("repairs: fix for %s failed (%s)", issue.domain, type(exc).__name__)
            return "failed"
        kind = str(done.get("type"))
        if kind == "create_entry":
            return "fixed"
        if kind == "abort" and option == "ignore" and _ignored_now(hass, issue):
            return "ignored"   # a Keep it that ignores, then aborts so it sticks
        return "aborted" if kind == "abort" else "failed"
    finally:
        _close(manager, started)
