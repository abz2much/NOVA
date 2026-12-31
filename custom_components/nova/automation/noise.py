"""What pattern learning leaves out (9.4.0).

A habit is something people do. Three kinds of repeated change look like
habits and are not:

- a device acting on its own timer, such as a camera spotlight that motion
  turns on and that turns itself off the same few seconds later every time;
- Home Assistant's own housekeeping, such as the nightly backup or updates;
- a change an automation already makes, including one it makes through
  another entity of the same device (an automation turns an AC's fan off and
  the AC's climate entity follows).

Home Assistant doesn't say what an automation does, so that is read from what
Nova saw each one do (the change log, attribution.py).

These functions are pure; the analyzer gathers their inputs.
"""
from __future__ import annotations

import statistics
from datetime import date
from typing import Any, Callable, Iterable, Optional

# A device timer: at least this many on spells, all short, nearly all alike.
MIN_SPELLS = 5
MAX_TIMER_S = 300.0
SAME_SHARE = 0.8
# A routine within this many minutes of an automation's set time is carried
# out by that automation.
SCHEDULE_WINDOW_MIN = 30
# On how many days a change must be seen before it counts as a set time, or
# before a change only put down to an automation counts as its doing.
MIN_SCHEDULE_DAYS = 3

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


def done_by_automations(rows: Iterable[tuple]) -> dict[tuple[str, str], set[str]]:
    """(entity, state) -> the automations seen making that change, from
    (automation, entity, state, timestamp, confidence) rows. One change made
    in the run's own context is proof. One only put down to a run because it
    came soon after may be a person's: it counts on MIN_SCHEDULE_DAYS days and
    at least half the days the automation changed the entity."""
    out: dict[tuple[str, str], set[str]] = {}
    guessed: dict[tuple, dict[str, set[str]]] = {}
    changed: dict[tuple, set[str]] = {}
    for automation, entity, state, stamp, confidence in rows:
        day = str(stamp)[:10]
        changed.setdefault((automation, entity), set()).add(day)
        if confidence >= 1.0:
            out.setdefault((entity, state), set()).add(automation)
        else:
            guessed.setdefault((automation, entity), {}).setdefault(state, set()).add(day)
    for (automation, entity), states in guessed.items():
        needed = max(MIN_SCHEDULE_DAYS, len(changed[automation, entity]) / 2)
        for state, days in states.items():
            if len(days) >= needed:
                out.setdefault((entity, state), set()).add(automation)
    return out


def _by_the_clock(days: set[str], every: set[str]) -> bool:
    """Whether a change seen at one time on ``days`` is a set time, of
    ``every`` day the automation changed the entity: half of them, or three
    quarters of those on the same days of the week, as with a weekend time.
    One day of the week is too few to tell from chance."""
    if len(days) < MIN_SCHEDULE_DAYS:
        return False
    if len(days) >= len(every) / 2:
        return True
    week = {date.fromisoformat(day).weekday() for day in days}
    alike = [day for day in every if date.fromisoformat(day).weekday() in week]
    return len(week) > 1 and len(days) >= len(alike) * 0.75


def set_times(rows: Iterable[tuple], device_of: dict) -> dict[str, list[int]]:
    """Entity -> the minutes after midnight an automation changes it, or
    another entity of its device, by the clock: at the same minute, or the
    next, on enough days."""
    seen: dict[tuple, dict[int, set[str]]] = {}
    for automation, entity, _state, stamp, _confidence in rows:
        when = _clock(str(stamp)[11:16])
        if when:
            minutes = seen.setdefault((automation, entity), {})
            minutes.setdefault(when[0] * 60 + when[1], set()).add(str(stamp)[:10])
    out: dict[str, set[int]] = {}
    for (_automation, entity), minutes in seen.items():
        every = set().union(*minutes.values())
        times = {minute for minute, days in minutes.items()
                 if _by_the_clock(days | minutes.get((minute + 1) % 1440, set()), every)}
        if not times:
            continue
        device = device_of.get(entity)
        reached = {e for e, d in device_of.items() if d == device} if device else set()
        for other in reached | {entity}:
            out.setdefault(other, set()).update(times)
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
               schedule: dict, is_person: Optional[Callable[[str, str], bool]] = None,
               ) -> tuple[list, dict]:
    """The patterns that are people's habits, and how many of each kind of
    noise were left out. ``is_person(entity_id, state)`` says whether a daily
    change is one a person makes (a light, a lock), not a sensor seeing
    people or an alarm mode."""
    kept: list = []
    dropped = {"self_timed": 0, "housekeeping": 0, "automated": 0, "not_a_person": 0}
    for pattern in patterns:
        target = acted_on(pattern)
        reason = None
        if any(e in housekeeping for e in (pattern.entity_ids or [])):
            reason = "housekeeping"
        elif (is_person is not None and target and pattern.pattern_type == "time_routine"
              and not is_person(target, str(pattern.details.get("state", "")))):
            reason = "not_a_person"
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


def _clock(value: Any) -> Optional[tuple[int, int]]:
    import re
    found = re.search(r"\b(\d{1,2}):(\d{2})\b", str(value or ""))
    if not found:
        return None
    hour, minute = int(found.group(1)), int(found.group(2))
    return (hour, minute) if hour < 24 and minute < 60 else None


def routine_from_fact(key: str, value: str, entity_by_name: dict,
                      ) -> Optional[tuple[str, str, int, int]]:
    """(entity, state, hour, minute) of the daily routine an observed fact
    states ("Driveway Light turns on" / "around 18:50 most days"), or None
    when it is not one or the name no longer matches an entity."""
    for verb in (" turns ", " set to "):
        label, sep, state = str(key or "").rpartition(verb)
        if sep and label and state:
            entity = entity_by_name.get(label.strip())
            when = _clock(value)
            if entity and when:
                return (entity, state.strip(), when[0], when[1])
            return None
    return None


def routine_from_key(routine_key: str, data: Any = None,
                     ) -> Optional[tuple[str, str, int, int]]:
    """(entity, state, hour, minute) of a stored daily routine from its key
    ("light.driveway|on|18") and stored data, or None for another kind."""
    import json
    parts = str(routine_key or "").split("|")
    if len(parts) != 3 or parts[0] == "cmd" or "." not in parts[0]:
        return None
    try:
        hour = int(parts[2])
    except ValueError:
        return None
    details = data
    if isinstance(data, str):
        try:
            details = json.loads(data)
        except ValueError:
            details = {}
    minute = details.get("minute") if isinstance(details, dict) else None
    return (parts[0], parts[1], hour, int(minute or 0))


def entities_by_name(names: dict) -> dict:
    """Friendly name -> entity, from entity -> friendly name. A name two
    entities share matches neither, so a fact is never pinned on the wrong
    one."""
    seen: dict = {}
    shared: set = set()
    for entity, name in names.items():
        if not name:
            continue
        if name in seen:
            shared.add(name)
        seen[name] = entity
    return {name: entity for name, entity in seen.items() if name not in shared}
