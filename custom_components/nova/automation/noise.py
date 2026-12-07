"""What pattern learning leaves out (9.4.0).

A habit is something people do. Three kinds of repeated change look like
habits and are not:

- a device acting on its own timer, such as a camera spotlight that motion
  turns on and that turns itself off the same few seconds later every time;
- Home Assistant's own housekeeping, such as the nightly backup or updates;
- a change an automation already makes, including one it makes through
  another entity of the same device (an automation turns an AC's fan off and
  the AC's climate entity follows).

These functions are pure; the analyzer gathers their inputs.
"""
from __future__ import annotations

import statistics
from typing import Any, Callable, Iterable, Optional

# A device timer: at least this many on spells, all short, nearly all alike.
MIN_SPELLS = 5
MAX_TIMER_S = 300.0
SAME_SHARE = 0.8
# A routine within this many minutes of an automation's clock time is
# carried out by that automation.
SCHEDULE_WINDOW_MIN = 30

_HOUSEKEEPING_PLATFORMS = frozenset({"backup"})
_HOUSEKEEPING_DOMAINS = frozenset({"update"})


def on_durations(rows: Iterable[tuple[str, float]]) -> list[float]:
    """Seconds each "on" lasted, from (state, timestamp) rows oldest first.
    An "on" still running at the end is left out."""
    out: list[float] = []
    started: Optional[float] = None
    for state, stamp in rows:
        if state == "on":
            if started is None:
                started = float(stamp)
        elif started is not None:
            out.append(float(stamp) - started)
            started = None
    return out


def self_timed(durations: list[float]) -> bool:
    """Whether the on spells look like the device's own timer: enough of
    them, short, and nearly all the same length."""
    if len(durations) < MIN_SPELLS:
        return False
    middle = statistics.median(durations)
    if middle <= 0 or middle > MAX_TIMER_S:
        return False
    slack = max(3.0, middle * 0.1)
    alike = sum(1 for d in durations if abs(d - middle) <= slack)
    return alike / len(durations) >= SAME_SHARE


def is_housekeeping(entity_id: str, platform: str = "") -> bool:
    """Home Assistant's own housekeeping: backups and updates."""
    domain = str(entity_id).split(".", 1)[0]
    return domain in _HOUSEKEEPING_DOMAINS or str(platform or "") in _HOUSEKEEPING_PLATFORMS


def _minutes(value: Any) -> Optional[int]:
    if not isinstance(value, str):
        return None
    parts = value.strip().split(":")
    try:
        hour, minute = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
    except (ValueError, IndexError):
        return None       # an input_datetime or sensor, not a fixed time
    if not (0 <= hour < 24 and 0 <= minute < 60):
        return None
    return hour * 60 + minute


def clock_minutes(config: Any) -> list[int]:
    """The fixed clock times (minutes after midnight) an automation's time
    triggers fire at."""
    if not isinstance(config, dict):
        return []
    triggers = config.get("triggers", config.get("trigger")) or []
    if isinstance(triggers, dict):
        triggers = [triggers]
    found: set[int] = set()
    for trig in triggers:
        if not isinstance(trig, dict):
            continue
        if (trig.get("trigger") or trig.get("platform")) != "time":
            continue
        at = trig.get("at")
        for value in at if isinstance(at, list) else [at]:
            minute = _minutes(value)
            if minute is not None:
                found.add(minute)
    return sorted(found)


def targets(config: Any) -> set[str]:
    """The entities an automation's actions call a service on."""
    from .matching import action_effects
    return {entity for service, entity in action_effects(config) if service}


def schedules(configs: Iterable[Any], device_of: Callable[[str], Optional[str]],
              device_entities: dict) -> dict[str, list[int]]:
    """Entity -> the clock times an automation acts on it, or on another
    entity of its device."""
    out: dict[str, set[int]] = {}
    for config in configs:
        times = clock_minutes(config)
        if not times:
            continue
        for target in targets(config):
            device = device_of(target)
            reached = device_entities.get(device, [target]) if device else [target]
            for entity in set(reached) | {target}:
                out.setdefault(entity, set()).update(times)
    return {entity: sorted(times) for entity, times in out.items()}


def scheduled(entity_id: str, hour: int, minute: int, schedule: dict,
              window: int = SCHEDULE_WINDOW_MIN) -> bool:
    """Whether a routine at hour:minute on this entity is one an automation
    already carries out."""
    at = int(hour) * 60 + int(minute or 0)
    for when in schedule.get(entity_id, ()):
        gap = abs(when - at)
        if min(gap, 1440 - gap) <= window:
            return True
    return False


def acted_on(pattern: Any) -> Optional[str]:
    """The entity a pattern changes: a routine's device, or what a sequence
    or threshold turns on or off."""
    details = getattr(pattern, "details", None) or {}
    action = details.get("action")
    if isinstance(action, dict) and action.get("entity"):
        return str(action["entity"])
    if getattr(pattern, "pattern_type", "") == "time_routine" and pattern.entity_ids:
        return str(pattern.entity_ids[0])
    return None


def drop_noise(patterns: list, *, housekeeping: set, self_timed_ids: set,
               schedule: dict) -> tuple[list, dict]:
    """The patterns that are people's habits, and how many of each kind of
    noise were left out."""
    kept: list = []
    dropped = {"self_timed": 0, "housekeeping": 0, "automated": 0}
    for pattern in patterns:
        target = acted_on(pattern)
        reason = None
        if any(e in housekeeping for e in (pattern.entity_ids or [])):
            reason = "housekeeping"
        elif target and target in self_timed_ids:
            reason = "self_timed"
        elif (target and pattern.pattern_type == "time_routine"
              and pattern.details.get("hour") is not None
              and scheduled(target, pattern.details["hour"],
                            pattern.details.get("minute") or 0, schedule)):
            reason = "automated"
        if reason is None:
            kept.append(pattern)
            continue
        dropped[reason] += 1
        pattern.details["not_habit"] = reason   # what to clean up after it
    return kept, dropped
