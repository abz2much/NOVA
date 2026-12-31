"""The view of the home Nova's assistant gets when it follows Assist's
exposure (9.10.0): the entities Home Assistant exposes to Assist.

With "Follow Assist's exposed entities" on, the assistant's tools that read
or change entities by name, the home context in its prompt and the local
engine's name and room lookups see only what Assist may see. Nova's safety
monitoring, the security audit, lockdown and the goodnight routine always
see everything, and a voice phrase runs whatever it was linked to.
"""
from __future__ import annotations

from typing import Any, Optional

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


def _shown(hass) -> Optional[set]:
    """The entities Home Assistant exposes to Assist, or None when its
    exposure settings are not loaded. Call it on the event loop: Home
    Assistant saves its default for an entity nobody has asked about yet."""
    try:
        from homeassistant.components.homeassistant.exposed_entities import (
            async_get_assistant_settings,
            async_should_expose,
        )
        async_get_assistant_settings(hass, ASSISTANT)
    except (ImportError, KeyError):
        return None
    return {s.entity_id for s in hass.states.async_all()
            if async_should_expose(hass, ASSISTANT, s.entity_id)}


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

    def __init__(self, states, shown: set):
        self._states = states
        self._shown = shown

    def get(self, entity_id: str):
        state = self._states.get(entity_id)
        return state if state is not None and state.entity_id in self._shown else None

    def async_all(self, domain_filter=None) -> list:
        found = (self._states.async_all() if domain_filter is None
                 else self._states.async_all(domain_filter))
        return [s for s in found if s.entity_id in self._shown]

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
    otherwise Home Assistant with the unexposed entities left out. Made on
    the event loop; the view itself can be read from any thread."""
    if isinstance(hass, _AssistantHass) or not following(hass):
        return hass
    shown = _shown(hass)
    if shown is None:
        return hass
    return _AssistantHass(hass, _ExposedStates(hass.states, shown))
