"""Does running this script, scene or automation lower a guard? (9.11.0)

The gate rates a call by its domain and service, so a script, scene or
automation that unlocks a door, opens a cover or disarms the alarm inside
itself used to look like any other. This reads what it would do first: the
actions of a script or automation, nested ones included, and the states a
scene sets. Anything it cannot read (a template, a script it cannot find, a
component that is not loaded) counts as lowering a guard: unknown fails
closed. Pure reading: nothing is run or saved.
"""
from __future__ import annotations

from typing import Any, Iterable, Iterator

INDIRECTION_DOMAINS = frozenset({"scene", "script", "automation"})
# Stopping, reloading or switching one off cannot set off what it contains.
_DOES_NOTHING = frozenset({"", "reload", "turn_off", "stop", "update"})
# Services on the domain itself; any other script service is script.<name>.
_SCRIPT_SERVICES = frozenset({"turn_on", "toggle"})
# How deep nested scripts are followed before giving up (and failing closed).
_MAX_DEPTH = 8

# A scene state that leaves the door, cover or alarm unguarded.
_OPEN_STATES = {
    "lock": {"unlocked", "unlocking", "open", "opening"},
    "cover": {"open", "opening"},
    "alarm_control_panel": {"disarmed", "disarming"},
}
# Device actions (the visual editor's "device" step) that lower a guard.
_OPEN_DEVICE_TYPES = {
    "lock": {"unlock", "open"},
    "cover": {"open", "set_position", "set_tilt_position"},
    "alarm_control_panel": {"disarm"},
}
# homeassistant.turn_on and toggle pass through to the entity's own domain.
_PASS_THROUGH = {"turn_on", "toggle"}
_GUARDED_DOMAINS = frozenset(_OPEN_STATES)


class _Unreadable(Exception):
    """Something could not be read: the caller fails closed."""


def lowers_guard(hass, domain: str, service: str, entity_id: str = "") -> bool:
    """Whether this call runs a script, scene or automation that would unlock,
    open or disarm something, or whose contents cannot be read."""
    dom, svc = str(domain or ""), str(service or "").lower()
    if dom not in INDIRECTION_DOMAINS or svc in _DOES_NOTHING:
        return False
    try:
        return any(_target_lowers(hass, eid, set(), 0)
                   for eid in _call_targets(dom, svc, entity_id))
    except _Unreadable:
        return True


def _call_targets(domain: str, service: str, entity_id) -> list:
    if domain == "script" and service not in _SCRIPT_SERVICES:
        return [f"script.{service}"]
    ids = _ids(entity_id)
    if not ids:
        raise _Unreadable("no target")
    return ids


def _ids(value) -> list:
    if isinstance(value, str):
        return [p.strip() for p in value.split(",") if p.strip()]
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return []


def _target_lowers(hass, entity_id: str, seen: set, depth: int) -> bool:
    if "{" in entity_id or depth > _MAX_DEPTH or entity_id == "all":
        raise _Unreadable(entity_id)
    if entity_id in seen:
        return False
    seen.add(entity_id)
    domain = entity_id.partition(".")[0]
    entity = _entity(hass, domain, entity_id)
    if domain == "scene":
        return _scene_lowers(entity)
    if domain == "script":
        return _steps_lower(hass, _sequence(entity, "script"), seen, depth)
    if domain == "automation":
        return _steps_lower(hass, _sequence(entity, "action_script"), seen, depth)
    raise _Unreadable(entity_id)


def _entity(hass, domain: str, entity_id: str) -> Any:
    component = getattr(hass, "data", {}).get(domain)
    get = getattr(component, "get_entity", None)
    entity = get(entity_id) if callable(get) else None
    if entity is None:
        raise _Unreadable(entity_id)
    return entity


def _sequence(entity, attr: str) -> list:
    sequence = getattr(getattr(entity, attr, None), "sequence", None)
    if not isinstance(sequence, list):
        raise _Unreadable(attr)
    return sequence


def _scene_lowers(entity) -> bool:
    config = getattr(entity, "scene_config", None)
    if config is None:
        # Another integration's scene (Hue, say): it sets only that
        # integration's own devices, never a Home Assistant lock or alarm.
        return False
    states = getattr(config, "states", None)
    if not isinstance(states, dict):
        raise _Unreadable("scene")
    for eid, state in states.items():
        value = str(getattr(state, "state", state) or "").lower()
        if value in _OPEN_STATES.get(str(eid).partition(".")[0], ()):
            return True
    return False


def _steps(steps) -> Iterator[dict]:
    """Every step, nested ones included."""
    if isinstance(steps, dict):
        steps = [steps]
    if not isinstance(steps, list):
        return
    for step in steps:
        if not isinstance(step, dict):
            continue
        yield step
        for key in ("sequence", "then", "else", "default", "parallel"):
            yield from _steps(step.get(key))
        repeat = step.get("repeat")
        if isinstance(repeat, dict):
            yield from _steps(repeat.get("sequence"))
        for option in step.get("choose") or []:
            if isinstance(option, dict):
                yield from _steps(option.get("sequence"))


def _steps_lower(hass, steps: Iterable, seen: set, depth: int) -> bool:
    return any(_step_lowers(hass, step, seen, depth) for step in _steps(list(steps)))


def _step_targets(step: dict) -> list:
    ids = []
    for holder in (step, step.get("target"), step.get("data")):
        if isinstance(holder, dict):
            value = holder.get("entity_id")
            if isinstance(value, str) and "{" in value:
                raise _Unreadable(value)
            ids.extend(_ids(value))
    return ids


def _step_lowers(hass, step: dict, seen: set, depth: int) -> bool:
    if "scene" in step and isinstance(step.get("scene"), str):
        return _target_lowers(hass, step["scene"], seen, depth + 1)
    if "device_id" in step and "domain" in step and "type" in step:
        return str(step.get("type")) in _OPEN_DEVICE_TYPES.get(str(step.get("domain")), ())
    action = step.get("action", step.get("service"))
    if action is None:
        return False
    action = str(action)
    if "{" in action or "." not in action:
        raise _Unreadable(action)
    domain, _, service = action.partition(".")
    if domain in INDIRECTION_DOMAINS:
        if service.lower() in _DOES_NOTHING:
            return False
        targets = (_call_targets(domain, service.lower(), _step_targets(step))
                   if domain != "script" or service in _SCRIPT_SERVICES
                   else [f"script.{service}"])
        return any(_target_lowers(hass, t, seen, depth + 1) for t in targets)
    if domain == "homeassistant" and service in _PASS_THROUGH:
        targets = _step_targets(step)
        return (any(t.partition(".")[0] in _GUARDED_DOMAINS for t in targets)
                or any(_target_lowers(hass, t, seen, depth + 1) for t in targets
                       if t.partition(".")[0] in INDIRECTION_DOMAINS))
    from .policy import classify, _guard_lowering
    if _guard_lowering(domain, service):
        return True
    return classify(domain, service, "")[0] in ("high", "critical")
