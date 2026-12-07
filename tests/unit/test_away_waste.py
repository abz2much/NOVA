"""Lights left on while everyone is out (9.4.1): the waste Nova suggests an
automation for, "turn these off when everyone leaves"."""
from datetime import datetime, timedelta

import pytest


@pytest.fixture
def waste(load):
    return load("automation.waste")


PEOPLE = ["person.ann", "person.ben"]


def _day(day, *, hall_off_after=None, kitchen_on=True, ben_stays=False):
    """Both people leave at 09:00; the hall light was on, the kitchen light
    maybe. Optionally someone turns the hall off a few minutes later."""
    start = datetime(2026, 11, 1, 8, 0) + timedelta(days=day)
    rows = [("light.hall", "on", start)]
    if kitchen_on:
        rows.append(("light.kitchen", "on", start + timedelta(minutes=1)))
    leave = start + timedelta(hours=1)
    rows.append(("person.ann", "not_home", leave))
    if not ben_stays:
        rows.append(("person.ben", "not_home", leave + timedelta(minutes=2)))
    if hall_off_after is not None:
        rows.append(("light.hall", "off", leave + timedelta(minutes=hall_off_after)))
    back = leave + timedelta(hours=4)
    rows += [("person.ann", "home", back), ("person.ben", "home", back),
             ("light.hall", "off", back + timedelta(hours=8)),
             ("light.kitchen", "off", back + timedelta(hours=8))]
    return rows


def _rows(*days):
    return sorted((r for d in days for r in d), key=lambda r: r[2])


def test_lights_still_on_ten_minutes_after_everyone_left(waste):
    rows = _rows(*[_day(d) for d in range(6)])
    away: set = set()
    found = waste.left_on_while_away(rows, PEOPLE, away_days=away)
    assert len(away) == 6
    assert {e: len(days) for e, days in found.items()} == {"light.hall": 6, "light.kitchen": 6}


def test_a_light_switched_off_soon_after_leaving_is_not_waste(waste):
    rows = _rows(*[_day(d, hall_off_after=5) for d in range(6)])
    assert set(waste.left_on_while_away(rows, PEOPLE)) == {"light.kitchen"}


def test_nothing_is_waste_while_someone_is_home(waste):
    rows = _rows(*[_day(d, ben_stays=True) for d in range(6)])
    assert waste.left_on_while_away(rows, PEOPLE) == {}


def test_the_pattern_needs_enough_days_and_names_the_lights(waste, load):
    models = load("automation.models")
    few = waste.away_pattern({"light.hall": {1, 2, 3, 4}}, away_days=10, model=models)
    assert few is None
    pattern = waste.away_pattern({"light.hall": set(range(6)), "light.kitchen": {1, 2}},
                                 away_days=10, model=models)
    assert pattern.pattern_type == "away_waste"
    assert pattern.entity_ids == ["light.hall"]
    assert pattern.details["days"] == {"light.hall": 6}
    assert pattern.confidence == pytest.approx(0.74)   # 0.5 + 0.04 a day


def test_the_automation_turns_them_off_ten_minutes_after_everyone_leaves(load):
    import json
    models, suggestions = load("automation.models"), load("automation.suggestions")
    pattern = models.DetectedPattern("away_waste", "x", ["light.hall", "switch.heater"], 0.6, 6,
                                     details={"days": {"light.hall": 6, "switch.heater": 5}})
    auto = json.loads(suggestions.generate_automation(pattern))
    assert auto["trigger"] == [{"trigger": "state", "entity_id": "zone.home", "to": "0",
                                "for": {"minutes": 10}}]
    assert auto["action"] == [
        {"action": "light.turn_off", "target": {"entity_id": ["light.hall"]}},
        {"action": "switch.turn_off", "target": {"entity_id": ["switch.heater"]}}]
    assert suggestions.normalize_suggestion_automation(json.dumps(auto))["installable"]
    assert suggestions.suggestion_identity("away_waste", ["light.hall"], {}) == ("away_waste",)


def test_an_unknown_person_is_not_away(waste):
    """A person whose tracker reports unknown is not known to be out."""
    rows = _rows(*[_day(d) for d in range(6)])
    rows = [(e, "unknown" if (e == "person.ben" and s == "not_home") else s, t)
            for e, s, t in rows]
    assert waste.left_on_while_away(rows, PEOPLE) == {}


def test_switches_are_never_waste(waste):
    """A switch can be a camera, siren or freezer plug left on on purpose."""
    rows = _rows(*[_day(d) for d in range(6)])
    rows = [("switch.camera_detection" if e == "light.kitchen" else e, s, t) for e, s, t in rows]
    assert set(waste.left_on_while_away(rows, PEOPLE)) == {"light.hall"}


def test_only_people_with_a_tracker_count(load, monkeypatch):
    """Like zone.home: a person with no tracker (a child, a dashboard user)
    never counts, so the house can still be empty."""
    from fakes import FakeEntityRegistry, FakeHass
    import homeassistant.helpers.entity_registry as er_mod
    monkeypatch.setattr(er_mod, "async_get", lambda hass: FakeEntityRegistry())
    pa = load("automation.patterns")
    hass = FakeHass()
    hass.states.set("person.ann", "home", device_trackers=["device_tracker.ann_phone"])
    hass.states.set("person.kid", "unknown", device_trackers=[])
    hass.states.async_set("light.downstairs", "on", {"entity_id": ["light.hall", "light.kitchen"]})
    ctx = pa.PatternAnalyzer._noise_context(hass)
    assert ctx["people"] == ["person.ann"]
    assert ctx["light_groups"] == {"light.downstairs"}


def test_zone_home_at_zero_is_everyone_out(waste):
    """The same signal the suggested automation triggers on."""
    rows = []
    for d in range(6):
        start = datetime(2026, 11, 1, 8, 0) + timedelta(days=d)
        rows += [("light.hall", "on", start), ("zone.home", "0", start + timedelta(hours=1)),
                 ("zone.home", "2", start + timedelta(hours=5)),
                 ("light.hall", "off", start + timedelta(hours=14))]
    assert {e: len(v) for e, v in waste.left_on_while_away(rows, ["zone.home"]).items()} == {
        "light.hall": 6}

