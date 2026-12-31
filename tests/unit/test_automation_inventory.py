"""Read-only automation inventory, from states and Home Assistant's public
automation functions."""
from __future__ import annotations

import sys
import types
from datetime import datetime

import pytest

from fakes import FakeHass


def _module(load):
    return load("automation_inventory")


def _automation(hass, name, state="on", *, blueprint=None, unique_id=None, **attrs):
    """One automation as Home Assistant shows it."""
    hass.states.set(f"automation.{name}", state, **attrs)
    hass.automations[f"automation.{name}"] = (unique_id, blueprint)


@pytest.fixture
def hass(monkeypatch):
    hass = FakeHass()
    hass.automations = {}
    mod = types.ModuleType("homeassistant.components.automation")
    mod.entities_in_automation = lambda hass, eid: ["sensor.outdoor", "light.kitchen"]
    mod.devices_in_automation = lambda hass, eid: ["device-1"]
    mod.areas_in_automation = lambda hass, eid: ["kitchen"]
    mod.blueprint_in_automation = lambda hass, eid: hass.automations[eid][1]
    monkeypatch.setitem(sys.modules, "homeassistant.components.automation", mod)
    import homeassistant.helpers.entity_registry as er

    def entry(entity_id):
        unique_id = hass.automations[entity_id][0]
        return types.SimpleNamespace(
            unique_id=unique_id, created_at=datetime.fromtimestamp(1766400000)) if unique_id else None
    monkeypatch.setattr(er, "async_get", lambda hass: types.SimpleNamespace(async_get=entry))
    return hass


def test_the_inventory_reads_states_and_public_references(load, hass):
    _automation(hass, "evening", unique_id="1766400000000", friendly_name="Evening",
                last_triggered="2026-09-24T18:00:00+00:00")
    _automation(hass, "nova_porch", "off", friendly_name="Nova · Porch",
                blueprint="motion_light.yaml")
    evening, porch = _module(load).AutomationInventory(hass).refresh()
    assert evening.public_dict() == {
        "entity_id": "automation.evening", "unique_id": "1766400000000", "name": "Evening",
        "enabled": True, "last_triggered": "2026-09-24T18:00:00+00:00", "origin": "existing",
        "blueprint": None, "referenced_entities": ["light.kitchen", "sensor.outdoor"],
        "referenced_devices": ["device-1"], "referenced_areas": ["kitchen"]}
    assert (evening.created, porch.created) == (1766400000, 0)
    assert (porch.origin, porch.enabled, porch.unique_id, porch.blueprint) == (
        "nova", False, "", "motion_light.yaml")


def test_reload_refreshes_and_close_unsubscribes(load, hass):
    inv_mod = _module(load)
    _automation(hass, "first")
    callbacks = {}
    unsubscribed = []

    def listen(event_type, callback):
        callbacks[event_type] = callback
        return lambda: unsubscribed.append(event_type)

    hass.bus.async_listen = listen
    inv = inv_mod.AutomationInventory(hass)
    inv.start()
    assert inv.get("automation.first") is not None
    assert list(callbacks) == ["automation_reloaded"]          # nothing else, no state_changed

    _automation(hass, "second")
    callbacks["automation_reloaded"](types.SimpleNamespace())
    assert inv.get("automation.second") is not None

    inv.close()
    assert unsubscribed == ["automation_reloaded"]
    assert inv.records() == []


def test_context_tracker_attributes_automation_user_and_external(load):
    inv_mod = _module(load)
    inventory = types.SimpleNamespace(get=lambda entity_id: types.SimpleNamespace(
        origin="nova" if entity_id == "automation.nova" else "existing"))
    tracker = inv_mod.AutomationContextTracker(inventory, ttl=60, max_entries=64)

    tracker.record_trigger(types.SimpleNamespace(
        data={"entity_id": "automation.nova"},
        context=types.SimpleNamespace(id="ctx-nova")), now=10)
    tracker.record_trigger(types.SimpleNamespace(
        data={"entity_id": "automation.existing"},
        context=types.SimpleNamespace(id="ctx-existing")), now=10)

    nova = tracker.resolve_state(types.SimpleNamespace(context=types.SimpleNamespace(
        id="ctx-nova", parent_id=None, user_id=None)), now=11)
    existing = tracker.resolve_state(types.SimpleNamespace(context=types.SimpleNamespace(
        id="child", parent_id="ctx-existing", user_id=None)), now=11)
    user = tracker.resolve_state(types.SimpleNamespace(context=types.SimpleNamespace(
        id="user-ctx", parent_id=None, user_id="user-1")), now=11)
    external = tracker.resolve_state(types.SimpleNamespace(context=types.SimpleNamespace(
        id="external", parent_id=None, user_id=None)), now=11)

    assert (nova.kind, nova.entity_id) == ("nova_automation", "automation.nova")
    assert (existing.kind, existing.entity_id) == (
        "automation", "automation.existing")
    assert user.kind == "user"
    assert external.kind == "device_or_integration"


def test_context_tracker_is_bounded_and_expires(load):
    inv_mod = _module(load)
    tracker = inv_mod.AutomationContextTracker(ttl=60, max_entries=64)
    for idx in range(80):
        tracker.record_trigger(types.SimpleNamespace(
            data={"entity_id": f"automation.a{idx}"},
            context=types.SimpleNamespace(id=f"ctx-{idx}")), now=idx)
    assert len(tracker._contexts) <= 64
    expired = tracker.resolve_state(types.SimpleNamespace(context=types.SimpleNamespace(
        id="ctx-79", parent_id=None, user_id=None)), now=200)
    assert expired.kind == "device_or_integration"


def _ac_tracker(inv_mod):
    """An automation that turns an AC's fan off; the AC's climate entity is
    on the same device and follows a moment later with its own context."""
    record = types.SimpleNamespace(origin="existing", referenced_entities=(
        "fan.room_ac", "switch.wall", "light.checked", "person.alex"),
        referenced_devices=("dev-lamp", "dev-checked"))
    inventory = types.SimpleNamespace(get=lambda entity_id: record)
    tracker = inv_mod.AutomationContextTracker(inventory, ttl=60, max_entries=64)
    tracker.device_of = {"fan.room_ac": "dev-ac", "climate.room_ac": "dev-ac",
                         "light.hall": "dev-hall", "binary_sensor.window": "dev-window",
                         "switch.window_heater": "dev-window", "light.lamp": "dev-lamp",
                         "light.landing": "dev-landing", "switch.landing": "dev-landing"}.get
    tracker.record_trigger(types.SimpleNamespace(
        data={"entity_id": "automation.room_ac", "source": "state of switch.wall"},
        context=types.SimpleNamespace(id="ctx-run")), now=70)
    for context_id, target in [
            ("ctx-run", {"entity_id": ["fan.room_ac", "person.alex"]}),
            ("ctx-run", {"device_id": "dev-lamp"}),
            ("ctx-someone", {"entity_id": "light.hall"})]:
        tracker.record_call(types.SimpleNamespace(
            data={"domain": "homeassistant", "service": "turn_off", "service_data": target},
            context=types.SimpleNamespace(id=context_id, parent_id=None)), now=100)
    return tracker


def _change(entity_id):
    return types.SimpleNamespace(entity_id=entity_id, context=types.SimpleNamespace(
        id="device-report", parent_id=None, user_id=None))


@pytest.mark.parametrize("entity_id, seconds_later, kind", [
    ("climate.room_ac", 1, "automation"),           # same device, moments later
    ("fan.room_ac", 30, "automation"),              # the target, reported late
    ("climate.room_ac", 120, "device_or_integration"),   # too late to be the run
    ("light.lamp", 30, "automation"),               # a device the automation targets
    ("light.hall", 1, "device_or_integration"),     # a call no automation made
    ("light.checked", 1, "device_or_integration"),  # only in a condition
    ("switch.wall", 1, "device_or_integration"),    # what set it off, pressed again
    ("person.alex", 1, "device_or_integration"),    # used, but no automation moves a person
    ("switch.window_heater", 1, "device_or_integration"),   # on a sensor's device only
])
def test_a_change_soon_after_a_run_on_its_device_is_the_run(load, entity_id, seconds_later, kind):
    tracker = _ac_tracker(_module(load))
    found = tracker.resolve_state(_change(entity_id), now=100 + seconds_later)
    assert found.kind == kind
    if kind == "automation":
        assert found.entity_id == "automation.room_ac"


def test_a_device_a_run_was_seen_changing_may_report_back_late(load):
    """The automation targets an area, so its own list names no device."""
    tracker = _ac_tracker(_module(load))
    by_run = types.SimpleNamespace(entity_id="light.landing", context=types.SimpleNamespace(
        id="ctx-run", parent_id=None, user_id=None))
    assert tracker.resolve_state(_change("switch.landing"), now=101).kind == "device_or_integration"
    assert tracker.resolve_state(by_run, now=102).kind == "automation"
    assert tracker.resolve_state(_change("switch.landing"), now=150).kind == "automation"
