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


@pytest.fixture
def cd(load, monkeypatch):
    """The module, with a registry that tests fill through `cd.on_device`."""
    if "aiohttp" not in sys.modules:   # camera.py's backends import it
        monkeypatch.setitem(sys.modules, "aiohttp", ModuleType("aiohttp"))
    mod = load("camera_detections")
    entries = {}

    def on_device(device_id, *entity_ids, unique_ids=None):
        for eid in entity_ids:
            entries[eid] = SimpleNamespace(
                entity_id=eid, device_id=device_id,
                unique_id=(unique_ids or {}).get(eid, eid))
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
    ("binary_sensor.car_port_charging", {"device_class": "battery_charging"}, None),
])
def test_what_an_entity_says_was_seen(cd, fake_hass, eid, attrs, kind):
    assert cd.kind_of(fake_hass.states.set(eid, "on", **attrs)) == kind


def test_a_fresh_event_is_reported(cd, drive):
    _fired(drive, "event.drive_detection", 0.35, "pet")
    assert cd.recent(drive, T0) == [("camera.drive", "animal")]


def test_an_old_event_is_not(cd, drive):
    _fired(drive, "event.drive_detection", -3600, "person")
    assert cd.recent(drive, T0) == []


@pytest.mark.parametrize("state", ["unknown", "unavailable", "not a time", "2026-12-01T03:00:05"])
def test_an_event_with_no_usable_time_is_not(cd, drive, state):
    drive.states.set("event.drive_detection", state, event_type="person")
    assert cd.recent(drive, T0) == []


def test_a_sensor_that_turned_on_is_reported(cd, drive):
    drive.states.set("binary_sensor.drive_motion", "on", last_changed=_at(1), device_class="motion")
    assert cd.recent(drive, T0) == [("camera.drive", "motion")]


@pytest.mark.parametrize("state,changed", [("on", -3600), ("off", 1), ("unavailable", 1)])
def test_a_long_on_off_or_lost_sensor_is_not(cd, drive, state, changed):
    drive.states.set("binary_sensor.drive_motion", state, last_changed=_at(changed),
                     device_class="motion")
    assert cd.recent(drive, T0) == []


def test_the_most_telling_kind_wins_on_one_camera(cd, drive):
    drive.states.set("binary_sensor.drive_motion", "on", last_changed=_at(1), device_class="motion")
    _fired(drive, "event.drive_detection", 1, "vehicle")
    assert cd.recent(drive, T0) == [("camera.drive", "vehicle")]


def test_a_person_comes_before_an_animal(cd, drive):
    cd.on_device("dev2", "camera.garden", "event.garden_detection")
    drive.states.set("camera.garden", "idle")
    _fired(drive, "event.drive_detection", 0, "pet")
    _fired(drive, "event.garden_detection", 2, "person")
    assert cd.recent(drive, T0) == [("camera.garden", "person"), ("camera.drive", "animal")]


def test_one_report_per_device_from_its_main_lens(cd, drive):
    cd.on_device("dev1", "camera.drive", "camera.drive_wide",
                 unique_ids={"camera.drive": "x_zoom_lens", "camera.drive_wide": "x_main_lens"})
    drive.states.set("camera.drive_wide", "idle")
    _fired(drive, "event.drive_detection", 0, "pet")
    assert cd.recent(drive, T0) == [("camera.drive_wide", "animal")]


@pytest.mark.parametrize("left_out", ["camera.drive", "event.drive_detection"])
def test_an_excluded_camera_or_sensor_is_left_out(cd, drive, load, monkeypatch, left_out):
    _fired(drive, "event.drive_detection", 0, "pet")
    monkeypatch.setattr(load("entity_filter"), "is_excluded", lambda hass, eid: eid == left_out)
    assert cd.recent(drive, T0) == []


def test_a_camera_switched_off_in_nova_is_left_out(cd, drive, load, monkeypatch):
    _fired(drive, "event.drive_detection", 0, "pet")
    monkeypatch.setattr(load("camera"), "_disabled_cameras", lambda: {"camera.drive"})
    assert cd.recent(drive, T0) == []


def test_a_broken_registry_reports_nothing(cd, drive, monkeypatch):
    def broken(hass):
        raise RuntimeError("no registry")
    monkeypatch.setattr(cd.er, "async_get", broken)
    assert cd.recent(drive, T0) == []
