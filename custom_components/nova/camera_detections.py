"""What the cameras have just detected, for the alarm alert (10.1.0).

Read from the entities on each camera's own device: an event entity that has
just fired, or a detection sensor that has just turned on. It works for any
integration that puts these on the camera's device, needs no listener, and
never acts on anything.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import NamedTuple, Optional

from homeassistant.helpers import device_registry as dr, entity_registry as er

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
# Someone pressing a button, which some integrations class as occupancy.
_PRESSES = frozenset({"doorbell", "ding", "ring", "chime", "visitor"})


class Detection(NamedTuple):
    """What one device's cameras saw."""
    source: str             # the device id
    name: str               # how to say what saw it: "Drive camera"
    kind: str               # one of KINDS
    camera: Optional[str]   # None when it could be any of several cameras


def _kind_in(words: list) -> Optional[str]:
    return next((kind for kind in KINDS if _KIND_WORDS[kind].intersection(words)), None)


def _said(words: list) -> list:
    """The words that say what a sensor detects: one that ends the name or
    comes right before a detection word, so a place ("dog run") is not one."""
    return [word for word, after in zip(words, words[1:] + [None])
            if after is None or after in _DETECTION_WORDS]


def _name_words(text: str, device_names: tuple) -> list:
    """The words of an entity's name after its device's name, so a camera
    called "North Face" has not seen a face."""
    words = _words(text)
    for name in device_names:
        prefix = _words(name)
        if prefix and words[:len(prefix)] == prefix:
            return words[len(prefix):]
    return words


def kind_of(state, entry, *device_names: str) -> Optional[str]:
    """What this event entity or binary sensor detects, one of KINDS, or
    None when it is not a detection (a setting, a counter, a sound, a doorbell
    press). The translation key is read before the names, because Home
    Assistant translates names and never the key."""
    if entry.entity_category:
        return None
    if state.entity_id.startswith("event."):
        return _kind_in(_words(state.attributes.get("event_type") or ""))
    device_class = state.attributes.get("device_class")
    if device_class and device_class not in _MOTION_CLASSES:
        return None
    for words in (_words(entry.translation_key or ""),
                  _name_words(state.entity_id.split(".", 1)[-1], device_names),
                  _name_words(state.attributes.get("friendly_name") or "", device_names)):
        said = _said(words)
        kind = _kind_in(said)
        if kind or _PRESSES.intersection(said):
            return kind
    return "motion" if device_class else None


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


def _device_cameras(hass, registry) -> dict[str, Optional[str]]:
    """Device id -> its camera, for each device with a camera that is not
    excluded. Two lenses share one device's sensors, so the main lens is used.
    Otherwise several cameras on one device (a recorder's channels) can't be
    told apart, and the camera is None."""
    from .camera import active_cameras
    from .entity_filter import is_excluded
    usable: dict[str, list] = {}
    for camera in active_cameras(hass):
        entry = registry.async_get(camera)
        if entry is not None and entry.device_id and not is_excluded(hass, camera):
            usable.setdefault(entry.device_id, []).append(entry)
    found: dict[str, Optional[str]] = {}
    for device_id, cameras in usable.items():
        main = [e for e in cameras if str(e.unique_id).endswith("_main_lens")]
        # One switched off in Nova or excluded may still be the one that saw it.
        on_device = [e for e in er.async_entries_for_device(registry, device_id)
                     if e.entity_id.startswith("camera.")]
        pick = main if len(main) == 1 else on_device
        found[device_id] = pick[0].entity_id if len(pick) == 1 else None
    return found


def _device_names(hass, device_id: str) -> list[str]:
    """The device's names, the user's own first. [] when not readable."""
    try:
        device = dr.async_get(hass).async_get(device_id)
        return [name for name in (device.name_by_user, device.name) if name]
    except Exception as exc:
        _LOGGER.debug("device name could not be read: %s", exc)
        return []


def _spoken_name(hass, camera: Optional[str], device_names: list[str]) -> str:
    if camera is None:
        return device_names[0] if device_names else "camera"
    state = hass.states.get(camera)
    name = ((state and state.attributes.get("friendly_name"))
            or camera.split(".", 1)[-1].replace("_", " "))
    return name if "camera" in name.lower() else f"{name} camera"


def recent(hass, since: datetime) -> list[Detection]:
    """What each camera device detected at or after `since`, a person first.
    Never raises."""
    try:
        from .entity_filter import is_excluded
        registry = er.async_get(hass)
        seen: list[Detection] = []
        for device_id, camera in _device_cameras(hass, registry).items():
            names = _device_names(hass, device_id)
            kinds = set()
            for entry in er.async_entries_for_device(registry, device_id):
                if not entry.entity_id.startswith(("event.", "binary_sensor.")):
                    continue
                state = hass.states.get(entry.entity_id)
                if state is None or is_excluded(hass, entry.entity_id):
                    continue
                when = _detected_at(state)
                if when is not None and when >= since:
                    kinds.add(kind_of(state, entry, *names))
            best = next((kind for kind in KINDS if kind in kinds), None)
            if best:
                seen.append(Detection(device_id, _spoken_name(hass, camera, names), best, camera))
        return sorted(seen, key=lambda found: KINDS.index(found.kind))
    except Exception as exc:
        _LOGGER.debug("camera detections could not be read: %s", exc)
        return []
