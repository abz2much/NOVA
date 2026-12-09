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
