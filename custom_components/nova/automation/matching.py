"""Deterministic matching between Nova suggestions and loaded HA automations.

No model call is used here. Exact matches compare a canonical form of trigger,
condition, and action. Configurations Nova cannot safely interpret (blueprints,
metadata-only compatibility records and Jinja templates, which are never
evaluated) stay explicitly uncertain: they are reported as unknown overlaps,
never guessed equivalent and never counted as proof that a candidate is new.
The one exception is literal identity: two configs whose canonical text is
identical, templates included, are the same automation.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any, Iterable

from .models import (
    MATCH_EXACT,
    MATCH_NEW,
    MATCH_OPAQUE,
    MATCH_OVERLAP,
    MatchRef,
    MatchResult,
)

_TOP_LEVEL_IGNORED = {
    "id", "alias", "description", "trace", "initial_state", "mode",
}


def _list(value: Any) -> list:
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _plain(value: Any) -> Any:
    """Stable JSON-safe structure without evaluating templates."""
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in sorted(
            value.items(), key=lambda item: str(item[0]))}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, set):
        return sorted((_plain(item) for item in value), key=repr)
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def canonical_config(config: Any) -> dict | None:
    """Canonical behavioral subset, or None when no usable config exists."""
    if not isinstance(config, Mapping):
        return None
    if "use_blueprint" in config:
        return None
    triggers = config.get("triggers", config.get("trigger"))
    conditions = config.get("conditions", config.get("condition"))
    actions = config.get("actions", config.get("action"))
    if not triggers or not actions:
        return None

    def modernize(items: Any, kind: str) -> list:
        out = []
        for item in _list(items):
            if isinstance(item, Mapping):
                item = dict(item)
                if kind == "trigger" and "platform" in item and "trigger" not in item:
                    item["trigger"] = item.pop("platform")
                if kind == "action" and "service" in item and "action" not in item:
                    item["action"] = item.pop("service")
            out.append(_plain(item))
        return out

    result = {
        "triggers": modernize(triggers, "trigger"),
        "conditions": modernize(conditions, "condition"),
        "actions": modernize(actions, "action"),
        # Home Assistant's default is single. Normalizing it prevents a
        # missing default from hiding an otherwise exact duplicate while
        # still distinguishing restart/queued/parallel behavior.
        "mode": _plain(config.get("mode", "single")),
    }
    # A few behavior-bearing top-level keys may appear on generated configs in
    # the future. Keep them while discarding identity/presentation metadata.
    for key, value in config.items():
        key = str(key)
        if key in _TOP_LEVEL_IGNORED or key in {
                "trigger", "triggers", "condition", "conditions", "action", "actions"}:
            continue
        result[key] = _plain(value)
    return result


def fingerprint(config: Any) -> str | None:
    canonical = canonical_config(config)
    if canonical is None:
        return None
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":"),
                         ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


_TEMPLATE_MARKERS = ("{{", "{%")


def _is_template(value: Any) -> bool:
    return isinstance(value, str) and any(m in value for m in _TEMPLATE_MARKERS)


def _has_template(value: Any) -> bool:
    """True when any string anywhere in ``value`` is a Jinja template."""
    if isinstance(value, Mapping):
        return any(_has_template(v) for v in value.values())
    if isinstance(value, (list, tuple, set)):
        return any(_has_template(v) for v in value)
    return _is_template(value)


# Keys of an action whose template can choose what it controls.
_TARGET_KEYS = ("action", "service", "service_template", "target", "entity_id",
                "device_id", "area_id", "floor_id", "label_id")
_DATA_KEYS = ("data", "data_template")


def _templated_target(config: Any) -> bool:
    """True when a template in the actions can choose what is controlled:
    the action itself, its target, or an entity, device or area given in
    its data. A template in a message, a condition or a trigger cannot."""
    canonical = canonical_config(config)
    if canonical is None:
        return True

    def walk(node: Any) -> bool:
        if isinstance(node, (list, tuple)):
            return any(walk(item) for item in node)
        if not isinstance(node, Mapping):
            return False
        for key in _TARGET_KEYS:
            if key in node and _has_template(node[key]):
                return True
        for key in _DATA_KEYS:
            data = node.get(key)
            if isinstance(data, Mapping) and any(
                    k in data and _has_template(data[k]) for k in _TARGET_KEYS[4:]):
                return True
        return any(walk(value) for key, value in node.items()
                   if key not in _DATA_KEYS and isinstance(value, (Mapping, list, tuple)))
    return walk(canonical.get("actions"))


def _entity_values(value: Any) -> set[str]:
    """Literal entity ids only; a templated target is not an entity id."""
    values = _list(value)
    return {str(item) for item in values
            if isinstance(item, str) and "." in item and not _is_template(item)}


def action_effects(config: Any) -> set[tuple[str, str]]:
    """Return simple ``(service, entity_id)`` effects from an automation."""
    canonical = canonical_config(config)
    if canonical is None:
        return set()
    effects: set[tuple[str, str]] = set()

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
            return
        if not isinstance(node, Mapping):
            return
        service = str(node.get("action") or node.get("service") or "")
        entities = _entity_values(node.get("entity_id"))
        target = node.get("target")
        if isinstance(target, Mapping):
            entities |= _entity_values(target.get("entity_id"))
        data = node.get("data")
        if isinstance(data, Mapping):
            entities |= _entity_values(data.get("entity_id"))
        for entity_id in entities:
            effects.add((service, entity_id))
        # choose/if/repeat/parallel may nest actions. Traversal is bounded by
        # the already-loaded config object and only visits container values.
        for value in node.values():
            if isinstance(value, (Mapping, list, tuple)):
                walk(value)

    walk(canonical["actions"])
    return effects


def classify_result(candidate: Any, records: Iterable[Any]) -> MatchResult:
    """Classify a candidate as new, exact, overlapping, or opaque-related.

    A candidate is "new" only when it is fully comparable and every loaded
    automation it is not an exact or concrete-effect match for is fully
    inspectable and non-templated. Any blueprint, metadata-only or templated
    automation Nova cannot see into makes the result uncertain."""
    candidate_fp = fingerprint(candidate)
    candidate_effects = action_effects(candidate)
    candidate_targets = {entity for _service, entity in candidate_effects}
    candidate_opaque = candidate_fp is None or _has_template(
        canonical_config(candidate))
    exact: list[MatchRef] = []
    overlaps: list[MatchRef] = []
    unknown: list[MatchRef] = []
    same_effect = False

    for record in records:
        entity_id = str(getattr(record, "entity_id", "") or "")
        name = str(getattr(record, "name", "") or entity_id)
        label = MatchRef(entity_id, name)
        raw = getattr(record, "raw_config", None)
        existing_fp = fingerprint(raw)
        if candidate_fp and existing_fp and candidate_fp == existing_fp:
            exact.append(label)
            continue
        effects = action_effects(raw)
        if candidate_effects and effects and candidate_effects.intersection(effects):
            overlaps.append(label)
            same_effect = True
            continue
        # Only a fully inspectable automation can help prove a candidate is
        # new. A blueprint, a metadata-only record, or one where a template
        # can choose what it controls, is never ruled out: referenced_entities
        # is not proof of completeness, and device and area references are
        # not resolved here. A template elsewhere (a spoken message, a
        # condition, a trigger) does not hide what it controls.
        record_opaque = existing_fp is None or _templated_target(raw)
        refs = set(getattr(record, "referenced_entities", ()) or ())
        if record_opaque:
            unknown.append(label)
        elif candidate_targets.intersection(refs):
            overlaps.append(label)

    if exact:
        return MatchResult(MATCH_EXACT, tuple(exact),
                           "an equivalent loaded Home Assistant automation exists")
    if overlaps:
        return MatchResult(MATCH_OVERLAP, tuple(overlaps),
                           "a loaded automation controls the same target",
                           same_effect=same_effect)
    if unknown:
        return MatchResult(MATCH_OPAQUE, tuple(unknown),
                           "an opaque automation may control the same target")
    if candidate_opaque:
        return MatchResult(MATCH_OPAQUE, (),
                           "the automation uses a template or blueprint Nova cannot compare")
    return MatchResult(MATCH_NEW, (), "no overlap found")


def classify(candidate: Any, records: Iterable[Any]) -> dict[str, Any]:
    """Classify a candidate as new, exact, overlapping, or opaque-related.

    Returns ``{"status", "matches": [{"entity_id", "name"}], "reason"}``."""
    return classify_result(candidate, records).to_dict()
