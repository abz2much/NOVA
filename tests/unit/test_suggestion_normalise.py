"""The pure normaliser that turns each stored suggestion into a current Home
Assistant automation, and the service lookup behind it."""
import json

import pytest


@pytest.fixture
def pa(load):
    return load("pattern_analyzer")


def _stored(alias, trigger, action, **more):
    return json.dumps({"alias": alias, "trigger": trigger, "action": action, **more})


def _state_trigger(entity, to):
    return {"platform": "state", "entity_id": entity, "to": to}


# ── normalize_suggestion_automation (pure) ───────────────────────────────────

def test_time_routine_is_installable_and_brought_up_to_date(pa):
    out = pa.normalize_suggestion_automation(_stored(
        "Nova Learned: light.porch on at 18:00",
        {"platform": "time", "at": "18:00:00"},
        {"service": "light.turn_on", "entity_id": "light.porch"}))
    assert out["installable"] is True
    # the old key names are replaced by the current ones
    assert out["trigger"][0]["trigger"] == "time"
    assert "platform" not in out["trigger"][0]
    assert out["action"][0]["action"] == "light.turn_on"
    assert "service" not in out["action"][0]


def test_a_sequence_keeps_its_delay_step_as_it_was(pa):
    out = pa.normalize_suggestion_automation(_stored(
        "Nova Learned: light.hall after binary_sensor.door",
        _state_trigger("binary_sensor.door", "on"),
        [{"delay": "00:01:00"},
         {"service": "light.turn_on", "entity_id": "light.hall"}]))
    assert out["installable"] is True
    assert out["action"][0] == {"delay": "00:01:00"}
    assert out["action"][1]["action"] == "light.turn_on"


def test_a_presence_pattern_is_installable(pa):
    out = pa.normalize_suggestion_automation(_stored(
        "Nova Learned: light.entry when person.username home",
        _state_trigger("person.username", "home"),
        {"service": "light.turn_on", "entity_id": "light.entry"}))
    assert out["installable"] is True
    assert out["alias"].startswith("Nova Learned")


def test_a_manual_review_note_is_advice_only(pa):
    out = pa.normalize_suggestion_automation(json.dumps(
        {"note": "Consider automating: 'goodnight' at 23:00", "type": "manual_review"}))
    assert out["installable"] is False
    assert "advisory" in out["reason"]


def test_a_bare_note_is_not_installable(pa):
    out = pa.normalize_suggestion_automation(json.dumps({"note": "some description"}))
    assert out["installable"] is False


@pytest.mark.parametrize("payload", [
    "", "not json{", "[1,2,3]", json.dumps({"alias": "x"})])
def test_a_payload_that_is_not_an_automation_is_refused(pa, payload):
    assert pa.normalize_suggestion_automation(payload)["installable"] is False


# ── service_for: the right service for each domain (v6.52.1) ─────────────────

@pytest.mark.parametrize("entity, state, service", [
    ("light.porch", "on", "light.turn_on"),
    ("switch.pump", "off", "switch.turn_off"),
    ("fan.attic", "on", "fan.turn_on"),
])
def test_on_off_domains_use_turn_on_and_turn_off(pa, entity, state, service):
    assert pa.service_for(entity, state) == {"service": service, "entity_id": entity}


def test_a_lock_uses_lock_and_unlock_never_turn_locked(pa):
    """The bug that started this: a learned door lock routine must not become
    lock.turn_locked."""
    assert pa.service_for("lock.front", "locked") == {
        "service": "lock.lock", "entity_id": "lock.front"}
    # Unlocking is never learned into an automation: it becomes advice.
    assert pa.service_for("lock.front", "unlocked") is None


@pytest.mark.parametrize("state, service", [
    ("open", "cover.open_cover"),
    ("closed", "cover.close_cover"),
    ("opening", "cover.open_cover"),   # a state in motion means the end state
])
def test_a_cover_opens_and_closes(pa, state, service):
    assert pa.service_for("cover.garage", state)["service"] == service


@pytest.mark.parametrize("entity, state", [
    ("climate.hall", "heat"),         # needs parameters
    ("media_player.tv", "playing"),
    ("light.x", "weird_state"),
    ("notanentity", "on"),
    ("", "on"),
])
def test_a_state_with_no_plain_service_gives_nothing(pa, entity, state):
    assert pa.service_for(entity, state) is None


def test_a_lock_sequence_ends_up_calling_a_real_lock_service(pa):
    """The generator's lock step must come out of the normaliser as lock.lock."""
    out = pa.normalize_suggestion_automation(_stored(
        "Nova Learned: lock.front after cover.garage",
        _state_trigger("cover.garage", "closed"),
        [{"delay": "00:01:00"}, pa.service_for("lock.front", "locked")]))
    assert out["installable"] is True
    step = out["action"][1]
    assert step["action"] == "lock.lock"
    assert "turn_" not in step["action"]
