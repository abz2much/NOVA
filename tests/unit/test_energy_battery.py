"""The battery following the outlook (energy_battery.py): the plan taken
from the outlook's advice, and the move it means now. Pure."""
from datetime import datetime, timedelta, timezone

import pytest

T0 = datetime(2026, 12, 9, 19, 0, tzinfo=timezone.utc)


@pytest.fixture
def eb(load):
    return load("energy_battery")


TOPUP = {"kind": "cheap_topup", "when": (T0 + timedelta(hours=7)).isoformat(),
         "until": (T0 + timedelta(hours=11)).isoformat(), "kwh": 6.0}
HOLD = {"kind": "battery_hold", "when": (T0 + timedelta(hours=2)).isoformat(), "kwh": 3.0}


def test_a_top_up_charges_from_the_grid_in_its_window(eb):
    plan = eb.plan_from_advice(None, [TOPUP], T0)
    assert eb.move(plan, T0, stored_kwh=4.0)[0] == "normal"
    plan, (what, why) = eb.step(plan, T0 + timedelta(hours=8), stored_kwh=4.0)
    assert what == "charge" and "cheap" in why
    assert eb.step(plan, T0 + timedelta(hours=9), stored_kwh=9.0)[1][0] == "charge"
    assert eb.step(plan, T0 + timedelta(hours=9, minutes=30), stored_kwh=10.0)[1][0] == "normal"


def test_a_top_up_ends_with_its_window(eb):
    plan = eb.plan_from_advice(None, [TOPUP], T0)
    plan, _ = eb.step(plan, T0 + timedelta(hours=8), stored_kwh=4.0)
    plan, (what, _why) = eb.step(plan, T0 + timedelta(hours=11), stored_kwh=5.0)
    assert what == "normal" and plan is None


def test_a_hold_lasts_until_the_expensive_hours(eb):
    plan = eb.plan_from_advice(None, [HOLD], T0)
    assert eb.move(plan, T0 + timedelta(hours=1), stored_kwh=5.0)[0] == "hold"
    assert eb.move(plan, T0 + timedelta(hours=2), stored_kwh=5.0)[0] == "normal"


def test_a_plan_is_kept_when_the_advice_is_gone(eb):
    plan = eb.plan_from_advice(None, [TOPUP], T0)
    assert eb.plan_from_advice(plan, [], T0 + timedelta(hours=8)) == plan


def test_no_advice_means_normal(eb):
    assert eb.move(eb.plan_from_advice(None, [], T0), T0, stored_kwh=5.0)[0] == "normal"


@pytest.fixture
def battery_device(load, monkeypatch, fake_hass):
    import sys
    import types
    ents, devs = {}, {}
    er = sys.modules["homeassistant.helpers.entity_registry"]
    dr = sys.modules["homeassistant.helpers.device_registry"]
    monkeypatch.setattr(er, "async_get", lambda hass: types.SimpleNamespace(
        entities=ents, async_get=lambda eid: ents.get(eid)))
    monkeypatch.setattr(dr, "async_get", lambda hass: types.SimpleNamespace(
        devices=devs, async_get=lambda did: devs.get(did)))

    def entity(eid, did):
        ents[eid] = types.SimpleNamespace(entity_id=eid, device_id=did, labels=set(), disabled_by=None)
    entity("sensor.house_battery_level", "dev_bat")
    entity("select.house_battery_mode", "dev_bat")
    entity("select.house_battery_led", "dev_bat")
    entity("select.other_mode", "dev_other")

    async def _prefs(hass):
        return {"energy_sources": [{"type": "battery", "stat_soc": "sensor.house_battery_level"}]}
    monkeypatch.setattr(load("solar"), "_read_prefs", _prefs)
    settings = {}
    devices = load("energy_devices")
    monkeypatch.setattr(devices, "_cfg", lambda key, default=None: settings.get(key, default))
    return {"entity": entity, "settings": settings}


async def test_the_battery_select_is_found_on_the_energy_dashboard_battery(eb, battery_device, fake_hass):
    assert await eb.find_select(fake_hass) == "select.house_battery_mode"


async def test_two_mode_selects_leave_it_to_the_owner(eb, battery_device, fake_hass):
    battery_device["entity"]("select.house_battery_work_mode", "dev_bat")
    assert await eb.find_select(fake_hass) == ""


async def test_a_picked_battery_select_wins(eb, battery_device, fake_hass):
    battery_device["settings"]["energy_battery_select_entity"] = "select.other_mode"
    assert await eb.find_select(fake_hass) == "select.other_mode"


async def test_a_picked_battery_select_on_a_security_device_is_refused(eb, battery_device, fake_hass):
    battery_device["entity"]("select.alarm_mode", "dev_alarm")
    battery_device["entity"]("alarm_control_panel.house", "dev_alarm")
    battery_device["settings"]["energy_battery_select_entity"] = "select.alarm_mode"
    assert await eb.find_select(fake_hass) == ""
