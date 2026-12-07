"""Lights left on while everyone is out (9.4.1).

The one kind of suggestion that saves something real: when every person has
left and lights or switches are still on ten minutes later, on enough days,
Nova suggests turning them off when everyone leaves. Pure functions; the
analyzer reads the rows from patterns.db.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Iterable, Optional

AWAY_MINUTES = 10
MIN_DAYS = 5
# Lights only: a switch can be a camera, siren or freezer plug left on on
# purpose while the house is empty.
WASTE_DOMAINS = ("light",)
_NOT_KNOWN = frozenset({"unknown", "unavailable", ""})


def left_on_while_away(rows: Iterable[tuple[str, str, datetime]], people: list,
                       away_minutes: int = AWAY_MINUTES,
                       away_days: Optional[set] = None) -> dict[str, set]:
    """Entity -> the days it was on when everyone left and still on
    ``away_minutes`` later. Rows are (entity_id, state, when), oldest first.
    Nobody counts as away while any person's state is not known. With
    "zone.home" in ``people`` its count is used instead: out at "0"."""
    wait = timedelta(minutes=away_minutes)
    where: dict[str, str] = {}
    on: set = set()
    found: dict[str, set] = {}
    away_since: Optional[datetime] = None
    left_on: set = set()
    checked = False

    def check(now: datetime) -> None:
        nonlocal checked
        if away_since is not None and not checked and now - away_since >= wait:
            if away_days is not None:
                away_days.add((away_since + wait).date())
            for entity in left_on & on:
                found.setdefault(entity, set()).add((away_since + wait).date())
            checked = True

    for entity, state, when in rows:
        check(when)
        domain = entity.split(".", 1)[0]
        if entity == "zone.home" and entity in people:
            # How many people are home, as Home Assistant counts them.
            everyone_out = state == "0"
            if everyone_out and away_since is None:
                away_since, left_on, checked = when, set(on), False
            elif not everyone_out:
                away_since = None
        elif domain == "person":
            if state in _NOT_KNOWN:
                where.pop(entity, None)
            else:
                where[entity] = state
            everyone_out = (all(p in where for p in people)
                            and all(where[p] != "home" for p in people))
            if everyone_out and away_since is None:
                away_since, left_on, checked = when, set(on), False
            elif not everyone_out:
                away_since = None
        elif domain in WASTE_DOMAINS:
            if state == "on":
                on.add(entity)
            else:
                on.discard(entity)
    return found


def away_pattern(days: dict[str, set], *, away_days: int, model: Any,
                 min_days: int = MIN_DAYS):
    """One suggestion for every light or switch left on while away on at
    least ``min_days`` days, or None. Confidence is how often the worst one
    was left on: 0.5 and 0.04 a day (5 days 0.70, 10 days 0.90), at most 0.95."""
    often = {entity: len(d) for entity, d in days.items() if len(d) >= min_days}
    if not often or away_days <= 0:
        return None
    entities = sorted(often)
    worst = max(often.values())
    return model.DetectedPattern(
        "away_waste", "Lights left on when everyone is out", entities,
        round(min(0.95, 0.5 + 0.04 * worst), 3), worst,
        details={"days": often, "away_days": away_days})
