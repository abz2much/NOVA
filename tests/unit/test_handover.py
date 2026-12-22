"""Suggested automations handed to the user as YAML to paste
(automation/handover.py). Nova never adds one itself."""
from __future__ import annotations

import json
import sqlite3
import sys
import types

import pytest
import yaml

MORNING = {"platform": "time", "at": "07:30:00"}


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
        "description": f"Hall light comes on at 07:30. {handover.marker_for(row)}",
        "mode": "restart",
        "triggers": [{"trigger": "time", "at": "07:30:00"}],
        "actions": [{"action": "light.turn_on", "entity_id": "light.hall"}]}
    assert handover.parse_marker(config["description"])[0] == row["id"]
    assert store.get(row["id"]) == row                   # copying settles nothing


async def test_a_learned_condition_is_kept(handover, pending, fake_hass):
    gate = {"condition": "time", "after": "07:00:00"}
    out = await handover.async_build(fake_hass, pending(condition=gate)["id"])
    assert yaml.safe_load(out["yaml"])["conditions"] == [gate]


@pytest.mark.parametrize("text", [
    None, "", "Suggested by Nova", "Suggested by Nova #x-3fa9c1", "Suggested by Nova #1-3fa9"])
def test_no_marker(handover, text):
    assert handover.parse_marker(text) is None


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
])
async def test_a_way_in_is_never_offered(handover, pending, fake_hass, action):
    fake_hass.states.set("cover.garage", "closed", device_class="garage")
    fake_hass.states.set("cover.gate", "closed", device_class="gate")
    fake_hass.states.set("cover.offline", "unavailable")
    fake_hass.states.set("cover.no_class", "closed")
    out = await handover.async_build(fake_hass, pending(action)["id"])
    assert out == {"ok": False, "reason": handover._WAY_IN_REASON}


async def test_opening_a_blind_is_still_offered(handover, pending, fake_hass):
    fake_hass.states.set("cover.blind", "closed", device_class="blind")
    row = pending({"service": "cover.open_cover", "entity_id": "cover.blind"})
    assert (await handover.async_build(fake_hass, row["id"]))["ok"] is True


async def test_rejected_by_home_assistant_is_not_offered(handover, pending, fake_hass, monkeypatch):
    async def reject(_hass, _id, config):
        config.clear()                                   # a validator may change what it is given
        raise handover.AutomationWriteError("Home Assistant rejected the automation configuration")
    monkeypatch.setattr(handover, "_validate_with_home_assistant", reject)
    out = await handover.async_build(fake_hass, pending()["id"])
    assert out["ok"] is False and "rejected" in out["reason"] and "yaml" not in out


@pytest.mark.parametrize("status,why", [("dismissed", "dismissed"), ("installed", "installed")])
async def test_a_settled_suggestion_is_not_offered(handover, pending, fake_hass, status, why):
    out = await handover.async_build(fake_hass, pending(status=status)["id"])
    assert out["ok"] is False and why in out["reason"]


async def test_advice_and_unknown_suggestions_say_why(handover, pending, db, fake_hass):
    conn = sqlite3.connect(db)
    row = pending()
    conn.execute("UPDATE suggestions SET automation_yaml = ?", ('{"note": "x"}',))
    conn.commit()
    conn.close()
    assert "advisory" in (await handover.async_build(fake_hass, row["id"]))["reason"]
    assert "not found" in (await handover.async_build(fake_hass, 404))["reason"]


# ── noticing that the user added it ─────────────────────────────────────────

@pytest.fixture
def loaded(load):
    """One automation Home Assistant has loaded."""
    def make(description="", *, unique_id="1766400000000", at="19:45:00", name="Evening lamp"):
        return load("automation.models").AutomationRecord(
            entity_id=f"automation.{name.lower().replace(' ', '_')}", unique_id=unique_id, name=name,
            raw_config={"alias": name, "description": description,
                        "triggers": [{"trigger": "time", "at": at}],
                        "actions": [{"action": "light.turn_on", "entity_id": "light.hall"}]})
    return make


@pytest.fixture
def trials(load, db):
    return load("automation.trials")


@pytest.mark.parametrize("status", ["pending", "dismissed", "retired"])
def test_the_marker_matches_an_edited_automation(handover, store, pending, loaded, trials, status):
    row = pending(status=status)
    record = loaded(f"My words. {handover.marker_for(row)}")
    assert handover.match_added([record], store) == [row["id"]]
    assert store.get(row["id"])["status"] == "installed"
    [trial] = trials.list_trials()
    assert (trial["suggestion_id"], trial["automation_id"]) == (row["id"], "1766400000000")


def test_a_second_match_adds_no_trial(handover, store, pending, loaded, trials):
    marker = handover.marker_for(pending())
    records = [loaded(marker, unique_id="1", name="One"), loaded(marker, unique_id="2", name="Two")]
    handover.match_added(records, store)
    handover.match_added(records, store)
    assert len(trials.list_trials()) == 1


def test_a_marker_from_another_database_is_ignored(handover, store, pending, loaded):
    row = pending()
    record = loaded(f"Suggested by Nova #{row['id']}-000000")
    assert handover.match_added([record], store) == []
    assert store.get(row["id"])["status"] == "pending"


@pytest.mark.parametrize("status,at,after", [
    ("pending", "07:30:00", "already_automated"),
    ("pending", "08:00:00", "pending"),
    ("dismissed", "07:30:00", "dismissed"),        # a decision stands without the marker
])
def test_the_same_behaviour_without_a_marker_is_covered(
        handover, store, pending, loaded, status, at, after):
    row = pending(status=status)
    handover.match_added([loaded(at=at)], store)
    assert store.get(row["id"])["status"] == after


def test_an_automation_without_an_id_counts_runs(handover, store, pending, loaded, trials):
    handover.match_added([loaded(handover.marker_for(pending()), unique_id="")], store)
    assert trials.record_run("automation.evening_lamp", None) is True
    assert trials.record_run("automation.another", None) is False
    assert trials.list_trials()[0]["run_count"] == 1


def test_a_marked_automation_counts_as_novas(load, handover, pending):
    origin = load("automation.inventory")._origin
    marked = {"alias": "Evening lamp", "description": handover.marker_for(pending())}
    assert origin("1766400000000", "Evening lamp", marked) == "nova"
    assert origin("1766400000000", "Evening lamp", {"alias": "Evening lamp"}) == "existing"
