"""Finding the energy devices Nova may ease (energy_devices.py).

Nova finds an EV charger, hot water and a heat pump from Home Assistant's
own entities and device list. A picked entity wins over finding; two that
fit one role leave it empty rather than guess; a device that also has a
camera, alarm, lock or siren is never found and never accepted. Every
device starts in mode Off.
"""
import sys
import types

import pytest


@pytest.fixture
def ed(load, monkeypatch):
    mod = load("energy_devices")
    settings = {}
    monkeypatch.setattr(mod, "_cfg", lambda key, default=None: settings.get(key, default))
    mod._test_settings = settings
    return mod


@pytest.fixture
def reg(monkeypatch):
    """Fake entity and device registries behind Home Assistant's helpers."""
    ents, devs = {}, {}
    er = sys.modules["homeassistant.helpers.entity_registry"]
    dr = sys.modules["homeassistant.helpers.device_registry"]
    monkeypatch.setattr(er, "async_get", lambda hass: types.SimpleNamespace(
        entities=ents, async_get=lambda eid: ents.get(eid)))
    monkeypatch.setattr(dr, "async_get", lambda hass: types.SimpleNamespace(
        devices=devs, async_get=lambda did: devs.get(did)))

    class R:
        def device(self, did, name, model="", manufacturer=""):
            devs[did] = types.SimpleNamespace(id=did, name=name, name_by_user=None,
                                              model=model, manufacturer=manufacturer)

        def entity(self, eid, device_id=None):
            ents[eid] = types.SimpleNamespace(entity_id=eid, device_id=device_id,
                                              labels=set(), disabled_by=None)
    return R()


def _charger(fake_hass, reg, did="dev_charger", prefix="garage_charger"):
    reg.device(did, "Garage charger", model="Wallbox 7")
    reg.entity(f"number.{prefix}_current", did)
    reg.entity(f"sensor.{prefix}_power", did)
    reg.entity(f"switch.{prefix}_enabled", did)
    reg.entity(f"binary_sensor.{prefix}_plug", did)
    fake_hass.states.set(f"number.{prefix}_current", "16", unit_of_measurement="A",
                         min=6, max=32, step=1)
    fake_hass.states.set(f"sensor.{prefix}_power", "0", unit_of_measurement="W",
                         device_class="power")
    fake_hass.states.set(f"switch.{prefix}_enabled", "on")
    fake_hass.states.set(f"binary_sensor.{prefix}_plug", "on", device_class="plug")


def test_one_water_heater_is_found_as_hot_water(ed, fake_hass, reg):
    reg.device("dev_tank", "Tank")
    reg.entity("water_heater.tank", "dev_tank")
    fake_hass.states.set("water_heater.tank", "eco", current_temperature=52)
    found = ed.find_devices(fake_hass)["hot_water"]
    assert found.entity_id == "water_heater.tank" and found.source == "found"
    assert found.reason


def test_two_water_heaters_leave_hot_water_empty(ed, fake_hass, reg):
    for name in ("tank", "annex_tank"):
        reg.device(f"dev_{name}", name)
        reg.entity(f"water_heater.{name}", f"dev_{name}")
        fake_hass.states.set(f"water_heater.{name}", "eco")
    found = ed.find_devices(fake_hass)["hot_water"]
    assert found.entity_id == "" and found.reason == "several fit: pick one"


def test_nothing_found_says_so(ed, fake_hass, reg):
    found = ed.find_devices(fake_hass)
    assert set(found) == set(ed.KINDS)
    assert all(d.entity_id == "" and d.source == "" and d.reason for d in found.values())


def test_a_picked_entity_wins_over_finding(ed, fake_hass, reg):
    reg.device("dev_tank", "Tank")
    reg.entity("water_heater.tank", "dev_tank")
    fake_hass.states.set("water_heater.tank", "eco")
    reg.device("dev_imm", "Immersion")
    reg.entity("switch.immersion", "dev_imm")
    fake_hass.states.set("switch.immersion", "off")
    ed._test_settings["energy_hot_water_entity"] = "switch.immersion"
    found = ed.find_devices(fake_hass)["hot_water"]
    assert found.entity_id == "switch.immersion" and found.source == "picked"


def test_a_heat_pump_is_found_from_its_device(ed, fake_hass, reg):
    reg.device("dev_hp", "Outdoor unit", model="Air source heat pump 8kW")
    reg.entity("climate.heat_pump", "dev_hp")
    fake_hass.states.set("climate.heat_pump", "heat", temperature=20)
    reg.device("dev_tv", "Lounge thermostat", model="Radiator valve")
    reg.entity("climate.lounge", "dev_tv")
    fake_hass.states.set("climate.lounge", "heat", temperature=20)
    assert ed.find_devices(fake_hass)["heat_pump"].entity_id == "climate.heat_pump"


def test_the_charger_current_its_switch_and_plug_come_from_one_device(ed, fake_hass, reg):
    _charger(fake_hass, reg)
    ev = ed.find_devices(fake_hass)["ev_charger"]
    assert ev.entity_id == "number.garage_charger_current" and ev.source == "found"
    assert ev.extra["switch"] == "switch.garage_charger_enabled"
    assert ev.extra["plugged"] == "binary_sensor.garage_charger_plug"
    assert ev.extra["power"] == "sensor.garage_charger_power"
    assert ev.extra["min_a"] == 6 and ev.extra["max_a"] == 32


def test_a_charger_without_a_min_starts_at_six_amps(ed, fake_hass, reg):
    _charger(fake_hass, reg)
    fake_hass.states.set("number.garage_charger_current", "16", unit_of_measurement="A")
    assert ed.find_devices(fake_hass)["ev_charger"].extra["min_a"] == 6


def test_two_chargers_leave_the_charger_empty(ed, fake_hass, reg):
    _charger(fake_hass, reg)
    _charger(fake_hass, reg, did="dev_drive", prefix="drive_charger")
    ev = ed.find_devices(fake_hass)["ev_charger"]
    assert ev.entity_id == "" and ev.reason == "several fit: pick one"


@pytest.mark.parametrize("security", ["lock.front", "camera.porch", "siren.hall",
                                      "alarm_control_panel.house"])
def test_a_device_with_a_security_entity_is_never_found_or_accepted(ed, fake_hass, reg, security):
    reg.device("dev_tank", "Tank")
    reg.entity("water_heater.tank", "dev_tank")
    reg.entity(security, "dev_tank")
    fake_hass.states.set("water_heater.tank", "eco")
    assert ed.is_security_device(fake_hass, "water_heater.tank") is True
    assert ed.find_devices(fake_hass)["hot_water"].entity_id == ""
    ed._test_settings["energy_hot_water_entity"] = "water_heater.tank"
    picked = ed.find_devices(fake_hass)["hot_water"]
    assert picked.entity_id == "" and picked.reason == "security device"


def test_an_ordinary_device_is_not_a_security_device(ed, fake_hass, reg):
    reg.device("dev_tank", "Tank")
    reg.entity("water_heater.tank", "dev_tank")
    assert ed.is_security_device(fake_hass, "water_heater.tank") is False


def test_a_new_device_mode_is_off(ed):
    assert all(ed.device_mode(kind) == "off" for kind in ed.KINDS)


@pytest.mark.parametrize("saved, expected", [
    ({"hot_water": "peak"}, "peak"),
    ({"hot_water": "nonsense"}, "off"),
    ("not a dict", "off"),
])
def test_a_device_mode_is_read_from_the_setting(ed, saved, expected):
    ed._test_settings["energy_device_modes"] = saved
    assert ed.device_mode("hot_water") == expected


def test_the_settings_exist_with_their_defaults(load):
    schema = load("settings_schema")
    for key, default in (("energy_hot_water_entity", ""), ("energy_heat_pump_entity", ""),
                         ("energy_ev_current_entity", ""), ("energy_ev_switch_entity", ""),
                         ("energy_ev_plugged_entity", ""), ("energy_device_modes", {}),
                         ("energy_hot_water_min_c", 48.0), ("energy_heat_pump_step_c", 2.0),
                         ("energy_heat_pump_floor_c", 16.0)):
        assert schema.default(key) == default, key


def test_hot_water_and_the_heat_pump_carry_their_power_sensor(ed, fake_hass, reg):
    reg.device("dev_tank", "Tank")
    reg.entity("water_heater.tank", "dev_tank")
    reg.entity("sensor.tank_power", "dev_tank")
    fake_hass.states.set("water_heater.tank", "eco")
    fake_hass.states.set("sensor.tank_power", "2900", unit_of_measurement="W", device_class="power")
    reg.device("dev_hp", "Outdoor unit", model="Air source heat pump")
    reg.entity("climate.heat_pump", "dev_hp")
    fake_hass.states.set("climate.heat_pump", "heat", temperature=20)
    found = ed.find_devices(fake_hass)
    assert found["hot_water"].extra == {"power": "sensor.tank_power"}
    assert found["heat_pump"].extra == {"power": ""}


@pytest.mark.parametrize("kind, expected", [
    ("hot_water", "sun"), ("heat_pump", "sun"), ("ev_charger", "off")])
def test_run_on_spare_sun_is_for_hot_water_and_the_heat_pump_only(ed, kind, expected):
    ed._test_settings["energy_device_modes"] = {kind: "sun"}
    assert ed.device_mode(kind) == expected


def test_the_spare_sun_settings_exist_with_their_defaults(load):
    schema = load("settings_schema")
    for key, default in (("energy_sun_order", ["battery", "hot_water", "heat_pump"]),
                         ("energy_battery_floor_pct", 30.0),
                         ("energy_hot_water_sun_c", 60.0), ("energy_heat_pump_sun_max_c", 23.0),
                         ("energy_hot_water_run_min_h", 0.0), ("energy_hot_water_run_max_h", 0.0),
                         ("energy_hot_water_overnight", "off"),
                         ("energy_heat_pump_run_min_h", 0.0), ("energy_heat_pump_run_max_h", 0.0),
                         ("energy_heat_pump_overnight", "off")):
        assert schema.default(key) == default, key


@pytest.mark.parametrize("kind, mode, expected", [
    ("ev_charger", "ev_sun", "ev_sun"), ("ev_charger", "ev_cheap", "ev_cheap"),
    ("ev_charger", "ev_now", "ev_now"), ("hot_water", "ev_now", "off"),
    ("hot_water", "sun_battery", "sun_battery"), ("heat_pump", "sun_battery", "sun_battery"),
    ("ev_charger", "sun_battery", "off")])
def test_each_kind_has_its_own_modes(ed, kind, mode, expected):
    ed._test_settings["energy_device_modes"] = {kind: mode}
    assert ed.device_mode(kind) == expected


def test_the_car_and_battery_settings_exist_with_their_defaults(load):
    schema = load("settings_schema")
    for key, default in (("energy_ev_at_least_kwh", 0.0), ("energy_ev_up_to_kwh", 0.0),
                         ("energy_ev_charge_by", "07:00"), ("energy_ev_min_a", 6.0),
                         ("energy_ev_max_a", 0.0), ("energy_ev_battery_help", True),
                         ("energy_battery_buffer_pct", 50.0), ("energy_battery_help_gate_w", 1200.0),
                         ("energy_battery_mode", "off"), ("energy_battery_select_entity", ""),
                         ("energy_battery_option_normal", ""), ("energy_battery_option_charge", ""),
                         ("energy_battery_option_hold", "")):
        assert schema.default(key) == default, key


def test_a_picked_charger_switch_on_a_security_device_is_refused(ed, fake_hass, reg):
    _charger(fake_hass, reg)
    reg.device("dev_gate", "Gate")
    reg.entity("switch.gate_power", "dev_gate")
    reg.entity("lock.gate", "dev_gate")
    fake_hass.states.set("switch.gate_power", "on")
    ed._test_settings["energy_ev_switch_entity"] = "switch.gate_power"
    assert ed.find_devices(fake_hass)["ev_charger"].extra["switch"] == "switch.garage_charger_enabled"
