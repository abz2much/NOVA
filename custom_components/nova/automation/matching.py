"""Which loaded automations use the devices a suggestion would control.

Home Assistant says which entities, devices and areas an automation uses, not
what it does with them. So a match is only ever a possible overlap for the
user to look at, never proof that the suggestion is already automated.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Collection, Iterable

from .models import MATCH_NEW, MATCH_OVERLAP, MatchRef, MatchResult


def action_targets(node: Any) -> set[str]:
    """The entity ids an automation's actions name, nested steps included."""
    if isinstance(node, (list, tuple)):
        return {found for item in node for found in action_targets(item)}
    if not isinstance(node, Mapping):
        return set()
    named = node.get("entity_id") or []
    found = {named} if isinstance(named, str) else set(named)
    return found.union(*(action_targets(value) for value in node.values()))


def classify_result(candidate: Mapping, records: Iterable[Any],
                    places: Collection[str] = ()) -> MatchResult:
    """The automations that use an entity the candidate acts on, or its
    device or area (``places``: their ids)."""
    targets = action_targets(candidate.get("actions") or candidate.get("action"))
    matches = tuple(
        MatchRef(record.entity_id, record.name) for record in records
        if targets.intersection(record.referenced_entities)
        or set(places).intersection((*record.referenced_devices, *record.referenced_areas)))
    if matches:
        return MatchResult(MATCH_OVERLAP, matches, "a loaded automation uses the same device")
    return MatchResult(MATCH_NEW, (), "no overlap found")


def classify(candidate: Mapping, records: Iterable[Any],
             places: Collection[str] = ()) -> dict[str, Any]:
    """classify_result as ``{"status", "matches": [{"entity_id", "name"}],
    "reason"}``."""
    return classify_result(candidate, records, places).to_dict()
