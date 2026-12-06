"""The doorbell wait: after a press, Nova may speak only between one and three
minutes later, once, when a person is still seen."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
CAM = "camera.porch"


@pytest.fixture(autouse=True)
def _mod(load):
    global GIVE_UP_S, WAIT_S, DoorbellWait, Visit
    mod = load("doorbell_wait")
    GIVE_UP_S, WAIT_S, DoorbellWait, Visit = (
        mod.GIVE_UP_S, mod.WAIT_S, mod.DoorbellWait, mod.Visit)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def test_the_times_are_one_and_three_minutes():
    assert (WAIT_S, GIVE_UP_S) == (60.0, 180.0)


@pytest.mark.parametrize("seconds, announced", [
    (59.9, False), (60, True), (120, True), (180, True), (180.1, False),
])
def test_sighting_window(seconds, announced):
    wait = DoorbellWait()
    wait.press(CAM, at(0))
    visit = wait.sighting(CAM, at(seconds))
    assert (visit == Visit(CAM, at(0), "")) is announced


def test_early_sighting_does_not_end_the_wait():
    wait = DoorbellWait()
    wait.press(CAM, at(0))
    assert wait.sighting(CAM, at(30)) is None
    assert wait.sighting(CAM, at(70)) == Visit(CAM, at(0), "")


def test_a_late_sighting_ends_the_wait():
    wait = DoorbellWait()
    wait.press(CAM, at(0))
    assert wait.sighting(CAM, at(200)) is None
    assert wait.sighting(CAM, at(200)) is None
    wait.press(CAM, at(300))
    assert wait.sighting(CAM, at(370)) == Visit(CAM, at(300), "")


def test_second_press_restarts_the_minute():
    wait = DoorbellWait()
    wait.press(CAM, at(0))
    wait.press(CAM, at(50))
    assert wait.sighting(CAM, at(70)) is None
    assert wait.sighting(CAM, at(110)) == Visit(CAM, at(50), "")


def test_one_announcement_per_wait():
    wait = DoorbellWait()
    wait.press(CAM, at(0))
    assert wait.sighting(CAM, at(70)) is not None
    assert wait.sighting(CAM, at(75)) is None


def test_no_press_means_no_visit():
    assert DoorbellWait().sighting(CAM, at(70)) is None


def test_cancel_ends_the_wait():
    wait = DoorbellWait()
    wait.press(CAM, at(0))
    wait.cancel(CAM)
    wait.cancel("camera.other")
    assert wait.sighting(CAM, at(70)) is None


@pytest.mark.parametrize("press_name, seen, expected", [
    ("Alex", [], "Alex"),
    ("", ["Alex"], "Alex"),
    ("", ["Alex", "Sam"], "Sam"),
    ("Alex", [""], "Alex"),
])
def test_name_from_press_or_from_a_detection(press_name, seen, expected):
    wait = DoorbellWait()
    wait.press(CAM, at(0), press_name)
    for name in seen:
        wait.name_seen(CAM, name)
    assert wait.sighting(CAM, at(70)).name == expected


def test_a_name_seen_with_no_wait_is_dropped():
    wait = DoorbellWait()
    wait.name_seen(CAM, "Alex")
    wait.press(CAM, at(0))
    assert wait.sighting(CAM, at(70)).name == ""


def test_a_new_press_without_a_name_keeps_the_name_already_seen():
    wait = DoorbellWait()
    wait.press(CAM, at(0), "Alex")
    wait.press(CAM, at(30))
    assert wait.sighting(CAM, at(95)) == Visit(CAM, at(30), "Alex")


def test_cameras_wait_separately():
    wait = DoorbellWait()
    wait.press(CAM, at(0))
    wait.press("camera.back", at(40))
    assert wait.sighting("camera.back", at(70)) is None
    assert wait.sighting(CAM, at(70)) == Visit(CAM, at(0), "")
