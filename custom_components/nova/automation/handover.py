"""Suggested automations, handed to the user as YAML to paste.

Nova never adds an automation itself. It builds one, checks it with Home
Assistant's own validator and marks its description, so the suggestion can be
linked to the automation once the user has saved it.
"""
from __future__ import annotations

import copy
import hashlib
import re
import threading
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

import yaml

from .models import (
    MATCH_EXACT, SUGGESTION_APPROVED, SUGGESTION_INSTALLED, SUGGESTION_PENDING,
    AutomationRecord,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .suggestions import SuggestionStore

# Two reloads close together must not both record the same automation.
_MATCHING = threading.Lock()
_MARKER = re.compile(r"Suggested by Nova #(\d+)-([0-9a-f]{6})\b")


def marker_for(row: dict) -> str:
    """The text that links an automation to this suggestion. The six
    characters come from its creation time, so a marker from a rebuilt
    database never matches another suggestion."""
    made = hashlib.sha256(str(row["created"]).encode("utf-8")).hexdigest()[:6]
    return f"Suggested by Nova #{row['id']}-{made}"


def parse_marker(description: Any) -> tuple[int, str] | None:
    """(suggestion id, its six characters), or None without a marker."""
    found = _MARKER.search(description) if isinstance(description, str) else None
    return (int(found[1]), found[2]) if found else None


class InvalidAutomationError(Exception):
    """Home Assistant's validator turned the automation down."""


async def _validate_with_home_assistant(
    hass: HomeAssistant, automation_id: str, config: dict[str, Any],
) -> None:
    """Run the same validator used by HA's automation editor."""
    try:
        from homeassistant.components.automation.config import (
            async_validate_config_item,
        )
    except ImportError:
        # Only reached by the lightweight unit-test harness. A real supported
        # Home Assistant install always provides this module.
        return
    validated = await async_validate_config_item(hass, automation_id, config)
    if validated is None:
        raise InvalidAutomationError("Home Assistant rejected the automation configuration")


def _named_alias(hass: HomeAssistant, alias: str, details: Any) -> str:
    """`alias` with known entity_ids replaced by friendly names (the names
    learned with the suggestion first, then Home Assistant's current ones).
    Never raises; returns `alias` unchanged on any problem."""
    try:
        from ..cognitive.naming import humanize_text, names_from_states
        from .models import loads_json
        learned = loads_json(details, {}) if isinstance(details, str) else details
        learned = learned.get("names") if isinstance(learned, dict) else None
        names = dict(learned) if isinstance(learned, dict) else {}
        names.update(names_from_states(hass.states.async_all()))
        return humanize_text(alias, names) if names else alias
    except Exception:
        return alias


_WAY_IN_SERVICES = frozenset({"lock.unlock", "lock.open", "alarm_control_panel.alarm_disarm"})
_WAY_IN_COVERS = frozenset({"door", "garage", "gate"})
_COVER_OPENERS = frozenset({"cover.open_cover", "cover.toggle", "cover.set_cover_position"})
_WAY_IN_REASON = ("unlocking, disarming or opening a way in is never automated from "
                  "learning; set it up yourself if you want it")


def _is_way_in(hass, entity_id: Any, seen: tuple = ()) -> bool:
    """Whether changing this entity could unlock, disarm or open a way in. A
    cover that cannot be read, or has no kind, might be a garage: fail closed."""
    domain = str(entity_id).partition(".")[0]
    if domain in ("lock", "alarm_control_panel"):
        return True
    if domain in ("scene", "group"):
        return _holds_a_way_in(hass, entity_id, seen)
    if domain != "cover":
        return False
    state = hass.states.get(entity_id)
    kind = state.attributes.get("device_class") if state is not None else None
    return (state is None or state.state in ("unavailable", "unknown")
            or kind is None or kind in _WAY_IN_COVERS)


def _holds_a_way_in(hass, entity_id: str, seen: tuple) -> bool:
    """Whether a scene or group holds a way in, or doesn't say what it holds.
    ``seen`` is what led here: groups can hold each other."""
    seen += (entity_id,)
    state = hass.states.get(entity_id)
    held = state.attributes.get("entity_id") if state is not None else None
    return not held or any(_is_way_in(hass, eid, seen) for eid in held if eid not in seen)


def opens_a_way_in(hass, steps) -> bool:
    """Whether any step, however nested, unlocks, disarms, opens a door,
    garage or gate cover, or turns on a scene that could. Toggling or setting
    a position can open a cover too."""
    if isinstance(steps, list):
        return any(opens_a_way_in(hass, step) for step in steps)
    if not isinstance(steps, dict):
        return False
    service = str(steps.get("action") or steps.get("service") or "").lower()
    if service in _WAY_IN_SERVICES:
        return True
    if service in _COVER_OPENERS or service == "scene.turn_on":
        targets = steps.get("entity_id") or (steps.get("target") or {}).get("entity_id")
        for eid in targets if isinstance(targets, list) else [targets]:
            # A target that cannot be read ("all", a template) is as unsafe
            # as a garage.
            if (str(eid).partition(".")[0] not in ("cover", "scene", "group")
                    or _is_way_in(hass, eid)):
                return True
    return any(opens_a_way_in(hass, value) for value in steps.values()
               if isinstance(value, (list, dict)))


async def async_build(hass: HomeAssistant, suggestion_id: int) -> dict:
    """One suggestion as an automation to paste into Home Assistant's editor:
    {"ok": True, "yaml", "alias"}, or {"ok": False, "reason"}. The suggestion
    itself is never changed."""
    from .suggestions import SuggestionStore, normalize_suggestion_automation

    def refused(reason: str) -> dict:
        return {"ok": False, "reason": reason}

    row = await hass.async_add_executor_job(lambda: SuggestionStore().get(suggestion_id))
    if not row:
        return refused(f"suggestion #{suggestion_id} not found")
    if row["status"] not in (SUGGESTION_PENDING, SUGGESTION_APPROVED):
        return refused(f"suggestion #{suggestion_id} is already {row["status"].replace('_', ' ')}")
    parts = normalize_suggestion_automation(row["automation_yaml"])
    if not parts["installable"]:
        return refused(parts["reason"])
    if any(str(t.get("entity_id", "")).startswith("camera_event.") for t in parts["trigger"]):
        return refused("it uses a camera event from before Nova 11; Nova updates it "
                       "the next time it checks your routines")
    if opens_a_way_in(hass, parts["action"]):
        return refused(_WAY_IN_REASON)
    config = {
        "alias": f"Nova · {_named_alias(hass, parts['alias'], row.get('details'))}",
        "description": f"{row['description'].rstrip('.')}. {marker_for(row)}",
        "mode": parts.get("mode", "single"),
        "triggers": parts["trigger"],
        **({"conditions": parts["condition"]} if parts.get("condition") else {}),
        "actions": parts["action"],
    }
    try:
        await _validate_with_home_assistant(
            hass, f"nova_suggestion_{suggestion_id}", copy.deepcopy(config))
    except Exception as exc:
        return refused(f"Home Assistant did not accept it: {exc}")
    return {"ok": True, "alias": config["alias"],
            "yaml": yaml.safe_dump(config, sort_keys=False, allow_unicode=True)}


def match_added(records: list[AutomationRecord], store: SuggestionStore) -> list[int]:
    """Settle the suggestions the user has added, and return their ids. An
    automation with a suggestion's marker makes it installed, however much was
    edited; a pending one whose exact behaviour is loaded without the marker
    is already automated. Blocking."""
    from .matching import classify
    from .suggestions import normalize_suggestion_automation
    settled = []
    with _MATCHING:
        for record in records:
            raw = record.raw_config
            marker = parse_marker(raw.get("description")) if isinstance(raw, Mapping) else None
            row = store.get(marker[0]) if marker else None
            if (not row or row["status"] == SUGGESTION_INSTALLED
                    or parse_marker(marker_for(row)) != marker):
                continue
            store.mark_installed(row["id"], record.unique_id, record.entity_id)
            settled.append(row["id"])
        for row in store.pending(limit=-1):      # every one of them
            parts = normalize_suggestion_automation(row["automation_yaml"])
            if not parts["installable"]:
                continue
            match = classify({"triggers": parts["trigger"], "actions": parts["action"],
                              "conditions": parts.get("condition") or [],
                              "mode": parts.get("mode", "single")}, records)
            if match["status"] == MATCH_EXACT:
                store.mark_covered(row["id"])
                settled.append(row["id"])
    return settled


async def async_match_added(hass: HomeAssistant, inventory: Any) -> list[int]:
    """match_added against what Home Assistant has loaded right now. The
    inventory's own reload listener may not have run yet, so it is refreshed
    here."""
    from .suggestions import SuggestionStore
    records = inventory.refresh()
    return await hass.async_add_executor_job(lambda: match_added(records, SuggestionStore()))
