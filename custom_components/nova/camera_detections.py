"""What the cameras have just detected, for the alarm alert (10.1.0).

Read from the entities on each camera's own device: an event entity that has
just fired, or a detection sensor that has just turned on. It works for any
integration that puts these on the camera's device, needs no listener, and
never acts on anything.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from homeassistant.helpers import entity_registry as er

from .entity_filter import _DETECTION_WORDS, _OBJECT_LABELS, _words

_LOGGER = logging.getLogger(__name__)

# What was seen, most telling first.
KINDS = ("person", "animal", "vehicle", "package", "motion")

_VEHICLES = frozenset({"car", "truck", "bus", "van", "vehicle", "motorcycle",
                       "motorbike", "bicycle", "bike", "boat"})
_PACKAGES = frozenset({"package", "parcel"})
_KIND_WORDS = {
    "person": frozenset({"person", "people", "human", "face", "stranger", "family", "loitering"}),
    "animal": _OBJECT_LABELS - _VEHICLES - _PACKAGES,
    "vehicle": _VEHICLES,
    "package": _PACKAGES,
    "motion": frozenset({"motion", "movement"}),
}
_MOTION_CLASSES = ("motion", "occupancy")


def _kind_in(words: list) -> Optional[str]:
    return next((kind for kind in KINDS if _KIND_WORDS[kind].intersection(words)), None)


def _named_for(text: str) -> Optional[str]:
    """The kind a sensor's name says it detects: a word that ends the name or
    comes right before a detection word, so a place ("dog run") is not one."""
    words = _words(text)
    return _kind_in([word for word, after in zip(words, words[1:] + [None])
                     if after is None or after in _DETECTION_WORDS])


def kind_of(state) -> Optional[str]:
    """What this event entity or binary sensor detects, one of KINDS, or
    None when it is not a detection (a counter, a sound, a doorbell press)."""
    if state.entity_id.startswith("event."):
        return _kind_in(_words(state.attributes.get("event_type") or ""))
    device_class = state.attributes.get("device_class")
    if device_class and device_class not in _MOTION_CLASSES:
        return None
    named = (_named_for(state.entity_id.split(".", 1)[-1])
             or _named_for(state.attributes.get("friendly_name") or ""))
    return named or ("motion" if device_class else None)


def _detected_at(state) -> Optional[datetime]:
    """When it last detected something, or None. An event entity's state is
    the time it fired. A sensor counts only while on: one that is off may just
    have reconnected."""
    if not state.entity_id.startswith("event."):
        return state.last_changed if state.state == "on" else None
    try:
        fired = datetime.fromisoformat(str(state.state))
    except ValueError:
        return None
    return fired if fired.tzinfo else None


def _camera_devices(hass, registry) -> dict[str, str]:
    """Device id -> the camera to name for it. Two cameras on one device share
    its sensors, so the main lens is kept, else the first."""
    from .camera import active_cameras
    from .entity_filter import is_excluded
    found: dict[str, str] = {}
    for camera in active_cameras(hass):
        entry = registry.async_get(camera)
        if entry is None or not entry.device_id or is_excluded(hass, camera):
            continue
        if entry.device_id not in found or str(entry.unique_id).endswith("_main_lens"):
            found[entry.device_id] = camera
    return found


def recent(hass, since: datetime) -> list[tuple[str, str]]:
    """(camera entity id, kind) for each camera that detected something at or
    after `since`, a person first. Never raises."""
    try:
        from .entity_filter import is_excluded
        registry = er.async_get(hass)
        seen: list[tuple[str, str]] = []
        for device_id, camera in _camera_devices(hass, registry).items():
            kinds = set()
            for entry in er.async_entries_for_device(registry, device_id):
                if not entry.entity_id.startswith(("event.", "binary_sensor.")):
                    continue
                state = hass.states.get(entry.entity_id)
                if state is None or is_excluded(hass, entry.entity_id):
                    continue
                when = _detected_at(state)
                if when is not None and when >= since:
                    kinds.add(kind_of(state))
            best = next((kind for kind in KINDS if kind in kinds), None)
            if best:
                seen.append((camera, best))
        return sorted(seen, key=lambda item: KINDS.index(item[1]))
    except Exception as exc:
        _LOGGER.debug("camera detections could not be read: %s", exc)
        return []
