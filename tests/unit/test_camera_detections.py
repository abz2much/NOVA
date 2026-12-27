"""What the cameras detected around a moment (10.1.0), for the alarm alert.

Read from the entities on each camera's own device, so it works for any
camera brand: an event entity that just fired, or a detection sensor that
just turned on.
"""
import sys
from datetime import datetime, timedelta, timezone
from types import ModuleType, SimpleNamespace

import pytest

T0 = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)


def _at(seconds):
    return T0 + timedelta(seconds=seconds)


def _entry(entity_id, device_id="dev1", unique_id="", translation_key=None, entity_category=None):
    return SimpleNamespace(entity_id=entity_id, device_id=device_id, unique_id=unique_id,
                           translation_key=translation_key, entity_category=entity_category)


def _seen(cd, hass):
    return [(d.camera, d.kind) for d in cd.recent(hass, T0)]


@pytest.fixture
def cd(load, monkeypatch):
    """The module, with a registry that tests fill through `cd.on_device`."""
    if "aiohttp" not in sys.modules:   # camera.py's backends import it
        monkeypatch.setitem(sys.modules, "aiohttp", ModuleType("aiohttp"))
    mod = load("camera_detections")
    entries, devices = {}, {}

    def on_device(device_id, *entity_ids, unique_ids=None, name=None):
        devices[device_id] = SimpleNamespace(name=name, name_by_user=None)
        for eid in entity_ids:
            entries[eid] = _entry(eid, device_id=device_id,
                                  unique_id=(unique_ids or {}).get(eid, eid))
    monkeypatch.setattr(mod.dr, "async_get", lambda hass: SimpleNamespace(async_get=devices.get))
    monkeypatch.setattr(mod.er, "async_get",
                        lambda hass: SimpleNamespace(async_get=entries.get))
    monkeypatch.setattr(mod.er, "async_entries_for_device",
                        lambda reg, device_id: [e for e in entries.values()
                                                if e.device_id == device_id], raising=False)
    monkeypatch.setattr(mod, "on_device", on_device, raising=False)
    return mod


@pytest.fixture
def drive(cd, fake_hass):
    """One camera with a detection event and a motion sensor, both quiet."""
    cd.on_device("dev1", "camera.drive", "event.drive_detection", "binary_sensor.drive_motion")
    fake_hass.states.set("camera.drive", "idle")
    return fake_hass


def _fired(hass, eid, seconds, kind):
    hass.states.set(eid, _at(seconds).isoformat(), event_type=kind)


@pytest.mark.parametrize("eid,attrs,kind", [
    ("event.drive_detection", {"event_type": "pet"}, "animal"),
    ("event.drive_detection", {"event_type": "identified_person"}, "person"),
    ("event.drive_detection", {"event_type": "stranger"}, "person"),
    ("event.drive_detection", {"event_type": "family_member"}, "person"),
    ("event.drive_detection", {"event_type": "camera_motion"}, "motion"),
    ("event.drive_activity", {"event_type": "counted"}, None),
    ("event.drive_bell", {"event_type": "doorbell_chime"}, None),
    ("event.drive_bell", {"event_type": "camera_sound"}, None),
    ("event.drive_detection", {}, None),
    ("binary_sensor.drive_person", {}, "person"),
    ("binary_sensor.drive_car_occupancy", {"device_class": "occupancy"}, "vehicle"),
    ("binary_sensor.drive_motion", {"device_class": "motion"}, "motion"),
    ("binary_sensor.drive_charging", {"device_class": "battery_charging"}, None),
    # The place is not the thing seen.
    ("binary_sensor.dog_run_motion", {"device_class": "motion"}, "motion"),
    ("binary_sensor.porch_ding", {"device_class": "occupancy"}, None),
    ("binary_sensor.car_port_charging", {"device_class": "battery_charging"}, None),
])
def test_what_an_entity_says_was_seen(cd, fake_hass, eid, attrs, kind):
    assert cd.kind_of(fake_hass.states.set(eid, "on", **attrs), _entry(eid)) == kind


@pytest.mark.parametrize("key,name,device_class,kind", [
    # Home Assistant translates names, never the key.
    ("person_detected", "Person erkannt", None, "person"),
    ("animal_detected", "Tier erkannt", None, "animal"),
    ("vehicle", "Fahrzeug", "motion", "vehicle"),
    ("crossline_dog_cat", "Tier-Grenzlinie", None, "animal"),
    ("face", "Gesicht", "motion", "person"),
    ("car_alarm_detected", "Autoalarm erkannt", None, None),
    ("some_sensor", "Drive Person", None, "person"),   # a key that says nothing
    # A press is not something seen, even with an occupancy class.
    ("doorbell", "Türklingel", "occupancy", None),
    ("visitor", "Besucher", None, None),
])
def test_the_translation_key_comes_before_the_name(cd, fake_hass, key, name, device_class, kind):
    state = fake_hass.states.set("binary_sensor.x_1", "on", friendly_name=name,
                                 device_class=device_class)
    assert cd.kind_of(state, _entry("binary_sensor.x_1", translation_key=key)) == kind


@pytest.mark.parametrize("eid,device,kind", [
    ("binary_sensor.north_face_motion", "North Face", "motion"),
    ("binary_sensor.boat_motion", "Boat", "motion"),
    ("binary_sensor.boat_person", "Boat", "person"),
    ("binary_sensor.porch_doorbell_motion", "Porch Doorbell", "motion"),
    ("binary_sensor.porch_doorbell", "Porch Doorbell", "motion"),   # named after its device
    ("binary_sensor.porch_doorbell", "Porch", None),
])
def test_the_devices_own_name_is_not_what_it_saw(cd, fake_hass, eid, device, kind):
    state = fake_hass.states.set(eid, "on", device_class="motion")
    assert cd.kind_of(state, _entry(eid), device) == kind


def test_a_settings_sensor_is_not_a_detection(cd, fake_hass):
    eid = "binary_sensor.drive_person_detection"
    state = fake_hass.states.set(eid, "on")
    assert cd.kind_of(state, _entry(eid, entity_category="diagnostic")) is None


def test_a_fresh_event_is_reported(cd, drive):
    _fired(drive, "event.drive_detection", 0.35, "pet")
    assert _seen(cd, drive) == [("camera.drive", "animal")]


def test_an_old_event_is_not(cd, drive):
    _fired(drive, "event.drive_detection", -3600, "person")
    assert _seen(cd, drive) == []


@pytest.mark.parametrize("state", ["unknown", "unavailable", "not a time", "2026-12-01T03:00:05"])
def test_an_event_with_no_usable_time_is_not(cd, drive, state):
    drive.states.set("event.drive_detection", state, event_type="person")
    assert _seen(cd, drive) == []


def test_a_sensor_that_turned_on_is_reported(cd, drive):
    drive.states.set("binary_sensor.drive_motion", "on", last_changed=_at(1), device_class="motion")
    assert _seen(cd, drive) == [("camera.drive", "motion")]


@pytest.mark.parametrize("state,changed", [("on", -3600), ("off", 1), ("unavailable", 1)])
def test_a_long_on_off_or_lost_sensor_is_not(cd, drive, state, changed):
    drive.states.set("binary_sensor.drive_motion", state, last_changed=_at(changed),
                     device_class="motion")
    assert _seen(cd, drive) == []


def test_the_most_telling_kind_wins_on_one_camera(cd, drive):
    drive.states.set("binary_sensor.drive_motion", "on", last_changed=_at(1), device_class="motion")
    _fired(drive, "event.drive_detection", 1, "vehicle")
    assert _seen(cd, drive) == [("camera.drive", "vehicle")]


def test_a_person_comes_before_an_animal(cd, drive):
    cd.on_device("dev2", "camera.garden", "event.garden_detection")
    drive.states.set("camera.garden", "idle")
    _fired(drive, "event.drive_detection", 0, "pet")
    _fired(drive, "event.garden_detection", 2, "person")
    assert _seen(cd, drive) == [("camera.garden", "person"), ("camera.drive", "animal")]


def test_one_report_per_device_from_its_main_lens(cd, drive):
    cd.on_device("dev1", "camera.drive", "camera.drive_wide",
                 unique_ids={"camera.drive": "x_zoom_lens", "camera.drive_wide": "x_main_lens"})
    drive.states.set("camera.drive_wide", "idle")
    _fired(drive, "event.drive_detection", 0, "pet")
    assert _seen(cd, drive) == [("camera.drive_wide", "animal")]


def _recorder(cd, hass, name="Garage Recorder"):
    """A recorder: two unrelated cameras and one motion sensor on one device."""
    cd.on_device("nvr", "camera.nvr_front", "camera.nvr_back", "binary_sensor.nvr_back_motion",
                 name=name)
    hass.states.set("camera.nvr_front", "idle", friendly_name="Front")
    hass.states.set("camera.nvr_back", "idle", friendly_name="Back")
    hass.states.set("binary_sensor.nvr_back_motion", "on", last_changed=_at(1),
                    device_class="motion")


def test_a_recorder_is_named_instead_of_guessing_its_camera(cd, fake_hass):
    _recorder(cd, fake_hass)
    [found] = cd.recent(fake_hass, T0)
    assert (found.name, found.kind, found.camera) == ("Garage Recorder", "motion", None)


def test_excluding_one_of_its_cameras_does_not_blame_the_other(cd, fake_hass, load, monkeypatch):
    _recorder(cd, fake_hass)
    monkeypatch.setattr(load("entity_filter"), "is_excluded",
                        lambda hass, eid: eid == "camera.nvr_back")
    assert _seen(cd, fake_hass) == [(None, "motion")]


def test_a_recorder_camera_switched_off_in_nova_still_counts(cd, fake_hass, load, monkeypatch):
    _recorder(cd, fake_hass)
    monkeypatch.setattr(load("camera"), "_disabled_cameras", lambda: {"camera.nvr_back"})
    assert _seen(cd, fake_hass) == [(None, "motion")]


def test_an_unnamed_or_unreadable_device_still_reports(cd, fake_hass, monkeypatch):
    _recorder(cd, fake_hass, name=None)
    assert cd.recent(fake_hass, T0)[0].name == "camera"

    def broken(hass):
        raise RuntimeError("no device registry")
    monkeypatch.setattr(cd.dr, "async_get", broken)
    assert cd.recent(fake_hass, T0)[0].name == "camera"


@pytest.mark.parametrize("shown,name", [("Drive", "Drive camera"), ("Garden Camera", "Garden Camera")])
def test_how_one_camera_is_named(cd, drive, shown, name):
    drive.states.set("camera.drive", "idle", friendly_name=shown)
    _fired(drive, "event.drive_detection", 0, "pet")
    assert cd.recent(drive, T0)[0].name == name


@pytest.mark.parametrize("left_out", ["camera.drive", "event.drive_detection"])
def test_an_excluded_camera_or_sensor_is_left_out(cd, drive, load, monkeypatch, left_out):
    _fired(drive, "event.drive_detection", 0, "pet")
    monkeypatch.setattr(load("entity_filter"), "is_excluded", lambda hass, eid: eid == left_out)
    assert _seen(cd, drive) == []


def test_a_camera_switched_off_in_nova_is_left_out(cd, drive, load, monkeypatch):
    _fired(drive, "event.drive_detection", 0, "pet")
    monkeypatch.setattr(load("camera"), "_disabled_cameras", lambda: {"camera.drive"})
    assert _seen(cd, drive) == []


def test_a_broken_registry_reports_nothing(cd, drive, monkeypatch):
    def broken(hass):
        raise RuntimeError("no registry")
    monkeypatch.setattr(cd.er, "async_get", broken)
    assert _seen(cd, drive) == []
