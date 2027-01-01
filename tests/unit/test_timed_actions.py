"""A device action at a set time: saved exactly, checked again when due, done
once, put back after "for an hour", and never lost without saying so."""
import asyncio
import json
import sqlite3
import sys
import types
from datetime import datetime, timedelta, timezone

import pytest

from fakes import FakeHass

NOW = datetime(2027, 1, 1, 18, 0, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)


class Home(FakeHass):
    """Services change the state, as real devices do, and keep who asked."""

    def __init__(self):
        super().__init__()
        self.contexts, self.broken, self.seen_waiting = [], set(), []
        self.on_call = None
        self.states.set("light.lamp", "off", friendly_name="Lamp")
        self.states.set("switch.fan_heater", "on", friendly_name="Fan Heater")
        self.states.set("climate.hall", "heat", friendly_name="Hall", temperature=19)
        home = self

        class Services:
            async def async_call(self, domain, service, data, blocking=False, context=None):
                entity_id = data["entity_id"]
                if home.on_call:
                    home.on_call()
                if entity_id in home.broken:
                    raise RuntimeError("no answer")
                home.contexts.append(context)
                extra = {k: v for k, v in data.items() if k != "entity_id"}
                home.service_calls.append((entity_id, service, extra))
                old = home.states.get(entity_id)
                attrs = dict(old.attributes)
                state = {"turn_on": "on", "turn_off": "off"}.get(service, old.state)
                if "temperature" in extra:
                    attrs["temperature"] = extra["temperature"]
                if "brightness_pct" in extra:
                    attrs["brightness"] = round(extra["brightness_pct"] * 2.55)
                if "brightness" in extra:
                    attrs["brightness"] = extra["brightness"]
                home.states.set(entity_id, state, **attrs)
        self._services = Services()


@pytest.fixture
def ta(load, tmp_path, monkeypatch):
    """timed_actions with its own clock, database, timer and account."""
    mod = load("timed_actions")
    mod.clock = NOW.timestamp()
    mod.timers, mod.told, mod.user = [], [], types.SimpleNamespace(is_active=True)
    mod.may, mod.policy_allows, mod.hidden = True, True, set()
    monkeypatch.setattr(mod, "_now", lambda: mod.clock)
    monkeypatch.setattr(mod, "_db_path", lambda: str(tmp_path / "reminders.db"))
    monkeypatch.setattr(mod, "_call_later", lambda hass, delay, action:
                        mod.timers.append([delay, action]) or (lambda: mod.timers.clear()))
    monkeypatch.setattr(mod, "_at_started", lambda hass, action: (
        hass.async_create_task(action(hass)), lambda: None)[1])

    async def deliver(hass, request):
        mod.told.append(request.message)
    monkeypatch.setattr(load("delivery"), "async_deliver", deliver)
    monkeypatch.setattr(load("policy"), "authorize_now", lambda hass, req:
                        types.SimpleNamespace(allowed=mod.policy_allows))

    async def not_allowed(hass, ids):
        return set() if mod.may else set(ids)
    monkeypatch.setattr(load("asked_by"), "not_allowed", not_allowed)

    async def refusal(hass, ids):
        return "" if mod.may else "You are not allowed to control Lamp in Home Assistant."
    monkeypatch.setattr(load("asked_by"), "refusal", refusal)
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.group", types.SimpleNamespace(
        expand_entity_ids=lambda hass, ids: list(ids)))

    async def get_user(user_id):
        return mod.user
    mod.auth = types.SimpleNamespace(async_get_user=get_user)
    monkeypatch.setattr(mod, "assistant_view", lambda hass: types.SimpleNamespace(
        states=types.SimpleNamespace(
            get=lambda eid: None if eid in mod.hidden else hass.states.get(eid))))
    monkeypatch.setattr(mod, "_verify", lambda *args: None)
    log = load("action_log")
    monkeypatch.setattr(log, "start", lambda *args, **kwargs: 1)
    monkeypatch.setattr(log, "set_execution", lambda *args, **kwargs: True)
    monkeypatch.setattr(sys.modules["homeassistant.core"], "Context",
                        lambda user_id=None: types.SimpleNamespace(user_id=user_id),
                        raising=False)
    mod._STATE.clear()
    return mod


@pytest.fixture
def home(ta):
    hass = Home()
    hass.auth = ta.auth
    yield hass
    hass.close_pending()


def act(ta, entity_id, service, name="Lamp", **data):
    return ta.Action(entity_id, name, service, data)


async def ask(ta, hass, actions, start=None, lasts=None, end=None):
    from jc.timed_phrases import When
    from jc import asked_by
    with asked_by.request(types.SimpleNamespace(user_id="u1")):
        return await ta.add(hass, actions, When(start, lasts, end))


async def boot(ta, hass):
    stop = ta.async_start(hass)
    await hass.drain()
    return stop


async def pass_time(ta, hass, **delta):
    """Move the clock and run the timer when it is due."""
    target = ta.clock + timedelta(**delta).total_seconds()
    while ta.timers:
        delay, action = ta.timers[-1]
        if ta.clock + delay > target:
            ta.timers[-1][0] -= target - ta.clock
            break
        ta.clock += delay
        ta.timers.clear()
        await action(None)
        await hass.drain()
    ta.clock = target


def rows(ta):
    return sorted(ta._rows("1"), key=lambda row: row["id"])


async def test_runs_once_at_its_time_as_the_person_who_asked(ta, home):
    await boot(ta, home)
    saved = await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR)
    assert saved.error == "" and saved.due == NOW + HOUR
    await pass_time(ta, home, minutes=59)
    assert home.service_calls == []
    await pass_time(ta, home, hours=5)
    assert home.service_calls == [("light.lamp", "turn_on", {})]
    assert home.contexts[0].user_id == "u1"
    assert [r["status"] for r in rows(ta)] == ["done"] and ta.told == []


@pytest.mark.parametrize("change", ["deleted", "inactive", "permission", "hidden", "policy",
                                    "gone"])
async def test_the_checks_run_again_when_due(ta, home, change):
    await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR)
    if change == "deleted":
        ta.user = None
    elif change == "inactive":
        ta.user.is_active = False
    elif change == "permission":
        ta.may = False
    elif change == "hidden":
        ta.hidden.add("light.lamp")
    elif change == "policy":
        ta.policy_allows = False
    else:
        home.states.remove("light.lamp")
    await pass_time(ta, home, hours=2)
    assert home.service_calls == [] and rows(ta)[0]["status"] == "failed"
    assert len(ta.told) == 1 and "turn on Lamp at 19:00" in ta.told[0]


@pytest.mark.parametrize("entity_id,name,refused", [
    ("switch.garage_door", "Relay", True), ("switch.side_gate", "Relay", True),
    ("switch.relay", "Front Lock", True), ("switch.relay", "Door opener", True),
    ("switch.outdoor_plug", "Outdoor Plug", False), ("switch.clock_radio", "Radio", False),
    ("light.garage", "Garage", False), ("lock.front", "Front", True),
    ("cover.blind", "Blind", True), ("alarm_control_panel.home", "Home", True),
    ("scene.movie", "Movie", True), ("switch.unknown", "", True)])
async def test_only_safe_devices_can_be_timed(ta, home, entity_id, name, refused):
    if name:
        home.states.set(entity_id, "off", friendly_name=name)
    saved = await ask(ta, home, [act(ta, entity_id, "turn_on", name)], NOW + HOUR)
    assert saved.error == ("refused" if refused else "")
    assert len(rows(ta)) == (0 if refused else 1)


async def test_the_sender_itself_refuses_what_policy_refuses(ta, home):
    home.states.set("light.lamp", "off")
    ta.policy_allows = False
    assert await ta._act(home, act(ta, "light.lamp", "turn_on"), None, None) == "refused"
    assert home.service_calls == []


@pytest.mark.parametrize("entity_id,service,data,back", [
    ("light.lamp", "turn_on", {}, ("light.lamp", "turn_off", {})),
    ("switch.fan_heater", "turn_off", {}, ("switch.fan_heater", "turn_on", {})),
    ("climate.hall", "set_temperature", {"temperature": 21},
     ("climate.hall", "set_temperature", {"temperature": 19})),
    ("light.lamp", "turn_on", {"brightness_pct": 40}, ("light.lamp", "turn_off", {})),
    ("light.desk", "turn_on", {"brightness_pct": 40}, ("light.desk", "turn_on", {"brightness": 200})),
])
@pytest.mark.parametrize("later", [None, HOUR])
async def test_for_an_hour_puts_it_back(ta, home, entity_id, service, data, back, later):
    home.states.set("light.desk", "on", friendly_name="Desk", brightness=200)
    await boot(ta, home)
    start = NOW + later if later else None
    saved = await ask(ta, home, [act(ta, entity_id, service, **data)], start, HOUR)
    assert saved.end == (start or NOW) + HOUR
    await pass_time(ta, home, hours=3)
    assert home.service_calls == [(entity_id, service, data), back]


async def test_put_back_is_skipped_after_a_person_changed_it(ta, home):
    await boot(ta, home)
    await ask(ta, home, [act(ta, "climate.hall", "set_temperature", temperature=21)], None, HOUR)
    home.states.set("climate.hall", "heat", friendly_name="Hall", temperature=17)
    await pass_time(ta, home, hours=2)
    assert len(home.service_calls) == 1 and rows(ta)[0]["status"] == "skipped"
    assert ta.told == []


async def test_put_back_is_saved_before_the_call_and_removed_if_it_fails(ta, home):
    await boot(ta, home)
    home.on_call = lambda: home.seen_waiting.append([r["service"] for r in rows(ta)])
    home.broken.add("light.lamp")
    saved = await ask(ta, home, [act(ta, "light.lamp", "turn_on")], None, HOUR)
    assert home.seen_waiting == [["turn_off"]]
    assert saved.error == "failed" and [r["status"] for r in rows(ta)] == ["cancelled"]


async def test_off_for_an_hour_leaves_what_was_already_off(ta, home):
    await boot(ta, home)
    saved = await ask(ta, home, [act(ta, "light.lamp", "turn_off"),
                                 act(ta, "switch.fan_heater", "turn_off", "Fan Heater")],
                      None, HOUR)
    assert [a.entity_id for a in saved.done] == ["switch.fan_heater"]
    assert [a.entity_id for a in saved.skipped] == ["light.lamp"]
    await pass_time(ta, home, hours=2)
    assert home.states.get("light.lamp").state == "off"


async def test_asking_for_longer_still_goes_back_to_the_first_state(ta, home):
    await boot(ta, home)
    warm = act(ta, "climate.hall", "set_temperature", "Hall", temperature=21)
    await ask(ta, home, [warm], None, HOUR)
    await pass_time(ta, home, minutes=30)
    await ask(ta, home, [warm], None, HOUR)
    await pass_time(ta, home, minutes=45)
    assert home.states.get("climate.hall").attributes["temperature"] == 21
    await pass_time(ta, home, minutes=30)
    assert home.states.get("climate.hall").attributes["temperature"] == 19


@pytest.mark.parametrize("first,second,states", [
    # (service, minutes) twice, 5 minutes apart; the heater's state after
    # 20 and after 90 minutes. It was off to begin with.
    (("turn_on", 30), ("turn_off", 10), ("on", "off")),
    (("turn_on", 30), ("turn_off", 60), ("off", "off")),
    (("turn_on", 60), ("turn_off", 10), ("on", "off")),
    (("turn_on", 30), ("turn_on", 60), ("on", "off"))])
async def test_an_opposite_for_keeps_the_first_end(ta, home, first, second, states):
    await boot(ta, home)
    home.states.set("switch.fan_heater", "off", friendly_name="Fan Heater")
    for service, minutes in (first, second):
        saved = await ask(ta, home, [act(ta, "switch.fan_heater", service, "Fan Heater")],
                          None, timedelta(minutes=minutes))
        await pass_time(ta, home, minutes=5)
    assert bool(saved.stays) == (second == ("turn_off", 60))
    await pass_time(ta, home, minutes=10)
    assert home.states.get("switch.fan_heater").state == states[0]
    await pass_time(ta, home, minutes=70)
    assert home.states.get("switch.fan_heater").state == states[1]


async def test_the_reply_says_when_nothing_is_put_back(ta, home):
    await boot(ta, home)
    heater = act(ta, "switch.fan_heater", "turn_off", "Fan Heater")
    home.states.set("switch.fan_heater", "off", friendly_name="Fan Heater")
    await ask(ta, home, [act(ta, "switch.fan_heater", "turn_on", "Fan Heater")], None, HOUR / 2)
    assert ta.reply(await ask(ta, home, [heater], None, HOUR), [heater], "") == (
        "I've turned off Fan Heater. "
        "I'll leave it off, as it was due to go off before then anyway.")


@pytest.mark.parametrize("entity_id,state,attributes,service,data", [
    ("climate.hall", "heat_cool", {"temperature": None}, "set_temperature", {"temperature": 22}),
    ("climate.hall", "off", {}, "set_temperature", {"temperature": 22}),
    ("light.lamp", "unavailable", {}, "turn_off", {}),
    ("light.lamp", "on", {"brightness": None}, "turn_on", {"brightness_pct": 80})])
async def test_what_it_cannot_read_is_not_called_already_so(
        ta, home, entity_id, state, attributes, service, data):
    await boot(ta, home)
    home.states.set(entity_id, state, friendly_name="Thing", **attributes)
    wanted = act(ta, entity_id, service, "Thing", **data)
    reply = ta.reply(await ask(ta, home, [wanted], None, HOUR), [wanted], ", sir")
    assert reply == ("I can't read what Thing is set to now, sir, so I couldn't put it back "
                     "afterwards. I haven't changed anything.")
    if state != "unavailable":
        await ask(ta, home, [wanted], NOW + HOUR, HOUR)
        await pass_time(ta, home, hours=3)
        assert ta.told == [f"I didn't {ta.describe(wanted)} at 19:00: I can't read what it's "
                           "set to, so I couldn't put it back afterwards."]
    assert home.service_calls == []


async def test_a_light_that_reports_no_brightness_is_still_put_back(ta, home):
    await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", "turn_on", brightness_pct=80)], None, HOUR)
    home.states.set("light.lamp", "on", friendly_name="Lamp", brightness=None)
    await pass_time(ta, home, hours=2)
    assert home.states.get("light.lamp").state == "off"


@pytest.mark.parametrize("broken", ["_due", "_move", "_next_moment"])
async def test_a_store_that_fails_once_loses_nothing(ta, home, monkeypatch, broken):
    """Each way the store is used when something is due, failing once."""
    await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR)
    real, calls = getattr(ta, broken), []

    def fails(*args):
        calls.append(args)
        if len(calls) == (2 if broken == "_move" else 1):      # the last move of the row
            raise sqlite3.OperationalError("database is locked")
        return real(*args)
    monkeypatch.setattr(ta, broken, fails)
    await pass_time(ta, home, hours=1, minutes=10)
    assert home.service_calls == [("light.lamp", "turn_on", {})]
    assert [r["status"] for r in rows(ta)] == ["done"] and ta.told == []


async def test_a_reload_while_it_is_being_sent_does_not_send_it_again(ta, home):
    stop = await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR)
    sending, sent = asyncio.Event(), asyncio.Event()
    real = home.services.async_call

    async def slow(*args, **kwargs):
        sending.set()
        await sent.wait()
        await real(*args, **kwargs)
    home.services.async_call = slow
    ta.clock += 3600
    run = asyncio.ensure_future(ta._run_rows(home, ta._due(ta.clock)))
    await sending.wait()
    stop()
    await boot(ta, home)
    assert [r["status"] for r in rows(ta)] == ["running"]
    sent.set()
    await run
    await pass_time(ta, home, minutes=10)
    assert len(home.service_calls) == 1 and [r["status"] for r in rows(ta)] == ["done"]


async def test_one_device_that_hangs_does_not_hold_up_what_is_told(ta, home, monkeypatch):
    await boot(ta, home)
    home.states.set("light.slow", "off", friendly_name="Slow")
    home.broken.add("light.lamp")
    await ask(ta, home, [act(ta, "light.lamp", "turn_on"),
                         act(ta, "light.slow", "turn_on", "Slow")], NOW + HOUR)
    answered, real = asyncio.Event(), home.services.async_call

    async def call(domain, service, data, **kwargs):
        if data["entity_id"] == "light.slow":
            await answered.wait()
            raise RuntimeError("no answer")
        await real(domain, service, data, **kwargs)
    home.services.async_call = call
    monkeypatch.setattr(ta, "TELL_WAIT", 0.01)
    ta.clock += 3600
    run = asyncio.ensure_future(ta._run_rows(home, ta._due(ta.clock)))
    for _ in range(200):
        if ta.told:
            break
        await asyncio.sleep(0.01)
    assert ta.told == ["I tried to turn on Lamp at 19:00, but it didn't work."]
    answered.set()
    await run
    assert ta.told[1:] == ["I tried to turn on Slow at 19:00, but it didn't work."]


@pytest.mark.parametrize("seconds,checked", [(2, False), (20, False), (60, True), (None, True)])
async def test_a_short_for_is_not_checked_after_it_is_put_back(ta, home, monkeypatch, seconds,
                                                              checked):
    """The check waits some seconds and sends again, which would undo the put back."""
    seen = []
    monkeypatch.setattr(ta, "_verify", lambda hass, action, row_id: seen.append(action.service))
    await boot(ta, home)
    until = ta.clock + seconds if seconds else None
    assert await ta._act(home, act(ta, "light.lamp", "turn_on"), until, None) == ""
    assert seen == (["turn_on"] if checked else [])


async def test_a_group_with_a_gate_in_it_is_refused(ta, home):
    def group(entity_id, name, *members):
        home.states.set(entity_id, "off", friendly_name=name)
        home.states.get(entity_id).attributes["entity_id"] = list(members)
    group("switch.garden", "Garden", "switch.pump", "switch.inner")
    home.states.set("switch.pump", "off", friendly_name="Pump")
    group("switch.inner", "Inner", "switch.side_gate")
    home.states.set("switch.side_gate", "off", friendly_name="Relay")
    assert (await ask(ta, home, [act(ta, "switch.garden", "turn_on")], NOW + HOUR)
            ).error == "refused"
    group("switch.inner", "Inner", "switch.pump")
    assert (await ask(ta, home, [act(ta, "switch.garden", "turn_on")], NOW + HOUR)).error == ""


async def test_the_limit_is_named_when_only_some_fit(ta, home):
    await boot(ta, home)
    for n in range(51):
        home.states.set(f"light.l{n}", "off", friendly_name=f"L{n}")
    lights = [act(ta, f"light.l{n}", "turn_on", f"L{n}") for n in range(51)]
    await ask(ta, home, lights[:49], NOW + HOUR)
    both = lights[49:]
    reply = ta.reply(await ask(ta, home, both, None, HOUR), both, "")
    assert reply == ("I've turned on 1 light. I'll turn it off at 19:00 today. I left out "
                     "L50: I can only keep 50 timed actions waiting.")


async def test_same_device_and_action_replaces(ta, home):
    await boot(ta, home)
    off, on = act(ta, "light.lamp", "turn_off"), act(ta, "light.lamp", "turn_on")
    await ask(ta, home, [off], NOW + HOUR)
    await ask(ta, home, [on], NOW + HOUR)
    saved = await ask(ta, home, [off], NOW + 2 * HOUR)
    assert saved.replaced == NOW + HOUR
    assert [(r["service"], r["status"]) for r in rows(ta)] == [
        ("turn_off", "cancelled"), ("turn_on", "waiting"), ("turn_off", "waiting")]


@pytest.mark.parametrize("service,lasts,down,runs", [
    ("turn_on", None, timedelta(minutes=61), True),      # a minute late
    ("turn_on", None, 2 * HOUR, False),
    ("turn_off", None, 2 * HOUR, True),
    ("turn_off", None, 26 * HOUR, False),
    ("turn_off", HOUR, 3 * HOUR, False),                 # its put back time has gone too
])
async def test_late_after_a_restart(ta, home, service, lasts, down, runs):
    stop = await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", service)], NOW + HOUR, lasts)
    stop()
    ta.clock += down.total_seconds()
    await boot(ta, home)
    await pass_time(ta, home, seconds=1)
    assert len(home.service_calls) == runs
    assert ta.told == ([] if runs else [
        f"I wasn't running at 19:00{' yesterday' if down > 24 * HOUR else ''}, so I didn't "
        f"{service.replace('_', ' ')} Lamp."])


async def test_a_late_put_back_is_still_done(ta, home):
    stop = await boot(ta, home)
    await ask(ta, home, [act(ta, "switch.fan_heater", "turn_off")], None, HOUR)
    stop()
    await pass_time(ta, home, hours=5)
    assert len(home.service_calls) == 1
    await boot(ta, home)
    await pass_time(ta, home, seconds=1)
    assert home.service_calls[1] == ("switch.fan_heater", "turn_on", {})


@pytest.mark.parametrize("back_after,runs", [(60, True), (None, False)])
async def test_unavailable_waits_then_tells(ta, home, back_after, runs):
    await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR)
    home.states.set("light.lamp", "unavailable", friendly_name="Lamp")
    await pass_time(ta, home, hours=1, seconds=60)
    assert home.service_calls == [] and ta.told == []
    if back_after:
        home.states.set("light.lamp", "off", friendly_name="Lamp")
    await pass_time(ta, home, minutes=10)
    assert len(home.service_calls) == runs
    assert ta.told == ([] if runs else
                       ["Lamp wasn't responding at 19:00, so I couldn't turn it on."])


async def test_a_call_that_fails_when_due_is_told(ta, home):
    await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR, HOUR)
    home.broken.add("light.lamp")
    await pass_time(ta, home, hours=3)
    assert ta.told == ["I tried to turn on Lamp at 19:00, but it didn't work."]
    assert [r["status"] for r in rows(ta)] == ["failed", "cancelled"]


async def test_cancelled_actions_do_not_run(ta, home):
    await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR)
    row = (await ta.waiting(home))[0]
    ta.may = False
    assert await ta.cancel(home, [row["id"]]) == 0 and await ta.waiting(home) == []
    ta.may = True
    assert await ta.cancel(home, [row["id"]]) == 1
    assert await ta.cancel(home, [row["id"]]) == 0
    await pass_time(ta, home, hours=2)
    assert home.service_calls == []


async def test_cancel_wins_over_a_run_in_the_same_second(ta, home):
    await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR)
    due = ta._due(ta.clock + 3600)
    await ta.cancel(home, [due[0]["id"]])
    await ta._run_rows(home, due)
    assert home.service_calls == []


async def test_reload_runs_it_once(ta, home):
    stop = await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR)
    stop()
    assert ta.timers == []
    await boot(ta, home)
    await pass_time(ta, home, hours=2)
    assert len(home.service_calls) == 1


async def test_a_crash_part_way_runs_it_again(ta, home):
    stop = await boot(ta, home)
    await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR)
    stop()
    conn = sqlite3.connect(ta._db_path())
    with conn:
        conn.execute("UPDATE timed_actions SET status = 'running'")
    await boot(ta, home)
    await pass_time(ta, home, hours=2)
    assert len(home.service_calls) == 1


async def test_fifty_waiting_is_the_limit(ta, home):
    await boot(ta, home)
    for n in range(51):
        home.states.set(f"light.l{n}", "off", friendly_name=f"L{n}")
    first = [act(ta, f"light.l{n}", "turn_on") for n in range(50)]
    assert (await ask(ta, home, first, NOW + HOUR)).error == ""
    assert (await ask(ta, home, [act(ta, "light.l50", "turn_on")], NOW + HOUR)).error == "full"
    # Asking again for the same ones replaces them, so it still fits.
    assert (await ask(ta, home, first, NOW + 2 * HOUR)).error == ""


async def test_nothing_is_sent_when_it_cannot_be_saved(ta, home, monkeypatch):
    def broken():
        raise sqlite3.OperationalError("disk is full")
    await boot(ta, home)
    monkeypatch.setattr(ta, "_open", broken)
    for start in (None, NOW + HOUR):
        assert (await ask(ta, home, [act(ta, "light.lamp", "turn_on")], start, HOUR)).error == "db"
    assert home.service_calls == []


async def test_a_person_who_may_not_control_it_is_refused(ta, home):
    ta.may = False
    saved = await ask(ta, home, [act(ta, "light.lamp", "turn_on")], NOW + HOUR)
    assert saved.error == "denied" and rows(ta) == []


# ── the AI's tool ────────────────────────────────────────────────────────────

@pytest.fixture
def tool(ta, home, load, monkeypatch):
    planning = load("agent_runtime.capabilities.planning")
    monkeypatch.setattr(load("exposure"), "assistant_view", ta.assistant_view)
    home.states.set("light.lamp", "on", friendly_name="Lamp")
    home.states.set("climate.hall", "heat", friendly_name="Hall", temperature=18)
    home.states.set("switch.fan", "on", friendly_name="Fan Plug")

    async def call(action="set", **args):
        return await planning._exec_timed_device_action(home, {"action": action, **args})
    return call


@pytest.mark.parametrize("args,saved", [
    ({"entity_id": "light.lamp", "do": "turn_off", "when": "In 10 minutes"},
     ("light.lamp", "turn_off", {}, 10)),
    ({"entity_id": "light.lamp", "do": "turn_on", "value": "40", "when": "at 7pm"},
     ("light.lamp", "turn_on", {"brightness_pct": 40}, 60)),
    ({"entity_id": "climate.hall", "do": "set_temperature", "value": 20.5, "when": "at 7pm"},
     ("climate.hall", "set_temperature", {"temperature": 20.5}, 60)),
    ({"entity_id": "switch.fan", "do": "turn_on", "value": 40, "when": "at 7pm"},
     ("switch.fan", "turn_on", {}, 60))])
async def test_timed_tool_saves_the_same_record(ta, home, tool, args, saved):
    from jc import asked_by
    with asked_by.request(types.SimpleNamespace(user_id="u1")):
        text = await tool(**args)
    (row,) = rows(ta)
    minutes = (row["due"] - ta.clock) / 60
    assert (row["entity_id"], row["service"], json.loads(row["data"]), minutes) == saved
    assert row["user_id"] == "u1" and text.startswith("I'll ") and home.service_calls == []


@pytest.mark.parametrize("args,says", [
    ({"entity_id": "lock.front", "do": "turn_on", "when": "at 7pm"}, "on a timer"),
    ({"entity_id": "light.nope", "do": "turn_on", "when": "at 7pm"}, "No device light.nope"),
    ({"entity_id": "light.hidden", "do": "turn_on", "when": "at 7pm"}, "No device light.hidden"),
    ({"entity_id": "light.lamp", "do": "unlock", "when": "at 7pm"}, "on a timer"),
    ({"entity_id": "light.lamp", "do": "turn_off", "when": "later"}, "a set time"),
    ({"entity_id": "light.lamp", "do": "turn_off"}, "a set time"),
    ({"entity_id": "light.lamp", "do": "turn_off", "when": "every day at 7pm"}, "a set time"),
    ({"entity_id": "climate.hall", "do": "set_temperature", "when": "at 7pm"}, "What temperature"),
    ({"entity_id": "climate.hall", "do": "set_temperature", "value": "nan", "when": "at 7pm"},
     "What temperature"),
    ({"entity_id": "light.lamp", "do": "turn_on", "value": 400, "when": "at 7pm"}, "1 to 100")])
async def test_timed_tool_refuses_what_chat_refuses(ta, home, tool, args, says):
    home.states.set("lock.front", "locked", friendly_name="Front")
    home.states.set("light.hidden", "on", friendly_name="Hidden")
    ta.hidden = {"light.hidden"}
    assert says in await tool(**args)
    assert rows(ta) == [] and home.service_calls == []


async def test_timed_tool_lists_and_cancels_by_id(ta, tool):
    assert await tool("list") == "No timed actions are waiting."
    await tool(entity_id="light.lamp", do="turn_off", when="in 10 minutes")
    (row,) = rows(ta)
    assert f"#{row['id']} turn off Lamp at 18:10" in await tool("list")
    assert "Which one" in await tool("cancel")
    assert "No timed action #99" in await tool("cancel", id=99)
    assert rows(ta)[0]["status"] == "waiting"
    assert await tool("cancel", id=str(row["id"])) == f"Timed action #{row['id']} cancelled."
    assert rows(ta)[0]["status"] == "cancelled"
