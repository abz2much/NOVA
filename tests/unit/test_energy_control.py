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
