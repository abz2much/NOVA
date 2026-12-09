"""The energy control tick (energy_control.py): readings in, decide, act.

It runs on its own 30 second schedule, not under proactive alerts. Ask
first sends one phone question per peak spell; a Yes eases, no answer does
nothing. Lowering the level to Tell me only puts everything back. The old
wording-only peak offer is gone.
"""
import ast
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2] / "custom_components" / "nova"
NOW = 50_000.0


@pytest.fixture
def ctl(load, monkeypatch, tmp_path, fake_hass):
    mod = load("energy_control")
    act = load("energy_act")
    devices = load("energy_devices")
    energy = load("energy")
    policy = load("policy")
    monkeypatch.setattr(act, "nova_log", lambda cat, msg: None)
    monkeypatch.setattr(act, "_store_path", lambda hass: str(tmp_path / "held.json"))
    monkeypatch.setattr(mod, "_ev_path", lambda hass: str(tmp_path / "ev.json"))
    monkeypatch.setattr(policy, "authorize_now", lambda hass, req, live=True:
                        policy.AuthorityDecision(True, "not_required", "", "low", req.source))
    act._reset()
    mod._reset()
    D = devices.Device
    found = {"ev_charger": D("ev_charger", "", "", "none found"),
             "hot_water": D("hot_water", "water_heater.tank", "found", ""),
             "heat_pump": D("heat_pump", "", "", "none found")}
    monkeypatch.setattr(devices, "find_devices", lambda hass: found)
    modes = {"hot_water": "peak"}
    monkeypatch.setattr(devices, "device_mode", lambda kind: modes.get(kind, "off"))
    level = {"agency": "opt_in"}
    monkeypatch.setattr(energy, "effective_agency", lambda: level["agency"])
    monkeypatch.setattr(energy, "_peak_threshold", lambda: 8000.0)
    house = {"w": 11500.0}
    monkeypatch.setattr(energy, "_read_whole_home_watts", lambda hass: (house["w"], "sensor.house"))
    sent = []
    notify = load("notify_targets")

    async def _send(hass, config, payload, **kw):
        sent.append(payload)
        return ["notify.mobile_app_phone"]
    monkeypatch.setattr(notify, "async_send_configured_notifications", _send)
    fake_hass.states.set("water_heater.tank", "eco", temperature=60, current_temperature=55)
    admins = {"admin_user"}

    async def _is_admin(hass, user_id):
        return user_id in admins
    monkeypatch.setattr(mod, "_is_admin", _is_admin)
    mod._test = {"sent": sent, "level": level, "house": house, "act": act}
    return mod


async def test_ask_first_asks_once_per_spell(ctl, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    sent = ctl._test["sent"]
    assert len(sent) == 1 and sent[0]["title"] == "Ease the peak?"
    (action,) = sent[0]["data"]["actions"]
    assert action["action"].startswith(ctl.ACTION_PREFIX) and action["title"] == "Yes"
    assert "hot water" in sent[0]["message"]


async def test_a_yes_eases_and_no_answer_does_nothing(ctl, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    assert fake_hass.service_calls == []
    action = ctl._test["sent"][0]["data"]["actions"][0]["action"]
    assert await ctl.on_phone_action(fake_hass, action, "admin_user") is True
    assert await ctl.on_phone_action(fake_hass, "SOMETHING_ELSE", "admin_user") is False
    await ctl.energy_tick(fake_hass, {}, now=NOW + 60)
    assert fake_hass.service_calls == [("water_heater", "set_temperature", {
        "entity_id": "water_heater.tank", "temperature": 48.0})]


async def test_do_it_eases_without_asking(ctl, fake_hass):
    ctl._test["level"]["agency"] = "autonomous"
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ctl._test["sent"] == [] and len(fake_hass.service_calls) == 1


async def test_tell_me_only_sends_nothing(ctl, fake_hass):
    ctl._test["level"]["agency"] = "advisory"
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ctl._test["sent"] == [] and fake_hass.service_calls == []


async def test_lowering_the_level_puts_everything_back(ctl, fake_hass):
    ctl._test["level"]["agency"] = "autonomous"
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ctl._test["act"].held()
    fake_hass.service_calls.clear()
    await ctl.level_set(fake_hass, "advisory")
    assert ctl._test["act"].held() == {}
    assert fake_hass.service_calls == [("water_heater", "set_temperature", {
        "entity_id": "water_heater.tank", "temperature": 60.0})]


async def test_nothing_is_decided_while_a_restart_is_being_put_back(ctl, fake_hass):
    ctl._test["level"]["agency"] = "autonomous"
    ctl._STATE["restoring"] = True
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert fake_hass.service_calls == []


def test_the_tick_runs_without_proactive_alerts_on():
    src = (ROOT / "__init__.py").read_text()
    assert 'sched.add("energy_control"' in src
    core = (ROOT / "core_runtime.py").read_text()
    assert "evaluate_for_proactive" not in core


def test_the_old_peak_offer_is_gone(load):
    energy = load("energy")
    for name in ("evaluate_for_proactive", "_peak_offer", "_never_shed", "_NEVER_SHED"):
        assert not hasattr(energy, name), name
    for path in ROOT.rglob("*.py"):
        assert "I don't have a way to actually control it" not in path.read_text(), path


def test_the_level_handler_puts_things_back():
    tree = ast.parse((ROOT / "ws_modes.py").read_text())
    src = ast.unparse(tree)
    assert "energy_control.level_set(" in src


async def test_a_tank_set_below_its_floor_is_left_alone(ctl, fake_hass):
    ctl._test["level"]["agency"] = "autonomous"
    fake_hass.states.set("water_heater.tank", "eco", temperature=45, current_temperature=50)
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert fake_hass.service_calls == []


@pytest.mark.parametrize("state", ["cool", "heat_cool", "auto", "off"])
async def test_a_heat_pump_not_heating_is_left_alone(ctl, fake_hass, monkeypatch, load, state):
    devices = load("energy_devices")
    D = devices.Device
    found = {"ev_charger": D("ev_charger", "", "", "none found"),
             "hot_water": D("hot_water", "", "", "none found"),
             "heat_pump": D("heat_pump", "climate.heat_pump", "found", "", {"power": ""})}
    monkeypatch.setattr(devices, "find_devices", lambda hass: found)
    monkeypatch.setattr(devices, "device_mode", lambda kind: "peak")
    ctl._test["level"]["agency"] = "autonomous"
    fake_hass.states.set("climate.heat_pump", state, temperature=21)
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert fake_hass.service_calls == []
    fake_hass.states.set("climate.heat_pump", "heat", temperature=21)
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    assert fake_hass.service_calls == [("climate", "set_temperature", {
        "entity_id": "climate.heat_pump", "temperature": 19.0})]


async def test_unload_forgets_in_memory_but_keeps_the_saved_file(ctl, fake_hass, tmp_path):
    import json
    ctl._test["level"]["agency"] = "autonomous"
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ctl._test["act"].held()
    ctl.stop()
    assert ctl._test["act"].held() == {} and ctl._STATE["spell"] == ""
    saved = json.loads((tmp_path / "held.json").read_text())
    assert saved["water_heater.tank"]["normal"] == 60.0


async def test_a_yes_from_someone_who_is_not_an_admin_is_ignored(ctl, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    action = ctl._test["sent"][0]["data"]["actions"][0]["action"]
    assert await ctl.on_phone_action(fake_hass, action, "guest_user") is True
    assert await ctl.on_phone_action(fake_hass, action, None) is True
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    assert fake_hass.service_calls == []


async def test_hovering_round_the_peak_asks_only_once(ctl, fake_hass):
    house = ctl._test["house"]
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    house["w"] = 7900.0                       # just under, not 10% under
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    house["w"] = 11500.0
    await ctl.energy_tick(fake_hass, {}, now=NOW + 60)
    house["w"] = 7000.0                       # 10% under, but only 4 minutes
    await ctl.energy_tick(fake_hass, {}, now=NOW + 90)
    await ctl.energy_tick(fake_hass, {}, now=NOW + 330)
    house["w"] = 11500.0
    await ctl.energy_tick(fake_hass, {}, now=NOW + 360)
    assert len(ctl._test["sent"]) == 1


async def test_a_new_peak_after_five_minutes_well_under_is_asked_again(ctl, fake_hass):
    house = ctl._test["house"]
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    house["w"] = 7000.0
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    await ctl.energy_tick(fake_hass, {}, now=NOW + 330)
    house["w"] = 11500.0
    await ctl.energy_tick(fake_hass, {}, now=NOW + 360)
    assert len(ctl._test["sent"]) == 2


# ── step 3: spare sun on the tick ───────────────────────────────────────────

@pytest.fixture
def sun(ctl, load, monkeypatch, fake_hass):
    """Hot water on Run on spare sun, a quiet house, 2.5 kW to the grid."""
    flow = load("energy_flow")
    outlook = load("energy_outlook")
    devices = load("energy_devices")
    reading = {"grid": {"w": 2500, "state": "exporting"},
               "battery": {"w": None, "state": None, "pct": None}}

    async def _flow(hass):
        return {"configured": True, **reading}
    monkeypatch.setattr(flow, "energy_flow_status", _flow)
    bands = []

    async def _outlook(hass, hours=2):
        return {"configured": True, "bands": bands}
    monkeypatch.setattr(outlook, "energy_outlook_status", _outlook)
    settings = {}
    real_cfg = devices._cfg
    monkeypatch.setattr(devices, "_cfg", lambda key, default=None: settings.get(key, real_cfg(key, default)))
    ctl._test["house"]["w"] = 2000.0
    ctl._test["level"]["agency"] = "autonomous"
    fake_hass.states.set("sun.sun", "above_horizon")
    fake_hass.states.set("water_heater.tank", "eco", temperature=50, current_temperature=45)
    modes = {"hot_water": "sun"}
    monkeypatch.setattr(devices, "device_mode", lambda kind: modes.get(kind, "off"))
    return {"flow": reading, "bands": bands, "settings": settings, "modes": modes}


def _temps(fake_hass):
    return [c[2].get("temperature") for c in fake_hass.service_calls if c[1] == "set_temperature"]


async def test_spare_sun_starts_the_hot_water_on_the_tick(ctl, sun, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert _temps(fake_hass) == [60.0]
    assert [d["now"] for d in ctl.devices_status(fake_hass) if d["kind"] == "hot_water"] == ["sun_running"]


async def test_a_device_waiting_for_sun_says_so(ctl, sun, fake_hass):
    sun["flow"]["grid"] = {"w": 300, "state": "exporting"}
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert fake_hass.service_calls == []
    assert [d["now"] for d in ctl.devices_status(fake_hass) if d["kind"] == "hot_water"] == ["sun_waiting"]


async def test_nothing_starts_on_sun_during_a_peak(ctl, sun, fake_hass):
    ctl._test["house"]["w"] = 11500.0
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert 60.0 not in _temps(fake_hass)


async def test_the_peak_eases_a_device_running_on_sun(ctl, sun, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    fake_hass.states.set("water_heater.tank", "eco", temperature=60, current_temperature=50)
    ctl._test["house"]["w"] = 11500.0
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    assert _temps(fake_hass) == [60.0, 48.0]
    assert ctl._test["act"].held()["water_heater.tank"]["normal"] == 50.0


async def test_run_time_is_counted_and_starts_again_at_sunrise(ctl, sun, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    fake_hass.states.set("water_heater.tank", "eco", temperature=60, current_temperature=50)
    await ctl.energy_tick(fake_hass, {}, now=NOW + 600)
    assert ctl._STATE["ran"]["hot_water"] == 600
    fake_hass.states.set("sun.sun", "below_horizon")
    await ctl.energy_tick(fake_hass, {}, now=NOW + 1200)
    fake_hass.states.set("sun.sun", "above_horizon")
    await ctl.energy_tick(fake_hass, {}, now=NOW + 40000)
    assert ctl._STATE["ran"].get("hot_water", 0) == 0


async def test_the_daily_maximum_stops_a_sun_run(ctl, sun, fake_hass):
    sun["settings"]["energy_hot_water_run_max_h"] = 0.25
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    fake_hass.states.set("water_heater.tank", "eco", temperature=60, current_temperature=50)
    await ctl.energy_tick(fake_hass, {}, now=NOW + 900)
    assert _temps(fake_hass) == [60.0, 50.0]


async def test_cheap_hours_finish_the_daily_minimum_overnight(ctl, sun, fake_hass):
    from datetime import datetime, timezone
    sun["settings"].update(energy_hot_water_overnight="cheap", energy_hot_water_run_min_h=2)
    fake_hass.states.set("sun.sun", "below_horizon")
    sun["flow"]["grid"] = {"w": 600, "state": "importing"}
    start = datetime.fromtimestamp(NOW - 3600, timezone.utc).isoformat()
    end = datetime.fromtimestamp(NOW + 3600, timezone.utc).isoformat()
    sun["bands"].append({"start": start, "end": end, "price": 0.07, "label": "low"})
    sun["bands"].append({"start": end, "end": datetime.fromtimestamp(NOW + 7200, timezone.utc).isoformat(),
                         "price": 0.30, "label": "high"})
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert _temps(fake_hass) == [60.0]


async def test_tell_me_only_does_not_start_on_sun(ctl, sun, fake_hass):
    ctl._test["level"]["agency"] = "advisory"
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert fake_hass.service_calls == []


@pytest.mark.parametrize("kind, ok", [("hot_water", True), ("heat_pump", True), ("ev_charger", False)])
async def test_run_on_spare_sun_can_be_chosen_for_hot_water_and_heat_pump_only(
        ctl, fake_hass, load, monkeypatch, kind, ok):
    saved = {}
    monkeypatch.setattr(load("nova_config"), "set", lambda k, v: saved.update({k: v}))
    assert await ctl.set_device_mode(fake_hass, kind, "sun") is ok


async def test_one_price_all_day_has_no_cheap_hours(ctl, sun, fake_hass):
    from datetime import datetime, timezone
    sun["settings"].update(energy_hot_water_overnight="cheap", energy_hot_water_run_min_h=2)
    fake_hass.states.set("sun.sun", "below_horizon")
    sun["flow"]["grid"] = {"w": 600, "state": "importing"}
    start = datetime.fromtimestamp(NOW - 3600, timezone.utc).isoformat()
    end = datetime.fromtimestamp(NOW + 3600, timezone.utc).isoformat()
    sun["bands"].append({"start": start, "end": end, "price": 0.25, "label": "low"})
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert fake_hass.service_calls == []


async def test_without_a_sun_entity_the_day_restarts_at_midnight(ctl, sun, fake_hass, monkeypatch, load):
    from datetime import timezone
    monkeypatch.setattr(load("energy_outlook"), "_tz", lambda hass: timezone.utc)
    fake_hass.states.remove("sun.sun")
    ctl._STATE["ran"]["hot_water"] = 3600.0
    ctl._STATE["date"] = "2000-01-01"
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ctl._STATE["ran"].get("hot_water", 0) == 0


async def test_cheap_hours_wait_when_the_forecast_sun_can_cover_it(ctl, sun, fake_hass, load, monkeypatch):
    from datetime import datetime, timezone
    sun["settings"].update(energy_hot_water_overnight="cheap", energy_hot_water_run_min_h=2)
    fake_hass.states.set("sun.sun", "below_horizon")
    sun["flow"]["grid"] = {"w": 600, "state": "importing"}
    iso = lambda dt: datetime.fromtimestamp(NOW + dt, timezone.utc).isoformat()  # noqa: E731
    sun["bands"] += [{"start": iso(-3600), "end": iso(3600), "price": 0.07, "label": "low"},
                     {"start": iso(3600), "end": iso(7200), "price": 0.30, "label": "high"}]
    points = [{"t": iso(h * 3600), "solar_kwh": 3.0, "load_kwh": 0.5} for h in range(6, 9)]

    async def _outlook(hass, hours=2):
        return {"configured": True, "bands": sun["bands"], "points": points}
    monkeypatch.setattr(load("energy_outlook"), "energy_outlook_status", _outlook)
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert fake_hass.service_calls == []


# ── step 4: the car charger's modes on the tick ─────────────────────────────

@pytest.fixture
def car(ctl, sun, load, monkeypatch, fake_hass):
    """A charger on Sun, plugged in, paused, with 2.3 kW going to the grid."""
    devices = load("energy_devices")
    D = devices.Device
    found = devices.find_devices(fake_hass)
    found["ev_charger"] = D("ev_charger", "number.ev_current", "found", "",
                            {"switch": "switch.ev_enabled", "plugged": "binary_sensor.ev_plug",
                             "power": "sensor.ev_power", "min_a": 6.0, "max_a": 16.0})
    fake_hass.states.set("number.ev_current", "6", unit_of_measurement="A", min=6, max=16)
    fake_hass.states.set("switch.ev_enabled", "off")
    fake_hass.states.set("binary_sensor.ev_plug", "on")
    fake_hass.states.set("sensor.ev_power", "0", unit_of_measurement="W")
    sun["modes"].clear()
    sun["modes"]["ev_charger"] = "ev_sun"
    sun["flow"]["grid"] = {"w": 2300, "state": "exporting"}
    return sun


def _calls(fake_hass, domain=None):
    return [c for c in fake_hass.service_calls if domain is None or c[0] == domain]


async def test_sun_charges_the_car_from_the_spare_sun_on_the_tick(ctl, car, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ("switch", "turn_on", {"entity_id": "switch.ev_enabled"}) in fake_hass.service_calls
    assert ("number", "set_value", {"entity_id": "number.ev_current", "value": 10.0}) in fake_hass.service_calls
    assert [d["now"] for d in ctl.devices_status(fake_hass) if d["kind"] == "ev_charger"] == ["ev_charging"]


async def test_the_car_is_left_to_the_peak_during_a_peak(ctl, car, fake_hass):
    ctl._test["house"]["w"] = 11500.0
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ("switch", "turn_on", {"entity_id": "switch.ev_enabled"}) not in fake_hass.service_calls


async def test_energy_is_counted_and_up_to_pauses_the_car(ctl, car, fake_hass):
    car["settings"]["energy_ev_up_to_kwh"] = 1.0
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    fake_hass.states.set("switch.ev_enabled", "on")
    fake_hass.states.set("number.ev_current", "10")
    fake_hass.states.set("sensor.ev_power", "2300")
    await ctl.energy_tick(fake_hass, {}, now=NOW + 1800)
    assert ctl._STATE["ev_kwh"] == pytest.approx(2300 * 1800 / 3.6e6)
    fake_hass.service_calls.clear()
    await ctl.energy_tick(fake_hass, {}, now=NOW + 1800 + 30)
    assert ("switch", "turn_off", {"entity_id": "switch.ev_enabled"}) in fake_hass.service_calls


async def test_unplugging_starts_the_count_again(ctl, car, fake_hass):
    ctl._STATE["ev_kwh"] = 5.0
    ctl._STATE["ev_plugged"] = True
    fake_hass.states.set("binary_sensor.ev_plug", "off")
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ctl._STATE["ev_kwh"] == 0.0


async def test_now_charges_at_the_highest_current(ctl, car, fake_hass):
    car["modes"]["ev_charger"] = "ev_now"
    car["flow"]["grid"] = {"w": 900, "state": "importing"}
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ("number", "set_value", {"entity_id": "number.ev_current", "value": 16.0}) in fake_hass.service_calls


async def test_sun_plus_cheap_hours_charges_in_a_cheap_band(ctl, car, fake_hass):
    from datetime import datetime, timezone
    car["modes"]["ev_charger"] = "ev_cheap"
    car["settings"]["energy_ev_at_least_kwh"] = 10.0
    fake_hass.states.set("sun.sun", "below_horizon")
    car["flow"]["grid"] = {"w": 600, "state": "importing"}
    iso = lambda dt: datetime.fromtimestamp(NOW + dt, timezone.utc).isoformat()  # noqa: E731
    car["bands"] += [{"start": iso(-3600), "end": iso(3600), "price": 0.07, "label": "low"},
                     {"start": iso(3600), "end": iso(7200), "price": 0.30, "label": "high"}]
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ("number", "set_value", {"entity_id": "number.ev_current", "value": 16.0}) in fake_hass.service_calls


async def _nova_started_the_car(ctl, fake_hass):
    """Nova turns the paused charger (off, 6 A) on at 10 A on spare sun."""
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ("switch", "turn_on", {"entity_id": "switch.ev_enabled"}) in fake_hass.service_calls
    fake_hass.states.set("switch.ev_enabled", "on")
    fake_hass.states.set("number.ev_current", "10")
    fake_hass.service_calls.clear()


_PUT_BACK = [("switch", "turn_off", {"entity_id": "switch.ev_enabled"}),
             ("number", "set_value", {"entity_id": "number.ev_current", "value": 6.0})]


async def test_setting_the_car_to_off_puts_it_back_and_then_sends_nothing(ctl, car, fake_hass, load,
                                                                         monkeypatch):
    monkeypatch.setattr(load("nova_config"), "set", lambda k, v: None)
    await _nova_started_the_car(ctl, fake_hass)
    await ctl.set_device_mode(fake_hass, "ev_charger", "off")
    assert fake_hass.service_calls == _PUT_BACK
    car["modes"]["ev_charger"] = "off"
    fake_hass.states.set("switch.ev_enabled", "off")
    fake_hass.states.set("number.ev_current", "6")
    fake_hass.service_calls.clear()
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    assert fake_hass.service_calls == []


async def test_off_sends_nothing_to_a_charger_nova_never_changed(ctl, car, fake_hass, load, monkeypatch):
    monkeypatch.setattr(load("nova_config"), "set", lambda k, v: None)
    fake_hass.states.set("switch.ev_enabled", "on")
    await ctl.set_device_mode(fake_hass, "ev_charger", "off")
    assert fake_hass.service_calls == []


async def test_leaving_a_car_mode_puts_the_charger_back(ctl, car, fake_hass):
    await _nova_started_the_car(ctl, fake_hass)
    car["modes"]["ev_charger"] = "peak"
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    assert fake_hass.service_calls == _PUT_BACK


async def test_lowering_the_level_puts_the_charger_back(ctl, car, fake_hass):
    await _nova_started_the_car(ctl, fake_hass)
    await ctl.level_set(fake_hass, "advisory")
    assert fake_hass.service_calls == _PUT_BACK


async def test_how_the_charger_was_is_kept_over_a_restart(ctl, car, fake_hass):
    await _nova_started_the_car(ctl, fake_hass)
    ctl.stop()
    await ctl.async_start(fake_hass)
    car["modes"]["ev_charger"] = "peak"
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    assert fake_hass.service_calls == _PUT_BACK


async def test_a_hand_change_lets_go_of_the_car_until_it_is_unplugged(ctl, car, fake_hass, load,
                                                                     monkeypatch):
    said = []
    monkeypatch.setattr(load("energy_act"), "nova_log", lambda cat, msg: said.append(msg))
    await _nova_started_the_car(ctl, fake_hass)
    fake_hass.states.set("switch.ev_enabled", "off")          # the owner
    await ctl.energy_tick(fake_hass, {}, now=NOW + 900)
    await ctl.energy_tick(fake_hass, {}, now=NOW + 1800)
    assert fake_hass.service_calls == []
    assert sum("Car charger changed by hand: left until it is unplugged" in m for m in said) == 1
    car["modes"]["ev_charger"] = "peak"                     # the owner has it: nothing put back
    await ctl.energy_tick(fake_hass, {}, now=NOW + 1830)
    assert fake_hass.service_calls == []
    car["modes"]["ev_charger"] = "ev_sun"
    fake_hass.states.set("binary_sensor.ev_plug", "off")
    await ctl.energy_tick(fake_hass, {}, now=NOW + 1860)
    fake_hass.states.set("binary_sensor.ev_plug", "on")
    await ctl.energy_tick(fake_hass, {}, now=NOW + 2400)
    assert ("switch", "turn_on", {"entity_id": "switch.ev_enabled"}) in fake_hass.service_calls


# ── step 4: the battery on the tick ─────────────────────────────────────────

@pytest.fixture
def battery(ctl, sun, load, monkeypatch, fake_hass):
    from datetime import datetime, timezone
    outlook = load("energy_outlook")
    fake_hass.states.set("select.house_battery_mode", "Self-consumption",
                         options=["Self-consumption", "Force charge", "Backup"])
    sun["modes"].clear()
    sun["settings"].update(energy_battery_mode="outlook",
                           energy_battery_select_entity="select.house_battery_mode",
                           energy_battery_option_normal="Self-consumption",
                           energy_battery_option_charge="Force charge",
                           energy_battery_option_hold="Backup")
    advice = []

    async def _outlook(hass, hours=2):
        return {"configured": True, "bands": [], "advice": advice}
    monkeypatch.setattr(outlook, "energy_outlook_status", _outlook)
    sun["advice"] = advice
    sun["hold_until"] = datetime.fromtimestamp(NOW + 7200, timezone.utc).isoformat()
    return sun


async def test_the_battery_holds_when_the_outlook_says_so(ctl, battery, fake_hass):
    battery["advice"].append({"kind": "battery_hold", "when": battery["hold_until"], "kwh": 3.0})
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert _calls(fake_hass, "select") == [("select", "select_option", {
        "entity_id": "select.house_battery_mode", "option": "Backup"})]
    assert ctl.battery_status(fake_hass)["now"] == "hold"


async def test_setting_the_battery_off_puts_it_back(ctl, battery, fake_hass):
    battery["advice"].append({"kind": "battery_hold", "when": battery["hold_until"], "kwh": 3.0})
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    fake_hass.states.set("select.house_battery_mode", "Backup",
                         options=["Self-consumption", "Force charge", "Backup"])
    battery["settings"]["energy_battery_mode"] = "off"
    fake_hass.service_calls.clear()
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    assert _calls(fake_hass, "select") == [("select", "select_option", {
        "entity_id": "select.house_battery_mode", "option": "Self-consumption"})]


async def test_the_battery_does_not_charge_from_the_grid_during_a_peak(ctl, battery, fake_hass):
    from datetime import datetime, timezone
    battery["advice"].append({"kind": "cheap_topup",
                              "when": datetime.fromtimestamp(NOW - 60, timezone.utc).isoformat(),
                              "until": battery["hold_until"], "kwh": 5.0})
    ctl._test["house"]["w"] = 11500.0
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert _calls(fake_hass, "select") == []


async def test_the_battery_does_not_hold_its_charge_during_a_peak(ctl, battery, fake_hass):
    battery["advice"].append({"kind": "battery_hold", "when": battery["hold_until"], "kwh": 3.0})
    ctl._test["house"]["w"] = 11500.0
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert _calls(fake_hass, "select") == []


async def test_a_battery_off_by_default_is_never_touched(ctl, battery, fake_hass):
    battery["settings"]["energy_battery_mode"] = "off"
    battery["advice"].append({"kind": "battery_hold", "when": battery["hold_until"], "kwh": 3.0})
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert _calls(fake_hass, "select") == []


async def test_the_count_rolls_over_at_the_charge_by_time(ctl, car, fake_hass, load, monkeypatch):
    from datetime import timezone
    monkeypatch.setattr(load("energy_outlook"), "_tz", lambda hass: timezone.utc)
    car["settings"]["energy_ev_charge_by"] = "14:00"     # NOW is 13:53 UTC
    fake_hass.states.remove("binary_sensor.ev_plug")
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    ctl._STATE["ev_kwh"] = 5.0
    await ctl.energy_tick(fake_hass, {}, now=NOW + 300)
    assert ctl._STATE["ev_kwh"] == 5.0
    await ctl.energy_tick(fake_hass, {}, now=NOW + 900)
    assert ctl._STATE["ev_kwh"] == 0.0


async def test_the_count_is_kept_over_a_restart(ctl, car, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    fake_hass.states.set("sensor.ev_power", "2300")
    await ctl.energy_tick(fake_hass, {}, now=NOW + 1800)
    got = ctl._STATE["ev_kwh"]
    assert got > 1.0
    ctl.stop()
    await ctl.async_start(fake_hass)
    assert ctl._STATE["ev_kwh"] == pytest.approx(got)


async def test_a_paused_three_phase_charger_uses_its_measured_draw_per_amp(ctl, car, fake_hass):
    ctl._STATE["ev_wpa"] = 690.0
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ("switch", "turn_on", {"entity_id": "switch.ev_enabled"}) not in fake_hass.service_calls


async def test_the_battery_covering_the_car_lowers_it(ctl, car, fake_hass):
    fake_hass.states.set("switch.ev_enabled", "on")
    fake_hass.states.set("number.ev_current", "10")
    fake_hass.states.set("sensor.ev_power", "2300")
    car["flow"]["grid"] = {"w": 0, "state": "idle"}
    car["flow"]["battery"] = {"w": 2300, "state": "discharging", "pct": 70}
    car["settings"]["energy_ev_battery_help"] = False
    ctl._STATE["ev_ts"] = NOW - 900
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert ("switch", "turn_off", {"entity_id": "switch.ev_enabled"}) in fake_hass.service_calls


async def test_a_charger_power_sensor_in_kw_is_read_as_watts(ctl, car, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    fake_hass.states.set("sensor.ev_power", "2.3", unit_of_measurement="kW")
    await ctl.energy_tick(fake_hass, {}, now=NOW + 1800)
    assert ctl._STATE["ev_kwh"] == pytest.approx(1.15)


def test_a_device_power_reading_in_kw_is_read_as_watts(ctl, fake_hass):
    fake_hass.states.set("sensor.tank_power", "3", unit_of_measurement="kW")
    assert ctl._power_w(fake_hass, "sensor.tank_power") == 3000.0
    fake_hass.states.set("sensor.tank_power", "450", unit_of_measurement="W")
    assert ctl._power_w(fake_hass, "sensor.tank_power") == 450.0
    assert ctl._power_w(fake_hass, "") is None


async def test_time_outside_a_car_mode_is_not_counted(ctl, car, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    car["modes"]["ev_charger"] = "peak"
    fake_hass.states.set("sensor.ev_power", "7000")
    await ctl.energy_tick(fake_hass, {}, now=NOW + 30)
    car["modes"]["ev_charger"] = "ev_sun"
    await ctl.energy_tick(fake_hass, {}, now=NOW + 2 * 86400)
    assert ctl._STATE["ev_kwh"] < 1.0


async def test_spare_sun_a_load_starts_on_is_not_given_to_the_car_too(ctl, car, fake_hass):
    car["modes"]["hot_water"] = "sun"
    await ctl.energy_tick(fake_hass, {}, now=NOW)
    assert any(c[0] in ("water_heater", "switch") and c[2].get("entity_id") != "switch.ev_enabled"
               for c in fake_hass.service_calls), fake_hass.service_calls
    assert ("switch", "turn_on", {"entity_id": "switch.ev_enabled"}) not in fake_hass.service_calls


async def test_a_charger_slow_to_show_nova_s_change_is_not_a_hand_change(ctl, car, fake_hass):
    await ctl.energy_tick(fake_hass, {}, now=NOW)            # Nova turns it on; the state still says off
    fake_hass.service_calls.clear()
    await ctl.energy_tick(fake_hass, {}, now=NOW + 60)
    assert ctl._STATE["ev_let_go"] is False
