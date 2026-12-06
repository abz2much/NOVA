"""
Nova — Eufy Security native-sensor discovery.

The `eufy_security` HACS integration exposes a doorbell/camera as a whole
family of sibling entities on one HA device: a press sensor, person/stranger/
pet/crying/sound detection, three-state package tracking, and a ready event
snapshot — all computed by Eufy's own on-device/cloud models, at zero LLM
cost and (for stranger-vs-known) more reliably than a vision model guessing
from a photo.

Nova's existing camera pipeline (camera.py) was built around Nest/Frigate,
which fire custom HA bus events (`nest_event`, `frigate_event`). Eufy fires
no such event — every signal here is a plain entity state change — so this
module exists to (a) find which of Nova's cameras are Eufy-backed and what
their sibling entities are, and (b) do it in a way that survives the user
renaming entities.

Discovery is unique_id-based, not entity_id-based. `unique_id` is the
immutable half of HA's entity identity (entity_id is the mutable, renameable
half) and eufy_security encodes each sensor's role directly in it:
  eufy_security_<serial>_device_<role>
e.g. "eufy_security_T0000000000000000_device_strangerPersonDetected". Matching
on this suffix means a rename ("Front Door" -> "Porch Camera") can never
break discovery, unlike matching on entity_id text.

The anker_eufy_integration is supported the same way, with its own unique_id
shape "<serial>_<role>" (see _ANKER_ROLES). Its doorbell press is an event
entity, judged by event_press(), and two cameras can share one device, so
all_camera_roles() keeps one camera per device (the main lens).
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Optional

from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)

PLATFORM = "eufy_security"

# unique_id suffix (after "..._device_") -> canonical role name. Verified
# live against a real eufy_security install (v7.101.4) rather than guessed —
# case matters, these are exact.
_ROLE_SUFFIXES = {
    "ringing": "ringing",
    "strangerPersonDetected": "stranger",
    "identityPersonDetected": "identity",
    "personDetected": "person",           # checked after stranger/identity —
                                           # both of those ALSO end in a form
                                           # of "...PersonDetected" territory
                                           # conceptually, so order matters if
                                           # eufy ever nests the strings; today
                                           # they're distinct exact suffixes.
    "petDetected": "pet",
    "cryingDetected": "crying",
    "soundDetected": "sound",
    "packageDelivered": "package_delivered",
    "packageStranded": "package_stranded",
    "packageTaken": "package_taken",
    "snooze": "snooze",
    # NOT "vehicleDetected" — that binary_sensor can exist but ships disabled
    # by the integration and is not a reliable event source. "vehicle" maps
    # to the switch instead; supported installations use
    # switch.*_motion_detection_type_vehicle (a config-shaped entity that, in
    # this eufy_security build, pulses on/off per detection rather than
    # staying static) as an event trigger. Only one
    # of the two is mapped here on purpose — both exist on the same device,
    # and mapping both would make which one wins nondeterministic.
    "motionDetectionTypeVehicle": "vehicle",
}
# Longest-suffix-first so an exact match always wins over a shorter one that
# happens to also be a suffix of it (defensive; today no role is a suffix of
# another, but this keeps it correct if Eufy ever adds e.g. a plain
# "personDetected" alias of "strangerPersonDetected").
_ROLE_ORDER = sorted(_ROLE_SUFFIXES, key=len, reverse=True)

# The anker_eufy_integration builds unique_id as "<serial>_<role>", snake
# case, with no separator inside the serial. Verified live (v0.8, Nov 2026).
# Its doorbell press and its detections are event entities (state = time of
# the last event), not on/off sensors. A detection says what was seen in its
# event_type and, for a known face, who in person_name. Its last-event image
# is the frame of the event; other images on a device (pan/tilt presets) are not.
ANKER_PLATFORM = "anker_eufy_integration"
# Its person_detected is a short on/off pulse with no kind or name, so Nova
# reads the detection event instead.
_ANKER_ROLES = {
    "doorbell": "ringing",
    "detection": "detection",
    "pet_detected": "pet",
    "vehicle_detected": "vehicle",
    "package_delivered": "package_delivered",
    "package_stranded": "package_stranded",
    "package_taken": "package_taken",
    "last_event": "event_image",
}
PLATFORMS = (PLATFORM, ANKER_PLATFORM)

# The detection event's event_type values that mean a person, by what Nova
# does with them: a known face, a stranger, or just a person.
_KNOWN_TYPES = frozenset({"identified_person", "family_member"})
_STRANGER_TYPES = frozenset({"stranger"})
_PERSON_TYPES = frozenset({"person", "loitering"})


def detection_kind(event_type: Optional[str]) -> Optional[str]:
    """"known", "stranger" or "person" for a detection that saw a person;
    None for anything else (a vehicle, a pet, a missing type)."""
    kind = str(event_type or "").strip().lower()
    if kind in _KNOWN_TYPES:
        return "known"
    if kind in _STRANGER_TYPES:
        return "stranger"
    if kind in _PERSON_TYPES:
        return "person"
    return None
# Of two cameras on one anker device, the one Nova reacts with.
_ANKER_PREFERRED_CAMERA = "main_lens"


def _role_for_unique_id(unique_id: str, platform: str = PLATFORM) -> Optional[str]:
    if not unique_id:
        return None
    if platform == ANKER_PLATFORM:
        _serial, _, suffix = unique_id.partition("_")
        return _ANKER_ROLES.get(suffix)
    for suffix in _ROLE_ORDER:
        if unique_id.endswith(f"_device_{suffix}"):
            return _ROLE_SUFFIXES[suffix]
    return None


_PRESS_MAX_AGE_S = 60.0
_NO_VALUE = ("unknown", "unavailable", "")


def event_press(old_state, new_state, now: datetime) -> bool:
    """Whether an event entity's state change is a fresh press.

    An event entity's state is the time it last fired. A new, recent time is
    a press. A change from no state (the entity was just added: startup, a
    rename) or from unavailable (a reload) only restores the last time, so it
    is never a press. Neither is a time older than a minute."""
    if new_state is None or old_state is None:
        return False
    new, old = str(new_state.state), str(old_state.state)
    if new in _NO_VALUE or old == "unavailable" or new == old:
        return False
    try:
        fired = datetime.fromisoformat(new)
    except ValueError:
        return False
    if fired.tzinfo is None:
        return False
    return abs((now - fired).total_seconds()) <= _PRESS_MAX_AGE_S


def is_eufy_camera(hass: HomeAssistant, camera_entity_id: str) -> bool:
    """Whether this camera entity belongs to a supported Eufy integration."""
    try:
        from homeassistant.helpers import entity_registry as er
        entry = er.async_get(hass).async_get(camera_entity_id)
        return bool(entry and entry.platform in PLATFORMS)
    except Exception:
        return False


def discover_roles(hass: HomeAssistant, camera_entity_id: str) -> dict[str, str]:
    """
    Role name -> entity_id for every recognised sibling sensor on this
    camera's Eufy device, plus "event_image" for its image.* entity if one
    exists. Empty dict if this isn't a Eufy camera or has no device.
    Never raises.
    """
    out: dict[str, str] = {}
    try:
        from homeassistant.helpers import entity_registry as er
        reg = er.async_get(hass)
        cam_entry = reg.async_get(camera_entity_id)
        if not cam_entry or cam_entry.platform not in PLATFORMS or not cam_entry.device_id:
            return out
        device_id, platform = cam_entry.device_id, cam_entry.platform
        for entry in reg.entities.values():
            if entry.device_id != device_id or entry.platform != platform:
                continue
            if platform == PLATFORM and entry.domain == "image":
                out.setdefault("event_image", entry.entity_id)
                continue
            role = _role_for_unique_id(entry.unique_id or "", platform)
            if role:
                out[role] = entry.entity_id
    except Exception as exc:
        _LOGGER.debug("Nova eufy: discover_roles failed for %s: %s", camera_entity_id, exc)
    return out


def all_camera_roles(hass: HomeAssistant) -> dict[str, dict[str, str]]:
    """camera_entity_id -> its role map, for every active Eufy camera Nova
    knows about. Only cameras with at least one recognised sibling are
    included. For the anker integration, one camera per device: two cameras
    on one device share every sensor, so the main lens is kept (else the
    first). Never raises."""
    out: dict[str, dict[str, str]] = {}
    try:
        from homeassistant.helpers import entity_registry as er
        from .camera import active_cameras
        reg = er.async_get(hass)
        chosen: dict[str, str] = {}  # device_id -> camera kept
        for cam in active_cameras(hass):
            if not is_eufy_camera(hass, cam):
                continue
            roles = discover_roles(hass, cam)
            if not roles:
                continue
            entry = reg.async_get(cam)
            if getattr(entry, "platform", None) != ANKER_PLATFORM:
                out[cam] = roles
                continue
            device = getattr(entry, "device_id", None) or cam
            kept = chosen.get(device)
            if kept is not None:
                if not str(getattr(entry, "unique_id", "")).endswith(f"_{_ANKER_PREFERRED_CAMERA}"):
                    continue
                out.pop(kept, None)
            chosen[device] = cam
            out[cam] = roles
    except Exception as exc:
        _LOGGER.debug("Nova eufy: all_camera_roles failed: %s", exc)
    return out


async def async_fetch_event_image(hass: HomeAssistant, image_entity_id: str) -> Optional[bytes]:
    """Fetch the current bytes of an image.* entity (Eufy's 'event image' —
    the frame frozen at the moment of the triggering event). Generic HA
    image-component fetch, not Eufy-specific. Never raises."""
    try:
        from homeassistant.components.image import async_get_image
        img = await async_get_image(hass, image_entity_id)
        return getattr(img, "content", None)
    except Exception as exc:
        _LOGGER.debug("Nova eufy: event image fetch failed for %s: %s", image_entity_id, exc)
        return None
