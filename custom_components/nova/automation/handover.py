"""Suggested automations, handed to the user as YAML to paste.

Nova never adds an automation itself. It builds one, checks it with Home
Assistant's own validator and remembers its name, so the suggestion can be
linked to the automation once the user has saved it.
"""
from __future__ import annotations

import copy
import threading
import time
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

import yaml

from .models import SUGGESTION_APPROVED, SUGGESTION_PENDING, AutomationRecord

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

    from .suggestions import SuggestionStore

# Two reloads close together must not both record the same automation.
_MATCHING = threading.Lock()
# How long after the copy a new automation can still be the one it was for.
_PASTED_WITHIN_S = 3600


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
    {"ok": True, "yaml", "alias"}, or {"ok": False, "reason"}. The name it goes
    under, the entities it uses and the time are kept with the suggestion, to
    recognise it once added."""
    from .matching import action_targets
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
        "description": row["description"],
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
    copy_made = {"handed_alias": config["alias"], "handed_at": time.time(),
                 "handed_uses": sorted(action_targets(
                     [config["triggers"], config.get("conditions"), config["actions"]]))}
    await hass.async_add_executor_job(
        lambda: SuggestionStore().edit_details(
            suggestion_id, lambda details: details | copy_made))
    return {"ok": True, "alias": config["alias"],
            "yaml": yaml.safe_dump(config, sort_keys=False, allow_unicode=True)}


def match_added(records: list[AutomationRecord], store: SuggestionStore) -> list[int]:
    """Mark the copied suggestions the user has added as installed, and return
    their ids. An added one is an automation no other suggestion has settled
    on, with the name it was copied under or, renamed before it was saved, one
    made soon after the copy that uses the same entities. Blocking."""
    from . import trials
    settled = []

    def named(record, sid) -> bool:
        return record.name == waiting[sid]["handed_alias"]

    def renamed(record, sid) -> bool:
        return (0 <= record.created - waiting[sid]["handed_at"] <= _PASTED_WITHIN_S
                and set(waiting[sid]["handed_uses"]) <= set(record.referenced_entities))

    with _MATCHING:
        waiting = store.handed_over()
        taken = {trial[key] for trial in (trials.list_trials() if waiting else [])
                 for key in ("automation_id", "automation_entity_id")}
        free = [r for r in records if (r.unique_id or r.entity_id) not in taken]
        for same in (named, renamed):
            for record in list(free):
                found = [sid for sid in waiting if same(record, sid)]
                # A name used twice is the latest copy's. Which of two a renamed
                # one came from can't be told, so it settles neither.
                if not found or (same is renamed and len(found) > 1):
                    continue
                waiting.pop(found[-1])
                free.remove(record)
                store.mark_installed(found[-1], record.unique_id, record.entity_id)
                settled.append(found[-1])
    return settled


async def async_match_added(hass: HomeAssistant, inventory: Any) -> list[int]:
    """match_added against what Home Assistant has loaded right now. The
    inventory's own reload listener may not have run yet, so it is refreshed
    here."""
    from .suggestions import SuggestionStore
    records = inventory.refresh()
    return await hass.async_add_executor_job(lambda: match_added(records, SuggestionStore()))
