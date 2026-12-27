"""The chosen alarm going off, announced by the cognitive core (8.83.0).

Before, the observer turned it into "a security alert has been triggered.
Immediate attention required." with nothing about where, and said the same
when the alarm only began its entry countdown (pending) as a resident came
home. The alarm itself decides whether someone got in (8.81.0); Nova adds
what the alarm cannot: which sensor tripped, read from the alarm's
open_sensors (Alarmo sets it), and what the camera for that room shows,
checked by Nova's own vision.

An alarm set off by another panel or an automation lists no sensor (10.1.0).
Then Nova says what it can tell: another alarm panel that went off first, and
what the cameras detected around that time (camera_detections.py). It never
says one caused the other, because the states can't prove it.

One critical action: spoken everywhere and pushed to every phone with the
snapshot. All the checks together are capped at CAMERA_WAIT_S, and a slow or
broken one never stops the alert.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Optional

from homeassistant.core import Event, HomeAssistant

from . import core_common as _m_common

if TYPE_CHECKING:
    from .camera_detections import Detection

_LOGGER = logging.getLogger(f"{__package__}.cognitive_core")

ACTION_TYPE = "alarm_triggered"
CAMERA_WAIT_S = 8.0
# With no sensor listed: how far back a detection counts, how long to wait for
# one, how long to keep looking after the first (a person may follow a pet),
# and how long before the alarm another panel still counts as first.
LOOKBACK_S = 15.0
DETECTION_WAIT_S = 5.0
SETTLE_S = 1.0
POLL_S = 0.25
PANEL_FIRST_S = 10.0
CAMERAS_NAMED = 2
_SAW = {"person": "a person", "animal": "an animal", "vehicle": "a vehicle",
        "package": "a package", "motion": "movement"}
_NOT_A_CHANGE = ("triggered", "unavailable", "unknown")


def went_off(hass: HomeAssistant, config: dict, event: Event) -> bool:
    """The chosen alarm has just entered triggered. A restart reading it
    again, the entry countdown and any other alarm panel do not count."""
    entity_id = event.data.get("entity_id", "")
    old, new = event.data.get("old_state"), event.data.get("new_state")
    if not entity_id.startswith("alarm_control_panel.") or old is None or new is None:
        return False
    if new.state != "triggered" or str(old.state).lower() in _NOT_A_CHANGE:
        return False
    from . import alarm_source
    return alarm_source.is_selected(hass, entity_id, config)


def tripped(state) -> list:
    """The sensors the alarm says tripped it, from open_sensors (a dict of
    entity id to state, or a list of ids)."""
    value = state.attributes.get("open_sensors")
    if isinstance(value, dict):
        return [str(eid) for eid in value]
    if isinstance(value, (list, tuple)):
        return [str(eid) for eid in value]
    return []


def _name(hass, entity_id: str) -> str:
    try:
        state = hass.states.get(entity_id)
        return (state.attributes.get("friendly_name") if state else None) or entity_id
    except Exception:
        return entity_id


async def _camera_answer(safety, entity_id: Optional[str]) -> dict:
    """What the camera for the tripped sensor's room shows, or {} when there
    is no camera, no safety manager, or the check is slow or fails."""
    if safety is None or not entity_id:
        return {}
    try:
        return await asyncio.wait_for(safety.camera_answer(entity_id), CAMERA_WAIT_S) or {}
    except Exception as exc:
        _LOGGER.info("alarm: camera check skipped (%s)", exc or type(exc).__name__)
        return {}


def first_panels(hass: HomeAssistant, state) -> list[str]:
    """The other alarm panels that went off with the chosen alarm or just
    before it, earliest first. One that went off after it only followed."""
    from .entity_filter import is_excluded
    earliest = state.last_changed - timedelta(seconds=PANEL_FIRST_S)
    found = [panel for panel in hass.states.async_all("alarm_control_panel")
             if panel.entity_id != state.entity_id and panel.state == "triggered"
             and earliest <= panel.last_changed <= state.last_changed
             and not is_excluded(hass, panel.entity_id)]
    return [panel.entity_id for panel in sorted(found, key=lambda p: p.last_changed)]


async def wait_for_detections(hass: HomeAssistant, since: datetime) -> list[Detection]:
    """What the cameras detected from `since`, a person first. Waits
    DETECTION_WAIT_S for a first one, then SETTLE_S for more, and stops at
    once for a person."""
    from . import camera_detections
    rank = camera_detections.KINDS.index
    clock = asyncio.get_running_loop().time
    until = clock() + DETECTION_WAIT_S
    seen: dict[str, Detection] = {}
    while True:
        for found in camera_detections.recent(hass, since):
            if not seen:
                until = min(until, clock() + SETTLE_S)
            before = seen.get(found.source)
            if before is None or rank(found.kind) < rank(before.kind):
                seen[found.source] = found
        if any(d.kind == "person" for d in seen.values()) or clock() >= until:
            return sorted(seen.values(), key=lambda d: rank(d.kind))
        await asyncio.sleep(POLL_S)


async def _without_a_sensor(hass: HomeAssistant, state, safety) -> tuple[str, dict]:
    """(what is known of the cause, the snapshot answer) when the alarm lists
    no sensor. Each part that fails is left out."""
    clock = asyncio.get_running_loop().time
    deadline = clock() + CAMERA_WAIT_S
    panels: list[str] = []
    seen: list[Detection] = []
    answer: dict = {}
    try:
        panels = first_panels(hass, state)
    except Exception as exc:
        _LOGGER.info("alarm: other panels not read (%s)", exc)
    try:
        seen = await wait_for_detections(
            hass, state.last_changed - timedelta(seconds=LOOKBACK_S))
    except Exception as exc:
        _LOGGER.info("alarm: camera detections not read (%s)", exc)
    if seen and seen[0].camera and safety is not None:
        try:
            answer = await asyncio.wait_for(
                safety.camera_snapshot(seen[0].camera), deadline - clock()) or {}
        except Exception as exc:
            _LOGGER.info("alarm: snapshot skipped (%s)", exc or type(exc).__name__)
    if not panels and not seen:
        return "the alarm was triggered, but I can't tell by what.", answer
    text = "the alarm was triggered."
    if panels:
        text += f" {_name(hass, panels[0])} went off first."
    for found in seen[:CAMERAS_NAMED]:
        text += f" The {found.name} saw {_SAW[found.kind]}."
    if answer.get("snapshot_url"):
        text += " A snapshot is attached."
    return text, answer


async def _with_a_sensor(hass: HomeAssistant, sensors: list, safety) -> tuple[str, dict]:
    """(the sensors that tripped and what their room's camera shows, the
    camera answer)."""
    where = ", ".join(_name(hass, eid) for eid in sensors)
    text = f"the alarm was triggered by {where}."
    answer = await _camera_answer(safety, sensors[0])
    if answer.get("camera"):
        vision = answer.get("vision")
        if vision is True:
            text += " The camera sees a person."
        elif vision is False:
            text += " No one is on the camera."
        else:
            text += " I couldn't tell from the camera."
        if answer.get("snapshot_url"):
            text += " A snapshot is attached."
    return text, answer


async def alarm_action(hass: HomeAssistant, config: dict, state, safety=None) -> dict:
    """The critical action for the alarm going off."""
    sensors = tripped(state)
    if sensors:
        text, answer = await _with_a_sensor(hass, sensors, safety)
    else:
        text, answer = await _without_a_sensor(hass, state, safety)
    action = {
        "type": ACTION_TYPE, "urgency": "critical",
        "message": _m_common._persona().lead_in(_m_common._live_honorific(hass), text),
        "auto_act": False, "notify_all": True, "entity_id": sensors[0] if sensors else "",
    }
    for key in ("camera", "snapshot_url", "snapshot_path"):
        if answer.get(key):
            action[key] = answer[key]
    return action


async def async_announce(hass: HomeAssistant, config: dict, state) -> None:
    from . import core_hazards
    from . import core_state as _m_state
    safety = getattr(_m_state._CORE, "safety_mgr", None)
    try:
        action = await alarm_action(hass, config, state, safety)
    except Exception as exc:
        _LOGGER.error("Nova: building the alarm alert failed, sending it plain: %s", exc)
        action = {"type": ACTION_TYPE, "urgency": "critical", "notify_all": True,
                  "message": "The alarm is going off."}
    await core_hazards.async_announce(hass, config, action)


def on_state_changed(hass: HomeAssistant, config: dict, event: Event) -> bool:
    """Schedule the alert when the chosen alarm has just gone off. Returns
    True when one was scheduled."""
    try:
        if not went_off(hass, config, event):
            return False
    except Exception as exc:
        _LOGGER.warning("Nova: alarm check failed: %s", exc)
        return False
    _LOGGER.warning("Nova: the alarm is going off (%s)", event.data.get("entity_id"))
    new_state = event.data["new_state"]
    return _m_common.run_on_loop(
        hass, lambda: async_announce(hass, config, new_state), "nova_alarm_announce")
