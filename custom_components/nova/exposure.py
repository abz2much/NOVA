"""Which entities Home Assistant exposes to its voice assistants, read
without saving anything, and the view of the home Nova's assistant gets
when it follows Assist's exposure (9.10.0).

Home Assistant's own should-expose helper saves a default into the entity's
options the first time it is asked, so Nova works the answer out itself:
the entity's own choice if it has one, otherwise Home Assistant's default
for new entities.

With "Follow Assist's exposed entities" on, the assistant's tools that read
or change entities by name, the home context in its prompt and the local
engine's name and room lookups see only what Assist may see. Nova's safety
monitoring, the security audit, lockdown and the goodnight routine always
see everything, and a voice phrase runs whatever it was linked to.
"""
from __future__ import annotations

from typing import Any, Callable, Optional

SETTING = "assist_exposure"
ASSISTANT = "conversation"

# Securing actions that a whole-kind command (lock all doors, close all
# blinds) applies to every device, exposed or not: skipping one would leave
# it unlocked or open while Nova says it is done.
SECURING_ACTIONS = frozenset({"lock", "close"})

# The assistant's tools that read or change entities by name.
FOLLOWING_TOOLS = frozenset({
    "get_entity_state", "search_entities", "get_area_devices", "get_home_summary",
    "activity_history", "control_device", "bulk_control", "execute_plan",
    "run_scene_or_script",
})


def _default_exposed(hass, entity_id: str, entry, consts) -> bool:
    """Home Assistant's own default, worked out without saving it."""
    from .security.facts_ha import device_class_of
    if hass.states.get(entity_id) is None:
        return False
    if entry is not None and (entry.entity_category is not None or entry.hidden_by is not None):
        return False
    domain = entity_id.split(".", 1)[0]
    if domain in consts["domains"]:
        return True
    dclass = device_class_of(hass, entity_id, entry)
    if domain == "binary_sensor":
        return dclass in consts["binary_sensor"]
    if domain == "sensor":
        return dclass in consts["sensor"]
    return False


def reader(hass) -> Optional[Callable[[str, str], bool]]:
    """A function (entity_id, assistant) -> exposed, or None when Home
    Assistant's exposure store is not loaded or can't be read. Saves nothing."""
    try:
        from homeassistant.components.homeassistant.const import DATA_EXPOSED_ENTITIES
        from homeassistant.components.homeassistant.exposed_entities import (
            DEFAULT_EXPOSED_BINARY_SENSOR_DEVICE_CLASSES,
            DEFAULT_EXPOSED_DOMAINS,
            DEFAULT_EXPOSED_SENSOR_DEVICE_CLASSES,
        )
        from homeassistant.helpers import entity_registry as er
    except ImportError:
        return None
    store = hass.data.get(DATA_EXPOSED_ENTITIES)
    if store is None:
        return None
    consts = {"domains": DEFAULT_EXPOSED_DOMAINS,
              "binary_sensor": DEFAULT_EXPOSED_BINARY_SENSOR_DEVICE_CLASSES,
              "sensor": DEFAULT_EXPOSED_SENSOR_DEVICE_CLASSES}
    registry = er.async_get(hass)
    legacy = getattr(store, "entities", None) or {}
    expose_new: dict[str, bool] = {}

    def exposed(entity_id: str, assistant: str = ASSISTANT) -> bool:
        entry = registry.async_get(entity_id)
        if entry is not None:
            options = entry.options.get(assistant) or {}
        else:
            held = legacy.get(entity_id)
            options = (held.assistants.get(assistant) or {}) if held is not None else {}
        if "should_expose" in options:
            return bool(options["should_expose"])
        if assistant not in expose_new:
            expose_new[assistant] = bool(store.async_get_expose_new_entities(assistant))
        return expose_new[assistant] and _default_exposed(hass, entity_id, entry, consts)
    return exposed


def following(hass) -> bool:
    """Whether the assistant follows Assist's exposure: the panel's live
    value, else config.json, else on (a new install). An install from before
    9.10.0 had it saved off by its settings migration."""
    from . import nova_config
    try:
        live = nova_config._live(hass)
    except Exception:  # noqa: BLE001 - no live settings: use the saved one
        live = {}
    value = live[SETTING] if SETTING in live else nova_config.get(SETTING, True)
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on")


class _ExposedStates:
    """hass.states with the entities Assist may not see left out."""

    def __init__(self, states, shown: Callable[[str], bool]):
        self._states = states
        self._shown = shown
        self._seen: dict[str, bool] = {}

    def _visible(self, entity_id: str) -> bool:
        if entity_id not in self._seen:
            try:
                self._seen[entity_id] = bool(self._shown(entity_id))
            except Exception:  # noqa: BLE001 - unreadable means not shown
                self._seen[entity_id] = False
        return self._seen[entity_id]

    def get(self, entity_id: str):
        state = self._states.get(entity_id)
        return state if state is not None and self._visible(state.entity_id) else None

    def async_all(self, domain_filter=None) -> list:
        found = (self._states.async_all() if domain_filter is None
                 else self._states.async_all(domain_filter))
        return [s for s in found if self._visible(s.entity_id)]

    def async_entity_ids(self, domain_filter=None) -> list:
        return [s.entity_id for s in self.async_all(domain_filter)]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._states, name)


class _AssistantHass:
    """Home Assistant as the assistant sees it: the same object, with states
    that leave out what Assist may not see."""

    def __init__(self, hass, states):
        object.__setattr__(self, "_hass", hass)
        object.__setattr__(self, "states", states)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._hass, name)

    def __setattr__(self, name: str, value: Any) -> None:
        setattr(self._hass, name, value)


def full(hass):
    """Home Assistant itself, whether given the assistant's view or not."""
    return hass._hass if isinstance(hass, _AssistantHass) else hass


def assistant_view(hass):
    """``hass`` itself when the setting is off or exposure can't be read,
    otherwise Home Assistant with the unexposed entities left out."""
    if isinstance(hass, _AssistantHass) or not following(hass):
        return hass
    exposed = reader(hass)
    if exposed is None:
        return hass
    return _AssistantHass(hass, _ExposedStates(hass.states, exposed))
