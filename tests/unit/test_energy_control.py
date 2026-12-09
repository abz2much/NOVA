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
    assert ctl.on_phone_action(action) is True
    assert ctl.on_phone_action("SOMETHING_ELSE") is False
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
