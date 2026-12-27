"""The alarm going off, announced by the cognitive core (8.83.0).

Before, the observer turned the alarm going off into "a security alert has
been triggered. Immediate attention required." with nothing about where, and
said the same when the alarm only started its entry countdown (pending) as a
resident came home. Now the core gives one alert for the chosen alarm going
off: which sensor tripped (the alarm's open_sensors), and what the camera
for that room shows, checked by Nova's vision. A slow or broken camera check
never holds the alert up for long, and never stops it.

All state here is fake. Nothing touches a real alarm.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

ALARM = "alarm_control_panel.home_security"


def _state(state, open_sensors=None):
    attrs = {"friendly_name": "Alarmo Home Security"}
    if open_sensors is not None:
        attrs["open_sensors"] = open_sensors
    return SimpleNamespace(state=state, attributes=attrs,
                           last_changed=datetime(2026, 10, 27, 12, 0))


def _event(old, new, eid=ALARM, open_sensors=None):
    return SimpleNamespace(data={"entity_id": eid, "old_state": _state(old),
                                 "new_state": _state(new, open_sensors)})


class _Hass:
    def __init__(self):
        self.tasks = []
        # Runs the hand-off at once; LoopHass checks the real thread rule.
        self.loop = SimpleNamespace(call_soon_threadsafe=lambda cb, *a: cb(*a))
        self.states = SimpleNamespace(get=lambda eid: SimpleNamespace(
            attributes={"friendly_name": {"binary_sensor.back_door": "Back Door"}.get(eid, eid)}))

    def async_create_task(self, coro, name=None):
        self.tasks.append(coro)
        coro.close()


class _Safety:
    """What the safety manager answers about the camera for a sensor."""

    def __init__(self, answer=None, slow=False, broken=False):
        self.answer = answer or {}
        self.slow, self.broken = slow, broken
        self.asked = []

    async def camera_answer(self, entity_id):
        self.asked.append(entity_id)
        if self.broken:
            raise RuntimeError("camera gone")
        if self.slow:
            await asyncio.sleep(60)
        return self.answer


@pytest.fixture
def ca(load, monkeypatch):
    mod = load("core_alarm")
    monkeypatch.setattr(load("alarm_source"), "is_selected",
                        lambda hass, eid, cfg=None: eid == ALARM)
    monkeypatch.setattr(load("core_common"), "_live_honorific", lambda h: "")
    monkeypatch.setattr(mod, "CAMERA_WAIT_S", 0.05)
    return mod


# ── what counts as going off ────────────────────────────────────────────────

@pytest.mark.parametrize("old", ["armed_away", "armed_home", "armed_night", "pending"])
def test_the_chosen_alarm_going_off(ca, old):
    assert ca.went_off(_Hass(), {}, _event(old, "triggered")) is True


@pytest.mark.parametrize("old,new,eid", [
    ("armed_away", "pending", ALARM),          # the entry countdown, not an alarm
    ("triggered", "triggered", ALARM),         # still going off
    ("unavailable", "triggered", ALARM),       # a restart, not a new alarm
    ("unknown", "triggered", ALARM),
    ("armed_away", "triggered", "alarm_control_panel.back_homebase"),   # not the chosen one
])
def test_anything_else_is_not_going_off(ca, old, new, eid):
    assert ca.went_off(_Hass(), {}, _event(old, new, eid)) is False


def test_on_state_changed_schedules_one_alert(ca):
    hass = _Hass()
    assert ca.on_state_changed(hass, {}, _event("armed_away", "triggered"))
    assert not ca.on_state_changed(hass, {}, _event("armed_away", "pending"))
    assert len(hass.tasks) == 1


def test_the_alarm_seen_on_a_worker_thread_is_still_announced(ca, loop_hass, in_worker):
    # Same HA 2026.11 thread rule as the hazards (8.85.0).
    assert in_worker(ca.on_state_changed, loop_hass, {}, _event("armed_away", "triggered"))
    loop_hass.settle()
    assert loop_hass.tasks == ["nova_alarm_announce"]


def test_the_whole_path_from_a_worker_thread_alerts_once(ca, load, monkeypatch,
                                                        loop_hass, in_worker):
    rt = load("core_runtime")
    state = load("core_state")._CORE
    monkeypatch.setattr(state, "running", True)
    monkeypatch.setattr(state, "hass", loop_hass)
    monkeypatch.setattr(state, "config", {})
    monkeypatch.setattr(state, "ignore_mgr", SimpleNamespace(is_ignored=lambda e: True))
    in_worker(rt._on_state_changed, _event("armed_away", "triggered"))
    loop_hass.settle()
    assert loop_hass.tasks == ["nova_alarm_announce"]


@pytest.mark.parametrize("value,expected", [
    ({"binary_sensor.back_door": "on"}, ["binary_sensor.back_door"]),
    (["binary_sensor.back_door"], ["binary_sensor.back_door"]),
    (None, []), ("nonsense", []),
])
def test_the_tripped_sensors(ca, value, expected):
    assert ca.tripped(_state("triggered", value)) == expected


# ── the alert ───────────────────────────────────────────────────────────────

async def _action(ca, safety, open_sensors=None):
    sensors = {"binary_sensor.back_door": "on"} if open_sensors is None else open_sensors
    return await ca.alarm_action(_Hass(), {}, _state("triggered", sensors), safety)


async def test_a_person_on_camera(ca):
    safety = _Safety({"vision": True, "camera": "camera.garden",
                      "snapshot_url": "/local/x.jpg", "snapshot_path": "/config/www/x.jpg"})
    action = await _action(ca, safety)
    assert safety.asked == ["binary_sensor.back_door"]
    assert action["type"] == "alarm_triggered" and action["urgency"] == "critical"
    assert action["notify_all"] is True and action["entity_id"] == "binary_sensor.back_door"
    assert "Back Door" in action["message"] and "camera sees a person" in action["message"]
    assert action["snapshot_url"] == "/local/x.jpg" and action["camera"] == "camera.garden"


async def test_no_one_on_camera(ca):
    action = await _action(ca, _Safety({"vision": False, "camera": "camera.garden"}))
    assert "Back Door" in action["message"] and "No one is on the camera" in action["message"]


async def test_a_camera_that_could_not_tell_says_so(ca):
    action = await _action(ca, _Safety({"vision": None, "camera": "camera.garden"}))
    assert "couldn't tell from the camera" in action["message"]


async def test_no_camera_for_that_room_says_only_where(ca):
    action = await _action(ca, _Safety({}))
    assert "Back Door" in action["message"] and "camera" not in action["message"].lower()


@pytest.mark.parametrize("safety", [_Safety(slow=True), _Safety(broken=True), None])
async def test_a_slow_broken_or_missing_camera_check_never_stops_the_alert(ca, safety):
    action = await _action(ca, safety)
    assert action["urgency"] == "critical" and "Back Door" in action["message"]


async def test_a_listed_sensor_is_the_cause_and_waits_for_no_camera(ca, load, monkeypatch):
    asked = []
    monkeypatch.setattr(load("camera_detections"), "recent",
                        lambda hass, since: asked.append(since) or [])
    action = await _action(ca, _Safety({}))
    assert action["message"] == "The alarm was triggered by Back Door." and asked == []


# ── no sensor listed: another panel or an automation set the alarm off (10.1.0) ──

T0 = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)
HUB, FOLLOWER = "alarm_control_panel.garden_hub", "alarm_control_panel.porch_hub"
NAMES = {"camera.drive": "Drive camera", "camera.garden": "Garden Camera",
         "camera.porch": "Porch camera"}


@pytest.fixture
def home(fake_hass):
    """The chosen alarm going off at T0 with no sensor listed."""
    fake_hass.states.set(ALARM, "triggered", last_changed=T0, open_sensors=None)
    for camera, name in NAMES.items():
        fake_hass.states.set(camera, "idle", friendly_name=name.removesuffix(" camera"))
    return fake_hass


def _hub(hass, eid=HUB, state="triggered", seconds=-0.011, name="Garden Hub"):
    hass.states.set(eid, state, last_changed=T0 + timedelta(seconds=seconds), friendly_name=name)


@pytest.fixture
def cameras(ca, load, monkeypatch):
    """What camera_detections.recent answers: one list per look, the last
    one repeated. The waits are short but keep their order."""
    looks = [[]]
    calls = []
    cd = load("camera_detections")

    def recent(hass, since):
        calls.append(since)
        return [cd.Detection(camera or "nvr", NAMES.get(camera, "Garage Recorder"), kind, camera)
                for camera, kind in looks[min(len(calls), len(looks)) - 1]]
    monkeypatch.setattr(cd, "recent", recent)
    monkeypatch.setattr(ca, "CAMERA_WAIT_S", 2.0)
    monkeypatch.setattr(ca, "DETECTION_WAIT_S", 0.2)
    monkeypatch.setattr(ca, "SETTLE_S", 0.05)
    monkeypatch.setattr(ca, "POLL_S", 0.01)
    return SimpleNamespace(looks=looks, calls=calls)


class _Snapshots:
    """The safety manager's snapshot of one camera."""

    def __init__(self, slow=False, broken=False):
        self.slow, self.broken, self.asked = slow, broken, []

    async def camera_snapshot(self, camera):
        self.asked.append(camera)
        if self.broken:
            raise RuntimeError("camera gone")
        if self.slow:
            await asyncio.sleep(60)
        return {"camera": camera, "snapshot_url": "/local/x.jpg",
                "snapshot_path": "/config/www/x.jpg"}


async def _waited(ca, hass):
    return [(d.camera, d.kind) for d in await ca.wait_for_detections(hass, T0)]


async def _no_sensor(ca, hass, safety=None):
    return await ca.alarm_action(hass, {}, hass.states.get(ALARM), safety)


@pytest.mark.parametrize("state,seconds,first", [
    ("triggered", -0.011, [HUB]), ("triggered", 0, [HUB]),
    ("triggered", 3, []),          # it followed the alarm
    ("triggered", -60, []),        # an older alarm of its own
    ("armed_night", -1, []),
])
def test_the_panel_that_went_off_first(ca, home, state, seconds, first):
    _hub(home, state=state, seconds=seconds)
    assert ca.first_panels(home, home.states.get(ALARM)) == first


def test_an_excluded_panel_is_not_named(ca, home, load, monkeypatch):
    _hub(home)
    monkeypatch.setattr(load("entity_filter"), "is_excluded", lambda hass, eid: eid == HUB)
    assert ca.first_panels(home, home.states.get(ALARM)) == []


async def test_a_detection_just_after_the_alarm_is_caught(ca, home, cameras):
    cameras.looks[:] = [[], [("camera.drive", "animal")]]
    assert await _waited(ca, home) == [("camera.drive", "animal")]


async def test_a_person_after_an_animal_is_named_first(ca, home, cameras):
    both = [("camera.garden", "person"), ("camera.drive", "animal")]
    cameras.looks[:] = [[("camera.drive", "animal")], both]
    assert await _waited(ca, home) == both


async def test_a_detection_that_ends_while_settling_is_kept(ca, home, cameras):
    cameras.looks[:] = [[("camera.drive", "animal")], []]
    assert await _waited(ca, home) == [("camera.drive", "animal")]


async def test_a_person_ends_the_wait(ca, home, cameras):
    cameras.looks[:] = [[("camera.drive", "person")]]
    await ca.wait_for_detections(home, T0)
    assert len(cameras.calls) == 1


async def test_no_detection_gives_up_in_time(ca, home, cameras):
    assert await asyncio.wait_for(ca.wait_for_detections(home, T0), 1) == []


async def test_it_looks_back_before_the_alarm(ca, home, cameras):
    await _no_sensor(ca, home)
    assert cameras.calls[0] == T0 - timedelta(seconds=15)


@pytest.mark.parametrize("hub,seen,message", [
    (True, [("camera.drive", "animal")],
     "The alarm was triggered. Garden Hub went off first. The Drive camera saw an animal."),
    (True, [], "The alarm was triggered. Garden Hub went off first."),
    (False, [("camera.garden", "person")],
     "The alarm was triggered. The Garden Camera saw a person."),
    (False, [("camera.drive", "vehicle")],
     "The alarm was triggered. The Drive camera saw a vehicle."),
    (False, [("camera.drive", "package")],
     "The alarm was triggered. The Drive camera saw a package."),
    (False, [("camera.drive", "motion")],
     "The alarm was triggered. The Drive camera saw movement."),
    (False, [("camera.garden", "person"), ("camera.drive", "animal"), ("camera.porch", "motion")],
     "The alarm was triggered. The Garden Camera saw a person. The Drive camera saw an animal."),
    # A recorder's cameras can't be told apart, so the recorder is named.
    (False, [(None, "motion")], "The alarm was triggered. The Garage Recorder saw movement."),
    (False, [], "The alarm was triggered, but I can't tell by what."),
])
async def test_what_is_said_with_no_sensor(ca, home, cameras, hub, seen, message):
    if hub:
        _hub(home)
    cameras.looks[:] = [seen]
    action = await _no_sensor(ca, home)
    assert action["message"] == message
    assert action["urgency"] == "critical" and action["notify_all"] is True


async def test_the_snapshot_comes_from_the_first_camera(ca, home, cameras):
    cameras.looks[:] = [[("camera.garden", "person"), ("camera.drive", "animal")]]
    safety = _Snapshots()
    action = await _no_sensor(ca, home, safety)
    assert safety.asked == ["camera.garden"] and action["camera"] == "camera.garden"
    assert action["snapshot_url"] == "/local/x.jpg"
    assert action["snapshot_path"] == "/config/www/x.jpg"
    assert action["message"].endswith(" A snapshot is attached.")


async def test_no_snapshot_when_the_camera_is_not_known(ca, home, cameras):
    cameras.looks[:] = [[(None, "person"), ("camera.drive", "animal")]]
    safety = _Snapshots()
    action = await _no_sensor(ca, home, safety)
    assert safety.asked == [] and "snapshot" not in action["message"]


async def test_the_snapshot_only_gets_the_time_that_is_left(ca, home, cameras, monkeypatch):
    given = []
    real = asyncio.wait_for

    async def wait_for(coro, timeout):
        given.append(timeout)
        return await real(coro, timeout)
    cameras.looks[:] = [[], [("camera.drive", "person")]]
    monkeypatch.setattr(ca.asyncio, "wait_for", wait_for)
    await _no_sensor(ca, home, _Snapshots())
    assert len(given) == 1 and given[0] <= ca.CAMERA_WAIT_S - ca.POLL_S


@pytest.mark.parametrize("safety", [_Snapshots(slow=True), _Snapshots(broken=True)])
async def test_a_slow_or_broken_snapshot_keeps_the_cause(ca, home, cameras, monkeypatch, safety):
    monkeypatch.setattr(ca, "CAMERA_WAIT_S", 0.3)
    _hub(home)
    cameras.looks[:] = [[("camera.drive", "animal")]]
    action = await asyncio.wait_for(_no_sensor(ca, home, safety), 2)
    assert action["message"] == ("The alarm was triggered. Garden Hub went off first. "
                                 "The Drive camera saw an animal.")


@pytest.mark.parametrize("broken", ["first_panels", "wait_for_detections"])
async def test_a_broken_lookup_keeps_what_the_other_found(ca, home, cameras, monkeypatch, broken):
    def fails(*args):
        raise RuntimeError("lookup broke")
    _hub(home)
    cameras.looks[:] = [[("camera.drive", "animal")]]
    monkeypatch.setattr(ca, broken, fails)
    message = (await _no_sensor(ca, home))["message"]
    assert ("Garden Hub" in message) is (broken != "first_panels")
    assert ("Drive camera" in message) is (broken != "wait_for_detections")


async def test_an_alarm_set_off_by_another_panel_names_the_cause(ca, home, load, monkeypatch):
    """The whole path, with the order and gaps of a real alarm: the hub goes
    off, the chosen alarm 11 ms later, the camera's event 0.35 s after that,
    and a second hub follows. Real registry reads, invented names."""
    import sys
    from types import ModuleType
    if "aiohttp" not in sys.modules:   # camera.py's backends import it
        monkeypatch.setitem(sys.modules, "aiohttp", ModuleType("aiohttp"))
    cd, rt = load("camera_detections"), load("core_runtime")
    core = load("core_state")._CORE
    entries = {eid: SimpleNamespace(entity_id=eid, device_id="dev1", unique_id=eid,
                                    translation_key=None, entity_category=None)
               for eid in ("camera.drive", "event.drive_detection")}
    monkeypatch.setattr(cd.er, "async_get", lambda hass: SimpleNamespace(async_get=entries.get))
    monkeypatch.setattr(cd.er, "async_entries_for_device",
                        lambda reg, device_id: list(entries.values()), raising=False)
    monkeypatch.setattr(ca, "CAMERA_WAIT_S", 2.0)
    monkeypatch.setattr(ca, "SETTLE_S", 0.05)
    monkeypatch.setattr(ca, "POLL_S", 0.01)
    sent = []

    async def emit(hass, config, action, sleeping, **kw):
        sent.append(action)
    monkeypatch.setattr(load("core_delivery"), "_emit_action", emit)
    for name, value in (("running", True), ("hass", home), ("config", {}),
                        ("safety_mgr", _Snapshots()),
                        ("ignore_mgr", SimpleNamespace(is_ignored=lambda e: True))):
        monkeypatch.setattr(core, name, value)
    home.loop = SimpleNamespace(call_soon_threadsafe=lambda cb, *a: cb(*a))
    _hub(home)
    rt._on_state_changed(SimpleNamespace(data={
        "entity_id": ALARM, "old_state": _state("armed_home"),
        "new_state": home.states.get(ALARM)}))

    async def later():
        await asyncio.sleep(0.03)
        home.states.set("event.drive_detection", (T0 + timedelta(seconds=0.35)).isoformat(),
                        event_type="pet")
        _hub(home, FOLLOWER, seconds=3, name="Porch Hub")
    await asyncio.gather(home.drain(), later())
    assert [a["message"] for a in sent] == [
        "The alarm was triggered. Garden Hub went off first. "
        "The Drive camera saw an animal. A snapshot is attached."]
    assert sent[0]["urgency"] == "critical" and sent[0]["camera"] == "camera.drive"


def test_the_core_announces_it_before_ignore_rules():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[2]
            / "custom_components" / "nova" / "core_runtime.py").read_text(encoding="utf-8")
    hazard = text.index("_m_hazards.on_state_changed(")
    alarm = text.index("_m_alarm.on_state_changed(")
    ignore = text.index("core.ignore_mgr.is_ignored(")
    assert hazard < alarm < ignore


# ── the safety manager's camera answer ──────────────────────────────────────

async def test_no_camera_for_the_room_is_an_empty_answer(cognitive_core, fake_hass, monkeypatch):
    safety = cognitive_core.SafetyManager(fake_hass, {"honorific": "sir"})
    monkeypatch.setattr(safety, "_camera_for", lambda inv: None)
    assert await safety.camera_answer("binary_sensor.back_door") == {}


async def test_the_camera_answer_carries_vision_and_the_snapshot(cognitive_core, fake_hass,
                                                                monkeypatch):
    safety = cognitive_core.SafetyManager(fake_hass, {"honorific": "sir"})
    monkeypatch.setattr(safety, "_breach_area", lambda eid: "garden")
    asked = []
    monkeypatch.setattr(safety, "_camera_for",
                        lambda inv: asked.append(inv["breach_area"]) or "camera.garden")

    async def vision(cam):
        return False

    async def snapshot(cam):
        return {"path": "/config/www/x.jpg", "camera": cam}

    async def attach(action, snap):
        action.update(snapshot_url="/local/x.jpg", snapshot_path=snap["path"])
        return "/local/x.jpg"
    monkeypatch.setattr(safety, "_confirm_person_with_vision", vision)
    monkeypatch.setattr(safety, "_snapshot", snapshot)
    monkeypatch.setattr(safety, "_attach_snapshot", attach)
    answer = await safety.camera_answer("binary_sensor.back_door")
    assert asked == ["garden"]
    assert answer == {"camera": "camera.garden", "vision": False,
                      "snapshot_url": "/local/x.jpg", "snapshot_path": "/config/www/x.jpg"}


async def test_a_snapshot_alone_asks_vision_nothing(cognitive_core, fake_hass, monkeypatch):
    safety = cognitive_core.SafetyManager(fake_hass, {})
    asked = []

    async def vision(cam):
        asked.append(cam)

    async def snapshot(cam):
        return None
    monkeypatch.setattr(safety, "_confirm_person_with_vision", vision)
    monkeypatch.setattr(safety, "_snapshot", snapshot)
    assert await safety.camera_snapshot("camera.garden") == {
        "camera": "camera.garden", "snapshot_url": None, "snapshot_path": None}
    assert asked == []


def test_the_phone_alert_has_a_security_title_in_every_language(load):
    i18n = load("notify_i18n")
    for lang in i18n.TITLES["intrusion_investigating"]:
        assert i18n.title("alarm_triggered", lang) == i18n.title("intrusion_investigating", lang)
    assert i18n.title("alarm_triggered", "en") == "Nova — Security Alert"
