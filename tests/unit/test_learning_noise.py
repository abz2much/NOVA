"""What pattern learning leaves out (9.4.0): devices acting on their own
timer, Home Assistant's own housekeeping, and routines an automation already
carries out on that device. Each rule comes from a real case: a camera
spotlight on for 45 s after motion, the nightly backup, and an AC whose fan an
automation turns off at 07:00."""
import pytest


@pytest.fixture
def noise(load):
    return load("automation.noise")


@pytest.mark.parametrize("durations, timed", [
    ([45.0, 45.1, 44.9, 45.0, 45.2, 45.0], True),          # spotlight after motion
    ([45.0, 45.0, 45.0, 45.0, 900.0, 45.0], True),         # one manual override
    ([45.0, 45.0, 45.0, 45.0], False),                     # too few to tell
    ([60.0, 3600.0, 1200.0, 45.0, 7200.0, 300.0], False),  # a person's light
    ([600.0] * 6, False),                                  # long: a timer someone set
])
def test_a_device_on_its_own_timer(noise, durations, timed):
    assert noise.self_timed(durations) is timed


def test_on_spells_are_read_from_the_changes(noise):
    rows = [("on", 100.0), ("off", 145.0), ("on", 200.0), ("unavailable", 210.0),
            ("off", 300.0), ("on", 400.0)]
    assert noise.on_durations(rows) == [45.0, 10.0]


@pytest.mark.parametrize("entity_id, platform, housekeeping", [
    ("event.backup_automatic_backup", "backup", True),
    ("update.home_assistant_core_update", "hassio", True),
    ("light.kitchen", "hue", False),
])
def test_home_assistant_housekeeping(noise, entity_id, platform, housekeeping):
    assert noise.is_housekeeping(entity_id, platform) is housekeeping


AC_AUTOMATION = {
    "triggers": [{"trigger": "time", "at": "07:00:00", "id": "morning"},
                 {"trigger": "time", "at": "20:00:00"},
                 {"trigger": "numeric_state", "entity_id": "sensor.room_temp", "below": 18}],
    "actions": [{"choose": [{"conditions": [{"condition": "trigger", "id": "morning"}],
                             "sequence": [{"action": "fan.turn_off",
                                           "target": {"entity_id": "fan.room_ac"}}]}]}],
}


def test_an_automations_clock_times_and_targets(noise):
    assert noise.clock_minutes(AC_AUTOMATION) == [420, 1200]
    assert noise.targets(AC_AUTOMATION) == {"fan.room_ac"}


def test_schedules_reach_every_entity_on_the_device(noise):
    devices = {"fan.room_ac": "dev1", "climate.room_ac": "dev1", "light.hall": "dev2"}
    schedules = noise.schedules([AC_AUTOMATION], devices.get,
                                {"dev1": ["fan.room_ac", "climate.room_ac"]})
    assert schedules == {"fan.room_ac": [420, 1200], "climate.room_ac": [420, 1200]}


@pytest.mark.parametrize("hour, minute, carried_out", [
    (7, 0, True), (7, 25, True), (6, 40, True), (7, 45, False), (12, 0, False)])
def test_a_routine_an_automation_already_carries_out(noise, hour, minute, carried_out):
    schedules = {"climate.room_ac": [420]}
    assert noise.scheduled("climate.room_ac", hour, minute, schedules) is carried_out
    assert noise.scheduled("light.hall", hour, minute, schedules) is False


def _p(models, kind, entities, **details):
    return models.DetectedPattern(kind, f"{kind} {entities}", list(entities), 0.9, 20,
                                  details=details)


def test_noise_is_dropped_and_real_habits_kept(noise, load):
    models = load("automation.models")
    spotlight = _p(models, "time_routine", ["light.driveway"], hour=18, minute=50, state="on")
    backup = _p(models, "time_routine", ["event.backup_automatic_backup"], hour=5, minute=0,
                state="in_progress")
    ac = _p(models, "time_routine", ["climate.room_ac"], hour=7, minute=0, state="off")
    spot_seq = _p(models, "sequence", ["binary_sensor.drive_motion", "light.driveway"],
                  trigger={"entity": "binary_sensor.drive_motion", "state": "on"},
                  action={"entity": "light.driveway", "state": "on"})
    kitchen = _p(models, "time_routine", ["light.kitchen"], hour=7, minute=35, state="on")
    hall = _p(models, "sequence", ["binary_sensor.front_door", "light.hall"],
              trigger={"entity": "binary_sensor.front_door", "state": "on"},
              action={"entity": "light.hall", "state": "on"})
    kept, dropped = noise.drop_noise(
        [spotlight, backup, ac, spot_seq, kitchen, hall],
        housekeeping={"event.backup_automatic_backup"},
        self_timed_ids={"light.driveway"},
        schedule={"climate.room_ac": [420]})
    assert kept == [kitchen, hall]
    assert dropped == {"self_timed": 2, "housekeeping": 1, "automated": 1, "not_a_person": 0}


def test_only_what_a_person_operates_is_a_daily_habit(noise, load):
    """A sensor seeing people (motion, occupancy) or an alarm mode is not a
    habit to automate: "Fridge occupancy turns on around 19:05"."""
    models = load("automation.models")
    routines = load("cognitive.routines")
    fridge = _p(models, "time_routine", ["binary_sensor.fridge_occupancy"], hour=19, minute=5,
                state="on")
    guard = _p(models, "time_routine", ["alarm_control_panel.base"], hour=7, minute=0,
               state="home")
    lamp = _p(models, "time_routine", ["light.lamp"], hour=22, minute=0, state="off")
    kept, dropped = noise.drop_noise([fridge, guard, lamp], housekeeping=set(),
                                     self_timed_ids=set(), schedule={},
                                     is_person=routines.is_person_routine)
    assert kept == [lamp]
    assert dropped["not_a_person"] == 2


@pytest.mark.parametrize("key, value, found", [
    ("Driveway Light turns on", "around 18:50 most days", ("light.driveway", "on", 18, 50)),
    ("Back Base Guard Mode set to home", "around 07:00 most days",
     ("alarm_control_panel.base", "home", 7, 0)),
    ("Unknown Thing turns on", "around 07:00 most days", None),
    ('asks "lights off"', "usually around 22:00", None),
])
def test_a_stored_fact_names_its_routine(noise, key, value, found):
    by_name = {"Driveway Light": "light.driveway", "Back Base Guard Mode": "alarm_control_panel.base"}
    assert noise.routine_from_fact(key, value, by_name) == found


def test_a_stored_routine_names_its_entity(noise):
    assert noise.routine_from_key("light.driveway|on|18", '{"minute": 50}') == (
        "light.driveway", "on", 18, 50)
    assert noise.routine_from_key("cmd|lights off|22", None) is None


def test_a_shared_name_matches_no_entity(noise):
    """Two entities called "Kitchen Counter Light": a fact naming it must not
    be pinned on the wrong one."""
    by_name = noise.entities_by_name({"switch.counter": "Kitchen Counter Light",
                                      "device_tracker.counter": "Kitchen Counter Light",
                                      "light.hall": "Hall"})
    assert by_name == {"Hall": "light.hall"}
