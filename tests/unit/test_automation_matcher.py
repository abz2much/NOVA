"""Which loaded automations touch the devices a suggestion would control.
Home Assistant says which entities, devices and areas an automation uses,
not what it does with them, so a match is only ever a possible overlap."""
from __future__ import annotations

import types

import pytest

CANDIDATE = {"triggers": [{"trigger": "time", "at": "18:00:00"}],
             "actions": [{"action": "light.turn_on", "target": {"entity_id": "light.porch"}}]}


@pytest.fixture
def classify(load):
    return load("automation_matcher").classify


def _record(name="porch", entities=(), devices=(), areas=()):
    return types.SimpleNamespace(entity_id=f"automation.{name}", name=name.title(),
                                 referenced_entities=entities, referenced_devices=devices,
                                 referenced_areas=areas)


@pytest.mark.parametrize("uses", [
    {"entities": ("light.porch", "sensor.outdoor")},
    {"devices": ("dev-porch",)},                # the visual editor's device action
    {"areas": ("porch",)},
])
def test_an_automation_using_the_same_device_is_a_possible_overlap(classify, uses):
    out = classify(CANDIDATE, [_record("hall", ("light.hall",)), _record(**uses)],
                   places={"dev-porch", "porch"})
    assert out == {"status": "possible_overlap",
                   "matches": [{"entity_id": "automation.porch", "name": "Porch"}],
                   "reason": "a loaded automation uses the same device"}


@pytest.mark.parametrize("records", [
    [], [_record("hall", ("light.hall",), ("dev-hall",), ("hall",))]])
def test_nothing_using_the_device_is_new(classify, records):
    out = classify(CANDIDATE, records, places={"dev-porch", "porch"})
    assert (out["status"], out["matches"]) == ("new", [])


@pytest.mark.parametrize("action", [
    {"service": "light.turn_on", "entity_id": ["light.hall", "light.porch"]},
    {"action": "light.turn_on", "data": {"entity_id": "light.porch"}},
    {"if": [], "then": [{"action": "light.turn_on", "target": {"entity_id": "light.porch"}}]},
])
def test_a_target_is_found_wherever_the_action_names_it(classify, action):
    assert classify({"actions": [action]}, [_record(entities=("light.porch",))]
                    )["status"] == "possible_overlap"


def test_only_what_the_suggestion_acts_on_counts(classify):
    """Sharing a trigger is no overlap."""
    candidate = dict(CANDIDATE, triggers=[
        {"trigger": "state", "entity_id": "binary_sensor.porch_motion"}])
    assert classify(candidate, [_record(entities=("binary_sensor.porch_motion",))]
                    )["status"] == "new"
