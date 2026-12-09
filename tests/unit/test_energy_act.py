"""The one place Nova changes an energy device (energy_act.py).

Tell me only sends nothing and says what it would do, once. Do it sends
through the safety gate. Every eased device is saved first and put back
after a restart if it still shows Nova's setting. A device changed by hand
is let go. Three failed tries stop and say so once.
"""
import json

import pytest

D = None  # energy_devices.Device, set by the fixture


REAL_GATE: dict = {}


@pytest.fixture
def act(load, monkeypatch, tmp_path, fake_hass):
    global D
    mod = load("energy_act")
    D = load("energy_devices").Device
    lines = []
    monkeypatch.setattr(mod, "nova_log", lambda cat, msg: lines.append(msg))
    monkeypatch.setattr(mod, "_store_path", lambda hass: str(tmp_path / "energy_held.json"))
    mod._reset()
    policy = load("policy")
    REAL_GATE["authorize_now"] = policy.authorize_now
    asked = []

    def _authorize_now(hass, req, live=True):
        asked.append(req)
        return policy.AuthorityDecision(True, "not_required", "", "low", req.source)
    monkeypatch.setattr(policy, "authorize_now", _authorize_now)
    mod._test = {"lines": lines, "asked": asked, "policy": policy, "file": tmp_path / "energy_held.json"}
    fake_hass.states.set("number.garage_charger_current", "16", unit_of_measurement="A", min=6, max=32)
    fake_hass.states.set("switch.garage_charger_enabled", "on")
    fake_hass.states.set("water_heater.tank", "eco", temperature=60, current_temperature=55)
    fake_hass.states.set("climate.heat_pump", "heat", temperature=21)
    return mod


def _devices():
    return {
        "ev_charger": D("ev_charger", "number.garage_charger_current", "found", "",
                        {"switch": "switch.garage_charger_enabled", "plugged": "", "power": "",
                         "min_a": 6, "max_a": 32}),
        "hot_water": D("hot_water", "water_heater.tank", "found", ""),
        "heat_pump": D("heat_pump", "climate.heat_pump", "found", ""),
    }


def _want(load, kind, action, value, eid=None):
    W = load("energy_decide").Want
    eid = eid or _devices()[kind].entity_id
    return W(kind, eid, action, value, "over your 8.0 kW peak")


async def test_tell_me_only_sends_nothing_and_says_would(act, load, fake_hass):
    lines = await act.apply(fake_hass, [_want(load, "ev_charger", "set_current", 10.0)],
                            "advisory", _devices())
    assert fake_hass.service_calls == []
    assert len(lines) == 1 and lines[0].startswith("Would ") and "10 A" in lines[0]
    assert act.held() == {}


async def test_the_same_would_is_said_once(act, load, fake_hass):
    want = [_want(load, "hot_water", "pause", 0.0)]
    first = await act.apply(fake_hass, want, "advisory", _devices())
    again = await act.apply(fake_hass, want, "advisory", _devices())
    assert len(first) == 1 and again == []


async def test_do_it_sends_through_the_safety_gate(act, load, fake_hass):
    await act.apply(fake_hass, [_want(load, "ev_charger", "set_current", 10.0)],
                    "autonomous", _devices())
    (req,) = act._test["asked"]
    assert req.source == act._test["policy"].SOURCE_AUTOMATIC
    assert (req.domain, req.service, req.entity_id) == ("number", "set_value",
                                                        "number.garage_charger_current")
    assert fake_hass.service_calls == [("number", "set_value", {
        "entity_id": "number.garage_charger_current", "value": 10.0})]
    assert act.held()["number.garage_charger_current"]["normal"] == 16.0


async def test_each_kind_is_eased_with_its_own_service(act, load, fake_hass):
    await act.apply(fake_hass, [_want(load, "ev_charger", "pause", 0.0),
                                _want(load, "hot_water", "pause", 0.0),
                                _want(load, "heat_pump", "set_setpoint", 19.0)],
                    "autonomous", _devices(), hot_water_min_c=48.0)
    assert fake_hass.service_calls == [
        ("switch", "turn_off", {"entity_id": "switch.garage_charger_enabled"}),
        ("water_heater", "set_temperature", {"entity_id": "water_heater.tank", "temperature": 48.0}),
        ("climate", "set_temperature", {"entity_id": "climate.heat_pump", "temperature": 19.0}),
    ]


async def test_a_refused_call_sends_nothing(act, load, fake_hass, monkeypatch):
    policy = act._test["policy"]
    monkeypatch.setattr(policy, "authorize_now", lambda hass, req, live=True:
                        policy.AuthorityDecision(False, "denied", "no", "high", req.source))
    lines = await act.apply(fake_hass, [_want(load, "heat_pump", "set_setpoint", 19.0)],
                            "autonomous", _devices())
    assert fake_hass.service_calls == [] and act.held() == {}
    assert any("not allowed" in line.lower() for line in lines)


async def test_ask_first_sends_only_after_a_yes(act, load, fake_hass):
    want = [_want(load, "hot_water", "pause", 0.0)]
    await act.apply(fake_hass, want, "opt_in", _devices(), spell_id="s1")
    assert fake_hass.service_calls == []
    act.approve("s1")
    await act.apply(fake_hass, want, "opt_in", _devices(), spell_id="s1")
    assert len(fake_hass.service_calls) == 1


async def test_three_failed_tries_stop_and_say_so_once(act, load, fake_hass):
    want = [_want(load, "heat_pump", "set_setpoint", 19.0)]
    for _ in range(6):
        await act.apply(fake_hass, want, "autonomous", _devices())
        act.check(fake_hass, now=act._now() + 120)   # the setpoint never moved
    sends = [c for c in fake_hass.service_calls if c[1] == "set_temperature"]
    assert len(sends) == 3
    gave_up = [line for line in act._test["lines"] if "did not respond" in line]
    assert len(gave_up) == 1


async def test_a_hand_change_lets_go(act, load, fake_hass):
    await act.apply(fake_hass, [_want(load, "heat_pump", "set_setpoint", 19.0)],
                    "autonomous", _devices())
    fake_hass.states.set("climate.heat_pump", "heat", temperature=19)
    act.check(fake_hass, now=act._now() + 60)                 # Nova's change took
    fake_hass.states.set("climate.heat_pump", "heat", temperature=23)
    act.check(fake_hass, now=act._now() + 120)                # then someone turned it up
    assert act.held() == {} and act.let_go("climate.heat_pump")
    await act.apply(fake_hass, [_want(load, "heat_pump", "set_setpoint", 21.0)],
                    "autonomous", _devices())
    assert len([c for c in fake_hass.service_calls if c[0] == "climate"]) == 1


async def test_an_unavailable_device_is_not_commanded(act, load, fake_hass):
    fake_hass.states.set("water_heater.tank", "unavailable")
    await act.apply(fake_hass, [_want(load, "hot_water", "pause", 0.0)],
                    "autonomous", _devices())
    assert fake_hass.service_calls == [] and act.held() == {}


async def test_eased_devices_are_saved_and_put_back_after_a_restart(act, load, fake_hass):
    await act.apply(fake_hass, [_want(load, "heat_pump", "set_setpoint", 19.0)],
                    "autonomous", _devices())
    saved = json.loads(act._test["file"].read_text())
    assert saved["climate.heat_pump"]["normal"] == 21.0
    fake_hass.states.set("climate.heat_pump", "heat", temperature=19)
    act._reset()                                   # Home Assistant restarted
    fake_hass.service_calls.clear()
    await act.load_and_restore(fake_hass, pause_s=0)
    assert fake_hass.service_calls == [("climate", "set_temperature", {
        "entity_id": "climate.heat_pump", "temperature": 21.0})]


async def test_the_saved_file_is_empty_once_everything_is_put_back(act, load, fake_hass):
    await act.apply(fake_hass, [_want(load, "heat_pump", "set_setpoint", 19.0)],
                    "autonomous", _devices())
    await act.apply(fake_hass, [_want(load, "heat_pump", "restore", 21.0)],
                    "autonomous", _devices())
    assert json.loads(act._test["file"].read_text()) == {} and act.held() == {}


async def test_after_a_restart_a_device_changed_by_hand_is_left_alone(act, load, fake_hass):
    await act.apply(fake_hass, [_want(load, "heat_pump", "set_setpoint", 19.0)],
                    "autonomous", _devices())
    fake_hass.states.set("climate.heat_pump", "heat", temperature=22)   # owner changed it
    act._reset()
    fake_hass.service_calls.clear()
    await act.load_and_restore(fake_hass, pause_s=0)
    assert fake_hass.service_calls == []
    assert json.loads(act._test["file"].read_text()) == {}


async def test_a_device_not_back_yet_is_tried_again_then_given_up_after_20(act, load, fake_hass):
    await act.apply(fake_hass, [_want(load, "heat_pump", "set_setpoint", 19.0)],
                    "autonomous", _devices())
    fake_hass.states.remove("climate.heat_pump")                       # not loaded yet
    act._reset()
    fake_hass.service_calls.clear()
    passes = []
    await act.load_and_restore(fake_hass, pause_s=0, on_pass=passes.append)
    assert len(passes) == 20 and fake_hass.service_calls == []
    assert json.loads(act._test["file"].read_text()) == {}
    assert any("gave up" in line for line in act._test["lines"])


async def test_restore_all_puts_everything_back(act, load, fake_hass):
    await act.apply(fake_hass, [_want(load, "heat_pump", "set_setpoint", 19.0),
                                _want(load, "ev_charger", "set_current", 10.0)],
                    "autonomous", _devices())
    fake_hass.service_calls.clear()
    await act.restore_all(fake_hass, "level lowered")
    assert sorted(c[0] for c in fake_hass.service_calls) == ["climate", "number"]
    assert act.held() == {}


async def test_a_change_that_did_not_show_is_sent_again(act, load, fake_hass):
    await act.apply(fake_hass, [_want(load, "heat_pump", "set_setpoint", 19.0)],
                    "autonomous", _devices())
    await act.resend(fake_hass)
    assert len(fake_hass.service_calls) == 1            # not checked yet
    act.check(fake_hass, now=act._now() + 120)          # the setpoint never moved
    await act.resend(fake_hass)
    await act.resend(fake_hass)
    assert len(fake_hass.service_calls) == 2


@pytest.mark.parametrize("domain, service, entity_id", [
    ("number", "set_value", "number.garage_charger_current"),
    ("switch", "turn_off", "switch.ev_charger_enabled"),
    ("water_heater", "set_temperature", "water_heater.tank"),
    ("climate", "set_temperature", "climate.heat_pump"),
    ("switch", "turn_on", "switch.immersion"),        # spare sun: start
    ("switch", "turn_off", "switch.immersion"),       # spare sun: stop
    ("switch", "turn_on", "switch.ev_charger_enabled"),  # put a paused charger back
])
def test_the_real_safety_gate_allows_each_energy_command(load, fake_hass, domain, service, entity_id):
    policy = load("policy")
    decision = policy.authorize_now(fake_hass, policy.AuthorityRequest(
        domain=domain, service=service, entity_id=entity_id,
        source=policy.SOURCE_AUTOMATIC, label="ease the peak"))
    assert decision.allowed is True, decision


@pytest.mark.parametrize("entity_id", ["switch.alarm_siren_power", "switch.garage_charger_enabled"])
def test_the_real_safety_gate_refuses_a_switch_named_like_security(load, fake_hass, entity_id):
    """A charger switch named after the garage is refused too: the gate
    fails closed on the name. The charger can still be turned down."""
    policy = load("policy")
    decision = policy.authorize_now(fake_hass, policy.AuthorityRequest(
        domain="switch", service="turn_off", entity_id=entity_id,
        source=policy.SOURCE_AUTOMATIC, label="ease the peak"))
    assert decision.allowed is False


async def test_a_tank_already_at_or_below_its_floor_is_not_paused(act, load, fake_hass):
    fake_hass.states.set("water_heater.tank", "eco", temperature=45, current_temperature=50)
    await act.apply(fake_hass, [_want(load, "hot_water", "pause", 0.0)],
                    "autonomous", _devices(), hot_water_min_c=48.0)
    assert fake_hass.service_calls == [] and act.held() == {}


async def test_the_would_line_is_said_once_even_as_the_amps_change(act, load, fake_hass):
    first = await act.apply(fake_hass, [_want(load, "ev_charger", "set_current", 10.0)],
                            "advisory", _devices())
    again = await act.apply(fake_hass, [_want(load, "ev_charger", "set_current", 9.0)],
                            "advisory", _devices())
    assert len(first) == 1 and again == []


# ── step 3: spare sun ───────────────────────────────────────────────────────

def _sun(load, kind, action, eid=None):
    W = load("energy_decide").Want
    return W(kind, eid or _devices()[kind].entity_id, action, None, "2.5 kW solar export")


async def test_hot_water_starts_on_spare_sun_at_its_sun_target(act, load, fake_hass):
    lines = await act.apply(fake_hass, [_sun(load, "hot_water", "sun_start")], "autonomous",
                            _devices(), hot_water_sun_c=65.0)
    assert fake_hass.service_calls == [("water_heater", "set_temperature", {
        "entity_id": "water_heater.tank", "temperature": 65.0})]
    rec = act.held()["water_heater.tank"]
    assert rec["why"] == "sun" and rec["normal"] == 60.0
    assert lines and "solar" in lines[0]


async def test_a_switch_for_hot_water_is_turned_on(act, load, fake_hass):
    fake_hass.states.set("switch.immersion", "off")
    await act.apply(fake_hass, [_sun(load, "hot_water", "sun_start", "switch.immersion")],
                    "autonomous", _devices())
    assert fake_hass.service_calls == [("switch", "turn_on", {"entity_id": "switch.immersion"})]


async def test_the_heat_pump_is_raised_by_its_step_up_to_its_ceiling(act, load, fake_hass):
    fake_hass.states.set("climate.heat_pump", "heat", temperature=22)
    await act.apply(fake_hass, [_sun(load, "heat_pump", "sun_start")], "autonomous", _devices(),
                    heat_pump_step_c=2.0, heat_pump_sun_max_c=23.0)
    assert fake_hass.service_calls == [("climate", "set_temperature", {
        "entity_id": "climate.heat_pump", "temperature": 23.0})]


async def test_a_heat_pump_at_its_ceiling_is_not_raised(act, load, fake_hass):
    fake_hass.states.set("climate.heat_pump", "heat", temperature=23)
    await act.apply(fake_hass, [_sun(load, "heat_pump", "sun_start")], "autonomous", _devices(),
                    heat_pump_sun_max_c=23.0)
    assert fake_hass.service_calls == []


async def test_stopping_puts_it_back(act, load, fake_hass):
    fake_hass.states.set("water_heater.tank", "eco", temperature=50, current_temperature=45)
    await act.apply(fake_hass, [_sun(load, "hot_water", "sun_start")], "autonomous", _devices())
    fake_hass.service_calls.clear()
    await act.apply(fake_hass, [_sun(load, "hot_water", "sun_stop")], "autonomous", _devices())
    assert fake_hass.service_calls == [("water_heater", "set_temperature", {
        "entity_id": "water_heater.tank", "temperature": 50.0})]
    assert act.held() == {}


async def test_ask_first_runs_on_sun_without_a_yes(act, load, fake_hass):
    fake_hass.states.set("water_heater.tank", "eco", temperature=50, current_temperature=45)
    await act.apply(fake_hass, [_sun(load, "hot_water", "sun_start")], "opt_in", _devices(),
                    spell_id="")
    assert len(fake_hass.service_calls) == 1


async def test_tell_me_only_says_it_would_start_once(act, load, fake_hass):
    first = await act.apply(fake_hass, [_sun(load, "hot_water", "sun_start")], "advisory", _devices())
    again = await act.apply(fake_hass, [_sun(load, "hot_water", "sun_start")], "advisory", _devices())
    assert fake_hass.service_calls == [] and again == []
    assert first[0].startswith("Would start the hot water on solar")
    act.new_day()
    assert await act.apply(fake_hass, [_sun(load, "hot_water", "sun_start")], "advisory", _devices())


async def test_the_peak_pauses_a_sun_run_and_puts_back_the_owners_setting(act, load, fake_hass):
    fake_hass.states.set("water_heater.tank", "eco", temperature=50, current_temperature=45)
    await act.apply(fake_hass, [_sun(load, "hot_water", "sun_start")], "autonomous", _devices())
    assert act.held()["water_heater.tank"]["why"] == "sun"
    fake_hass.states.set("water_heater.tank", "eco", temperature=60, current_temperature=55)
    await act.apply(fake_hass, [_want(load, "hot_water", "pause", 0.0)], "autonomous", _devices(),
                    hot_water_min_c=48.0)
    rec = act.held()["water_heater.tank"]
    assert rec["normal"] == 50.0 and rec.get("why") != "sun"
    fake_hass.service_calls.clear()
    await act.apply(fake_hass, [_sun(load, "hot_water", "sun_stop")], "autonomous", _devices())
    assert fake_hass.service_calls == []           # the peak holds it now, not the sun


async def test_a_hand_change_to_a_sun_run_is_let_go_until_the_next_day(act, load, fake_hass):
    fake_hass.states.set("water_heater.tank", "eco", temperature=50, current_temperature=45)
    start = [_sun(load, "hot_water", "sun_start")]
    await act.apply(fake_hass, start, "autonomous", _devices())
    fake_hass.states.set("water_heater.tank", "eco", temperature=60, current_temperature=45)
    act.check(fake_hass)
    fake_hass.states.set("water_heater.tank", "eco", temperature=55, current_temperature=45)
    act.check(fake_hass)
    act.end_spell()                    # a peak ending does not end it
    fake_hass.service_calls.clear()
    await act.apply(fake_hass, start, "autonomous", _devices())
    assert fake_hass.service_calls == []
    act.new_day()
    await act.apply(fake_hass, start, "autonomous", _devices())
    assert len(fake_hass.service_calls) == 1


async def test_a_sun_run_is_put_back_after_a_restart(act, load, fake_hass):
    fake_hass.states.set("water_heater.tank", "eco", temperature=50, current_temperature=45)
    await act.apply(fake_hass, [_sun(load, "hot_water", "sun_start")], "autonomous", _devices())
    assert json.loads(act._test["file"].read_text())["water_heater.tank"]["why"] == "sun"
    fake_hass.states.set("water_heater.tank", "eco", temperature=60, current_temperature=50)
    act._reset()                                   # Home Assistant restarted
    fake_hass.service_calls.clear()
    await act.load_and_restore(fake_hass, pause_s=0)
    assert fake_hass.service_calls == [("water_heater", "set_temperature", {
        "entity_id": "water_heater.tank", "temperature": 50.0})]
    assert act.held() == {}


# ── step 4: the car charger's modes ─────────────────────────────────────────

def _ev(load, amps, reason="2.3 kW of solar"):
    return load("energy_ev").EvWant(amps, reason)


async def test_the_car_is_set_to_the_wanted_current_and_said_once(act, load, fake_hass):
    fake_hass.states.set("switch.garage_charger_enabled", "off")
    lines = await act.set_charger(fake_hass, _devices()["ev_charger"], _ev(load, 10.0), "autonomous")
    assert fake_hass.service_calls == [
        ("switch", "turn_on", {"entity_id": "switch.garage_charger_enabled"}),
        ("number", "set_value", {"entity_id": "number.garage_charger_current", "value": 10.0})]
    assert len(lines) == 1 and "10 A" in lines[0] and "solar" in lines[0]
    fake_hass.states.set("switch.garage_charger_enabled", "on")
    fake_hass.states.set("number.garage_charger_current", "10")
    fake_hass.service_calls.clear()
    again = await act.set_charger(fake_hass, _devices()["ev_charger"], _ev(load, 12.0), "autonomous")
    assert fake_hass.service_calls == [
        ("number", "set_value", {"entity_id": "number.garage_charger_current", "value": 12.0})]
    assert again == []


async def test_a_change_under_one_amp_is_not_sent(act, load, fake_hass):
    fake_hass.states.set("number.garage_charger_current", "10")
    await act.set_charger(fake_hass, _devices()["ev_charger"], _ev(load, 10.4), "autonomous")
    assert fake_hass.service_calls == []


async def test_pausing_the_car_turns_its_switch_off(act, load, fake_hass):
    lines = await act.set_charger(fake_hass, _devices()["ev_charger"], _ev(load, 0.0, "waiting"),
                                  "autonomous")
    assert fake_hass.service_calls == [
        ("switch", "turn_off", {"entity_id": "switch.garage_charger_enabled"})]
    assert lines and lines[0].startswith("Paused the car charger")


async def test_a_charger_without_a_switch_is_set_to_its_lowest_and_says_why(act, load, fake_hass):
    dev = D("ev_charger", "number.garage_charger_current", "found", "",
            {"switch": "", "plugged": "", "power": "", "min_a": 6, "max_a": 32})
    lines = await act.set_charger(fake_hass, dev, _ev(load, 0.0), "autonomous")
    assert fake_hass.service_calls == [
        ("number", "set_value", {"entity_id": "number.garage_charger_current", "value": 6.0})]
    assert "no on/off switch" in lines[0]


async def test_tell_me_only_says_what_it_would_do_with_the_car(act, load, fake_hass):
    first = await act.set_charger(fake_hass, _devices()["ev_charger"], _ev(load, 10.0), "advisory")
    again = await act.set_charger(fake_hass, _devices()["ev_charger"], _ev(load, 11.0), "advisory")
    assert fake_hass.service_calls == [] and again == []
    assert first[0].startswith("Would charge the car at 10 A")


async def test_a_car_eased_at_the_peak_is_left_to_the_peak(act, load, fake_hass):
    await act.apply(fake_hass, [_want(load, "ev_charger", "set_current", 10.0)], "autonomous", _devices())
    fake_hass.service_calls.clear()
    await act.set_charger(fake_hass, _devices()["ev_charger"], _ev(load, 16.0), "autonomous")
    assert fake_hass.service_calls == []


# ── step 4: the battery ─────────────────────────────────────────────────────

OPTS = {"normal": "Self-consumption", "charge": "Force charge", "hold": "Backup"}


def _battery(fake_hass, state="Self-consumption"):
    fake_hass.states.set("select.house_battery_mode", state,
                         options=["Self-consumption", "Force charge", "Backup", "Off"])


async def test_the_battery_is_set_to_charge_and_put_back_to_its_own_mode(act, fake_hass):
    _battery(fake_hass, "Off")
    lines = await act.set_battery(fake_hass, "select.house_battery_mode", "charge", OPTS,
                                  "the cheap window until 06:00", "autonomous")
    assert fake_hass.service_calls == [("select", "select_option", {
        "entity_id": "select.house_battery_mode", "option": "Force charge"})]
    assert act.held()["select.house_battery_mode"]["why"] == "battery" and lines
    fake_hass.service_calls.clear()
    await act.set_battery(fake_hass, "select.house_battery_mode", "normal", OPTS, "over", "autonomous")
    assert fake_hass.service_calls == [("select", "select_option", {
        "entity_id": "select.house_battery_mode", "option": "Off"})]
    assert act.held() == {}


async def test_the_battery_moves_from_charge_to_hold_and_keeps_its_own_mode(act, fake_hass):
    _battery(fake_hass)
    await act.set_battery(fake_hass, "select.house_battery_mode", "charge", OPTS, "cheap", "autonomous")
    _battery(fake_hass, "Force charge")
    await act.set_battery(fake_hass, "select.house_battery_mode", "hold", OPTS, "dear later", "autonomous")
    rec = act.held()["select.house_battery_mode"]
    assert rec["call"][2]["option"] == "Backup" and rec["restore"][2]["option"] == "Self-consumption"


async def test_an_option_the_battery_does_not_have_is_said_once_and_not_sent(act, fake_hass):
    _battery(fake_hass)
    bad = dict(OPTS, charge="Grid charge")
    first = await act.set_battery(fake_hass, "select.house_battery_mode", "charge", bad, "cheap", "autonomous")
    again = await act.set_battery(fake_hass, "select.house_battery_mode", "charge", bad, "cheap", "autonomous")
    assert fake_hass.service_calls == [] and len(first) == 1 and again == []
    assert "Grid charge" in first[0]


async def test_tell_me_only_says_what_it_would_do_with_the_battery(act, fake_hass):
    _battery(fake_hass)
    lines = await act.set_battery(fake_hass, "select.house_battery_mode", "hold", OPTS,
                                  "power costs more from 17:00", "advisory")
    assert fake_hass.service_calls == [] and lines[0].startswith("Would set the battery to Backup")


async def test_a_battery_set_by_hand_is_let_go_until_the_next_day(act, fake_hass):
    _battery(fake_hass)
    await act.set_battery(fake_hass, "select.house_battery_mode", "charge", OPTS, "cheap", "autonomous")
    _battery(fake_hass, "Force charge")
    act.check(fake_hass)
    _battery(fake_hass, "Off")
    act.check(fake_hass)
    fake_hass.service_calls.clear()
    await act.set_battery(fake_hass, "select.house_battery_mode", "charge", OPTS, "cheap", "autonomous")
    assert fake_hass.service_calls == []
    act.new_day()
    await act.set_battery(fake_hass, "select.house_battery_mode", "charge", OPTS, "cheap", "autonomous")
    assert len(fake_hass.service_calls) == 1


def test_the_real_safety_gate_allows_setting_the_battery_mode(load, fake_hass):
    policy = load("policy")
    decision = policy.authorize_now(fake_hass, policy.AuthorityRequest(
        domain="select", service="select_option", entity_id="select.house_battery_mode",
        source=policy.SOURCE_AUTOMATIC, label="battery"))
    assert decision.allowed is True, decision


async def test_what_it_would_do_with_the_battery_is_said_again_the_next_day(act, fake_hass):
    _battery(fake_hass)
    args = ("select.house_battery_mode", "hold", OPTS, "dear later", "advisory")
    assert await act.set_battery(fake_hass, *args)
    assert await act.set_battery(fake_hass, *args) == []
    act.new_day()
    assert await act.set_battery(fake_hass, *args)


async def test_a_pause_the_gate_refuses_is_not_said_as_paused(act, load, monkeypatch, fake_hass):
    """The real gate refuses turning off a garage-named switch: the charger
    is turned down to its lowest instead, and Activity says so once."""
    monkeypatch.setattr(load("policy"), "authorize_now", REAL_GATE["authorize_now"])
    act._EV["last"] = "ev_charge"
    lines = await act.set_charger(fake_hass, _devices()["ev_charger"], _ev(load, 0.0, "no spare sun"),
                                  "autonomous")
    assert ("number", "set_value", {"entity_id": "number.garage_charger_current", "value": 6.0}) \
        in fake_hass.service_calls
    assert len(lines) == 1 and not lines[0].startswith("Paused") and "could not pause" in lines[0]
    fake_hass.states.set("number.garage_charger_current", "6")
    again = await act.set_charger(fake_hass, _devices()["ev_charger"], _ev(load, 0.0, "no spare sun"),
                                  "autonomous")
    assert again == []


async def test_a_start_that_fails_is_not_said_as_charging(act, load, monkeypatch, fake_hass):
    policy = load("policy")
    monkeypatch.setattr(policy, "authorize_now", lambda hass, req, live=True:
                        policy.AuthorityDecision(False, "refused", "", "high", req.source))
    fake_hass.states.set("switch.garage_charger_enabled", "off")
    lines = await act.set_charger(fake_hass, _devices()["ev_charger"], _ev(load, 10.0), "autonomous")
    assert lines == [] and act._EV["last"] is None


async def test_a_put_back_charger_says_restored(act, load, fake_hass):
    lines = []
    act._EV["before"] = {"switch": "off", "amps": 6.0}
    fake_hass.states.set("switch.garage_charger_enabled", "on")
    lines = await act.charger_put_back(fake_hass, _devices()["ev_charger"], "mode changed")
    assert lines == ["Car charger restored: mode changed."]
