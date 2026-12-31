"""Suggested automations handed to the user as YAML to paste
(automation/handover.py). Nova never adds one itself."""
from __future__ import annotations

import json
import sqlite3
import sys
import time
import types

import pytest
import yaml

MORNING = {"platform": "time", "at": "07:30:00"}
UNLOCK = {"action": "lock.unlock", "target": {"entity_id": "lock.front"}}


@pytest.fixture
def handover(load):
    return load("automation.handover")


@pytest.fixture
def db(load, tmp_path, monkeypatch):
    """An empty suggestions database, used by every store that is opened."""
    path = str(tmp_path / "patterns.db")
    sqlite = load("persistence.sqlite")
    conn = sqlite.connect(path)
    sqlite.ensure(conn, "pattern_log", "automation_trials")
    conn.commit()
    conn.close()
    suggestions, trials = load("automation.suggestions"), load("automation.trials")
    monkeypatch.setattr(suggestions, "_db_path", lambda: path)
    monkeypatch.setattr(trials, "_DEFAULT_DB", path)
    outcomes = types.ModuleType("jc.decision_record")
    outcomes.record = outcomes.set_outcome_by_ref = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "jc.decision_record", outcomes)
    return path


@pytest.fixture
def store(load, db):
    return load("automation.suggestions").SuggestionStore(db)


@pytest.fixture
def pending(db, store):
    """Put one suggestion in the database; returns its row."""
    def add(action=None, *, trigger=MORNING, status="pending", **more):
        payload = {"alias": "light.hall on at 07:30", "trigger": trigger,
                   "action": action or {"service": "light.turn_on", "entity_id": "light.hall"},
                   **more}
        conn = sqlite3.connect(db)
        sid = conn.execute(
            "INSERT INTO suggestions (created, description, automation_yaml, status, details) "
            "VALUES ('2026-12-01T10:00:00', 'Hall light comes on at 07:30', ?, ?, '{}')",
            (json.dumps(payload), status)).lastrowid
        conn.commit()
        conn.close()
        return store.get(sid)
    return add


# ── building the YAML ───────────────────────────────────────────────────────

async def test_yaml_is_one_pasteable_automation(handover, pending, store, fake_hass):
    fake_hass.states.set("light.hall", "off", friendly_name="Hall Light")
    row = pending(mode="restart")
    out = await handover.async_build(fake_hass, row["id"])
    config = yaml.safe_load(out["yaml"])
    assert out["ok"] is True and out["alias"] == config["alias"] == "Nova · Hall Light on at 07:30"
    assert config == {
        "alias": config["alias"],
        "description": "Hall light comes on at 07:30",
        "mode": "restart",
        "triggers": [{"trigger": "time", "at": "07:30:00"}],
        "actions": [{"action": "light.turn_on", "entity_id": "light.hall"}]}
    after = store.get(row["id"])
    details = json.loads(after.pop("details"))
    assert abs(details.pop("handed_at") - time.time()) < 60
    assert details == {"handed_alias": config["alias"], "handed_uses": ["light.hall"]}
    row.pop("details")
    assert after == row                                  # copying settles nothing


async def test_a_learned_condition_is_kept(handover, pending, fake_hass):
    gate = {"condition": "time", "after": "07:00:00"}
    out = await handover.async_build(fake_hass, pending(condition=gate)["id"])
    assert yaml.safe_load(out["yaml"])["conditions"] == [gate]


@pytest.mark.parametrize("action", [
    {"service": "lock.unlock", "entity_id": "lock.front"},          # stored by an older release
    {"service": "lock.open", "entity_id": "lock.front"},
    {"service": "alarm_control_panel.alarm_disarm", "entity_id": "alarm_control_panel.home"},
    {"service": "cover.open_cover", "entity_id": "cover.garage"},   # a way in
    [{"delay": "00:01:00"}, {"service": "cover.open_cover", "entity_id": "cover.gate"}],
    {"service": "cover.open_cover", "entity_id": "cover.missing"},  # can't be read: fail closed
    {"service": "cover.open_cover", "entity_id": "cover.offline"},
    {"service": "cover.toggle", "entity_id": "cover.garage"},
    {"service": "cover.set_cover_position", "entity_id": "cover.gate", "position": 100},
    {"action": "cover.open_cover", "target": {"entity_id": "cover.garage"}},
    {"service": "cover.open_cover", "entity_id": "cover.no_class"},  # might be a garage
    {"choose": [{"conditions": [], "sequence": [UNLOCK]}]},          # however deep it sits
    {"choose": [], "default": [UNLOCK]},
    {"if": [], "then": [UNLOCK]},
    {"if": [], "then": [], "else": [UNLOCK]},
    {"parallel": [{"sequence": [UNLOCK]}]},
    {"repeat": {"count": 1, "sequence": [UNLOCK]}},
    {"service": "scene.turn_on", "entity_id": "scene.locks"},        # a scene that holds one
    {"action": "scene.turn_on", "target": {"entity_id": ["scene.lamps", "scene.garage"]}},
    {"service": "scene.turn_on", "entity_id": "scene.alarm"},
    {"service": "scene.turn_on", "entity_id": "scene.grouped"},
    {"service": "scene.turn_on", "entity_id": "scene.hidden"},       # doesn't say what it holds
    {"service": "scene.turn_on", "entity_id": "scene.missing"},
    {"service": "scene.turn_on", "entity_id": "scene.loop"},         # its groups hold each other, and a lock
    {"service": "cover.open_cover", "entity_id": "all"},
    {"service": "cover.open_cover", "entity_id": "{{ states('input_text.cover') }}"},
])
async def test_a_way_in_is_never_offered(handover, pending, fake_hass, action):
    fake_hass.states.set("cover.garage", "closed", device_class="garage")
    fake_hass.states.set("cover.gate", "closed", device_class="gate")
    fake_hass.states.set("cover.offline", "unavailable")
    fake_hass.states.set("cover.no_class", "closed")
    fake_hass.states.async_set("group.doors", "on", {"entity_id": ["light.hall", "lock.front"]})
    fake_hass.states.async_set("group.a", "on", {"entity_id": ["group.b"]})
    fake_hass.states.async_set("group.b", "on", {"entity_id": ["group.a", "lock.front"]})
    for name, holds in [("locks", ["light.hall", "lock.front"]), ("garage", ["cover.garage"]),
                        ("alarm", ["alarm_control_panel.home"]), ("grouped", ["group.doors"]),
                        ("lamps", ["light.hall"]), ("loop", ["group.a"])]:
        fake_hass.states.async_set(f"scene.{name}", "unknown", {"entity_id": holds})
    fake_hass.states.set("scene.hidden", "unknown")
    out = await handover.async_build(fake_hass, pending(action)["id"])
    assert out == {"ok": False, "reason": handover._WAY_IN_REASON}


async def test_opening_a_blind_is_still_offered(handover, pending, fake_hass):
    fake_hass.states.set("cover.blind", "closed", device_class="blind")
    row = pending({"service": "cover.open_cover", "entity_id": "cover.blind"})
    assert (await handover.async_build(fake_hass, row["id"]))["ok"] is True


async def test_a_scene_without_a_way_in_is_still_offered(handover, pending, fake_hass):
    fake_hass.states.set("cover.blind", "closed", device_class="blind")
    fake_hass.states.async_set("scene.film", "unknown", {"entity_id": ["light.hall", "cover.blind"]})
    row = pending({"service": "scene.turn_on", "entity_id": "scene.film"})
    assert (await handover.async_build(fake_hass, row["id"]))["ok"] is True


async def test_rejected_by_home_assistant_is_not_offered(handover, pending, fake_hass, monkeypatch):
    async def reject(_hass, _id, config):
        config.clear()                                   # a validator may change what it is given
        raise handover.InvalidAutomationError("Home Assistant rejected the automation configuration")
    monkeypatch.setattr(handover, "_validate_with_home_assistant", reject)
    out = await handover.async_build(fake_hass, pending()["id"])
    assert out["ok"] is False and "rejected" in out["reason"] and "yaml" not in out


@pytest.mark.parametrize("status,why", [("dismissed", "dismissed"), ("installed", "installed")])
async def test_a_settled_suggestion_is_not_offered(handover, pending, fake_hass, status, why):
    out = await handover.async_build(fake_hass, pending(status=status)["id"])
    assert out["ok"] is False and why in out["reason"]


async def test_a_camera_trigger_from_before_event_entities_is_not_offered(handover, pending, fake_hass):
    old = {"platform": "state", "entity_id": "camera_event.porch", "to": "person"}
    out = await handover.async_build(fake_hass, pending(trigger=old)["id"])
    assert out["ok"] is False and "camera event" in out["reason"]


async def test_advice_and_unknown_suggestions_say_why(handover, pending, db, fake_hass):
    conn = sqlite3.connect(db)
    row = pending()
    conn.execute("UPDATE suggestions SET automation_yaml = ?", ('{"note": "x"}',))
    conn.commit()
    conn.close()
    assert "advisory" in (await handover.async_build(fake_hass, row["id"]))["reason"]
    assert "not found" in (await handover.async_build(fake_hass, 404))["reason"]


# ── noticing that the user added it ─────────────────────────────────────────

ALIAS = "Nova · Hall Light on at 07:30"


@pytest.fixture
def copied(handover, pending, store, fake_hass):
    """A suggestion whose automation the user has copied."""
    async def make(**more):
        fake_hass.states.set("light.hall", "off", friendly_name="Hall Light")
        row = pending(**more)
        assert (await handover.async_build(fake_hass, row["id"]))["alias"] == ALIAS
        return store.get(row["id"])
    return make


@pytest.fixture
def loaded(load):
    """One automation Home Assistant has loaded."""
    def make(name=ALIAS, *, unique_id="1766400000000", entity_id="automation.hall_light", **more):
        return load("automation.models").AutomationRecord(
            entity_id=entity_id, unique_id=unique_id, name=name, **more)
    return make


@pytest.fixture
def trials(load, db):
    return load("automation.trials")


def _set_status(db, row, status):
    conn = sqlite3.connect(db)
    conn.execute("UPDATE suggestions SET status = ? WHERE id = ?", (status, row["id"]))
    conn.commit()
    conn.close()


@pytest.mark.parametrize("status", ["pending", "dismissed", "retired"])
async def test_a_copied_suggestion_is_recognised_by_its_name(
        handover, store, db, copied, loaded, trials, status):
    row = await copied()
    _set_status(db, row, status)
    assert handover.match_added([loaded()], store) == [row["id"]]
    assert store.get(row["id"])["status"] == "installed"
    [trial] = trials.list_trials()
    assert (trial["suggestion_id"], trial["automation_id"]) == (row["id"], "1766400000000")


@pytest.mark.parametrize("name", ["Evening lamp", "Hall Light on at 07:30"])
async def test_another_name_is_not_the_suggestion(handover, store, copied, loaded, name):
    row = await copied()
    assert handover.match_added([loaded(name)], store) == []
    assert store.get(row["id"])["status"] == "pending"


@pytest.mark.parametrize("minutes, uses, copies, settled", [
    (5, ("light.hall", "person.alex"), 1, True),      # renamed, with a condition added
    (90, ("light.hall",), 1, False),                  # made too long after the copy
    (-5, ("light.hall",), 1, False),                  # there before it
    (5, ("light.porch",), 1, False),                  # another device
    (5, ("light.hall",), 2, False),                   # could be either of two
])
async def test_a_renamed_one_is_recognised_as_new_and_using_the_same_devices(
        handover, store, copied, loaded, minutes, uses, copies, settled):
    rows = [await copied() for _ in range(copies)]
    record = loaded("Evening lamp", referenced_entities=uses,
                    created=time.time() + minutes * 60)
    assert handover.match_added([record], store) == ([rows[0]["id"]] if settled else [])


def test_a_suggestion_nobody_copied_is_never_settled(handover, store, pending, loaded):
    row = pending()
    assert handover.match_added([loaded()], store) == []
    assert store.get(row["id"])["status"] == "pending"


@pytest.mark.parametrize("unique_id", ["1766400000000", ""])
async def test_one_automation_settles_one_suggestion(handover, store, copied, loaded, trials,
                                                     unique_id):
    """A second suggestion can end up with the same name; the automation
    already added for the first is not taken for it."""
    first = await copied()
    records = [loaded(unique_id=unique_id)]
    handover.match_added(records, store)
    second = await copied()
    assert handover.match_added(records, store) == []
    assert (store.get(first["id"])["status"], store.get(second["id"])["status"]) == (
        "installed", "pending")
    assert len(trials.list_trials()) == 1


async def test_an_added_suggestion_cannot_be_dismissed(handover, store, copied, loaded, trials):
    row = await copied()
    handover.match_added([loaded()], store)
    assert store.dismiss(row["id"]) is False
    handover.match_added([loaded()], store)
    assert store.get(row["id"])["status"] == "installed" and len(trials.list_trials()) == 1


async def test_runs_still_count_after_the_entity_is_renamed(handover, store, copied, loaded, trials):
    await copied()
    handover.match_added([loaded()], store)
    assert trials.record_run("automation.renamed", "1766400000000") is True
    assert trials.record_run("automation.renamed_again", "1766400000000") is True
    # Another automation that took over the old entity id is not this one.
    assert trials.record_run("automation.hall_light", "42") is False
    assert trials.record_run("automation.renamed_again", None) is True   # its id can't be read
    assert trials.list_trials()[0]["run_count"] == 3


async def test_an_automation_without_an_id_counts_runs(handover, store, copied, loaded, trials):
    await copied()
    handover.match_added([loaded(unique_id="")], store)
    assert trials.record_run("automation.hall_light", None) is True
    assert trials.record_run("automation.another", None) is False
    assert trials.list_trials()[0]["run_count"] == 1
