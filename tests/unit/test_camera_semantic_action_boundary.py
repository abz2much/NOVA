"""Camera events can be pattern TRIGGERS but must never become action
targets — enforced in code (Phase 4, v7.109.0), not only in prompt wording.
"""
import json
import types

import pytest


@pytest.fixture
def pa(load):
    return load("pattern_analyzer")


@pytest.fixture
def agent_domains():
    """agent.py can't be fully imported in the unit sandbox (heavy HA
    module-level imports); the allowlist itself is a plain module-level
    set literal, extracted via the same ast pattern test_websocket_admin_gate
    uses for source-level guards."""
    import ast
    from pathlib import Path
    src = (Path(__file__).resolve().parents[2] / "custom_components" / "nova"
           / "agent_runtime" / "capabilities" / "control.py")
    tree = ast.parse(src.read_text())
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name) and tgt.id == "_EXECUTE_PLAN_ALLOWED_DOMAINS":
                    return {e.value for e in node.value.elts if isinstance(e, ast.Constant)}
    raise AssertionError("_EXECUTE_PLAN_ALLOWED_DOMAINS not found in the control capability")


# ── pattern_analyzer.service_for: never an action mapping for camera_event ───

@pytest.mark.parametrize("state", [
    "person", "vehicle", "animal", "package_delivered", "activity", "on", "off",
])
def test_camera_event_never_gets_a_service_mapping(pa, state):
    assert pa.service_for(f"camera_event.front_door", state) is None


def test_camera_event_domain_excluded_even_with_onoff_style_state(pa):
    """Confirms this isn't accidentally caught by the generic on/off
    mapping meant for light/switch/fan/etc — camera_event is excluded by
    its own explicit domain check, checked before any state-based logic."""
    assert pa.service_for("camera_event.garage", "on") is None
    assert pa.service_for("camera_event.garage", "off") is None


def test_real_domains_still_get_their_service_mapping(pa):
    """Sanity check the boundary test isn't vacuous — service_for still
    works normally for real, actuatable domains."""
    assert pa.service_for("light.porch", "on") == {"service": "light.turn_on", "entity_id": "light.porch"}
    assert pa.service_for("lock.front_door", "locked") == {"service": "lock.lock", "entity_id": "lock.front_door"}


# ── execute_plan's own domain allowlist ───────────────────────────────────────

def test_camera_event_domain_not_in_execute_plan_allowlist(agent_domains):
    assert "camera_event" not in agent_domains


def test_execute_plan_allowlist_still_covers_real_home_control_domains(agent_domains):
    for domain in ("light", "switch", "lock", "cover", "climate", "scene"):
        assert domain in agent_domains


# ── camera events remain usable as TRIGGERS (the positive side of the boundary) ──

def _learned(load):
    return json.loads(load("automation.suggestions")._sequence_automation(
        {"trigger": {"entity": "camera_event.front_door", "state": "package_delivered"},
         "action": {"entity": "light.porch", "state": "on"}, "delay_seconds": 0},
        lambda entity_id: entity_id))


def test_a_learned_camera_event_triggers_on_novas_event_entity(load, monkeypatch):
    """History is kept under camera_event.<place>; the automation uses the
    place's real event entity, whatever the user has renamed it to. Nova
    reloading brings the last event back, which is not a new one."""
    monkeypatch.setitem(load("camera_semantic").event_entities, "front_door",
                        types.SimpleNamespace(entity_id="event.my_front_door"))
    made = _learned(load)
    assert made["trigger"] == {"platform": "state", "entity_id": "event.my_front_door",
                               "not_from": "unavailable"}
    assert made["condition"] == [{
        "condition": "template",
        "value_template":
            "{{ trigger.to_state.attributes.event_type == 'package_delivered' }}"}]


def test_without_the_event_entity_there_is_only_advice(load, monkeypatch):
    monkeypatch.setattr(load("camera_semantic"), "event_entities", {})
    assert "trigger" not in _learned(load)
