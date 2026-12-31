"""A suggestion pasted into Home Assistant's automation editor and saved: Nova
links the two on the reload the editor makes, on a real hass."""
from __future__ import annotations

import json
import os

import yaml
from homeassistant.core import CoreState
from homeassistant.setup import async_setup_component

from .test_wiring_smoke import _make_entry


async def _setup(hass, automations: list):
    os.makedirs(hass.config.config_dir, exist_ok=True)
    with open(hass.config.path("configuration.yaml"), "w", encoding="utf-8") as fh:
        fh.write("automation: !include automations.yaml\n")
    with open(hass.config.path("automations.yaml"), "w", encoding="utf-8") as fh:
        fh.write(yaml.safe_dump(automations) if automations else "[]\n")
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "automation", {"automation": automations})
    entry = _make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _suggest() -> int:
    from custom_components.nova import paths
    from custom_components.nova.persistence import sqlite as stores
    conn = stores.connect(paths.patterns_db())
    stores.ensure(conn, "pattern_log", "automation_trials")
    conn.execute("DELETE FROM suggestions")
    conn.execute("DELETE FROM automation_trials")
    sid = conn.execute(
        "INSERT INTO suggestions (created, description, automation_yaml) VALUES (?, ?, ?)",
        ("2026-12-01T10:00:00", "Porch light comes on at 18:00", json.dumps({
            "alias": "Porch evening", "trigger": {"platform": "time", "at": "18:00:00"},
            "action": {"service": "light.turn_on", "entity_id": "light.porch"}}))).lastrowid
    conn.commit()
    conn.close()
    return sid


def _status(sid: int) -> str:
    from custom_components.nova.automation.suggestions import SuggestionStore
    return SuggestionStore().get(sid)["status"]


async def _pasted(hass, sid: int) -> dict:
    """What the editor saves: the pasted YAML with the id it adds itself."""
    from custom_components.nova.automation import handover
    out = await handover.async_build(hass, sid)
    assert out["ok"], out
    return {"id": "1766400000000", **yaml.safe_load(out["yaml"])}


async def _save(hass, item: dict):
    with open(hass.config.path("automations.yaml"), "w", encoding="utf-8") as fh:
        yaml.safe_dump([item], fh)
    await hass.services.async_call("automation", "reload", {"id": item["id"]}, blocking=True)
    await hass.async_block_till_done()


async def _finish(hass):
    # Home Assistant leaves automations running when a test ends; their timers
    # would fail the test.
    await hass.services.async_call("automation", "turn_off", {"entity_id": "all"}, blocking=True)


async def test_saving_in_the_editor_settles_the_suggestion(hass, hass_ws_client):
    await _setup(hass, [])
    sid = _suggest()
    item = await _pasted(hass, sid)
    item["triggers"][0]["at"] = "18:30:00"                  # edited before saving
    assert _status(sid) == "pending"
    await _save(hass, item)
    assert _status(sid) == "installed"
    item["alias"] = "My porch"                              # once added, any name will do
    await _save(hass, item)

    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "nova/list_automation_trials"})
    [row] = [t for t in (await ws.receive_json())["result"]["trials"] if t["suggestion_id"] == sid]
    assert row["name"] == "My porch" and row["automation_id"] == item["id"]
    await _finish(hass)


async def test_a_suggestion_renamed_before_it_is_saved_is_settled(hass):
    await _setup(hass, [])
    sid = _suggest()
    item = await _pasted(hass, sid)
    item |= {"alias": "My porch", "description": "Mine"}
    await _save(hass, item)
    assert _status(sid) == "installed"
    await _finish(hass)


async def test_an_automation_added_while_nova_was_off_is_found_at_startup(hass):
    entry = await _setup(hass, [])
    sid = _suggest()
    item = await _pasted(hass, sid)
    await hass.config_entries.async_unload(entry.entry_id)
    with open(hass.config.path("automations.yaml"), "w", encoding="utf-8") as fh:
        yaml.safe_dump([item], fh)
    await hass.services.async_call("automation", "reload", blocking=True)
    await hass.async_block_till_done()
    assert _status(sid) == "pending"                        # nothing listens after the unload
    # As in a restart, where automations may load after Nova.
    hass.set_state(CoreState.starting)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _status(sid) == "pending"
    hass.set_state(CoreState.running)
    hass.bus.async_fire("homeassistant_started")
    await hass.async_block_till_done()
    assert _status(sid) == "installed"
    await _finish(hass)
