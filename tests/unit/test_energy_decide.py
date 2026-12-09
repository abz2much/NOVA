"""What to ease at the grid peak (energy_decide.py). Pure: no Home
Assistant, no clock. One test per rule from the energy control design."""
import pytest

NOW = 10_000.0


@pytest.fixture
def ed(load):
    return load("energy_decide")


def _dev(ed, kind, **kw):
    base = dict(kind=kind, entity_id={"ev_charger": "number.garage_charger_current",
                                      "hot_water": "water_heater.tank",
                                      "heat_pump": "climate.heat_pump"}[kind],
                mode="peak", available=True, value=None, normal=None, temp_c=None,
                held=False, changed_ts=0.0, owner_changed=False, min_a=6.0,
                watts_per_step=0.0, draw_w=0.0)
    base.update(kw)
    return ed.DeviceView(**base)


def _charger(ed, amps=16.0, **kw):
    kw.setdefault("draw_w", amps * 230.0)
    return _dev(ed, "ev_charger", value=amps, watts_per_step=230.0, **kw)


def _tank(ed, **kw):
    kw.setdefault("value", 1.0)
    kw.setdefault("draw_w", 3000.0)
    kw.setdefault("temp_c", 55.0)
    return _dev(ed, "hot_water", **kw)


def _pump(ed, **kw):
    kw.setdefault("value", 21.0)
    kw.setdefault("draw_w", 1500.0)
    return _dev(ed, "heat_pump", **kw)


def _view(ed, *devices, house=9200.0, peak=8000.0, under_since=None):
    return ed.PeakView(house_w=house, peak_w=peak, now=NOW, under_since=under_since,
                       devices=tuple(devices), hot_water_min_c=48.0,
                       heat_pump_step_c=2.0, heat_pump_floor_c=16.0)


def test_over_the_peak_the_charger_is_turned_down_first(ed):
    wants = ed.decide_peak(_view(ed, _charger(ed), _tank(ed)))
    assert [(w.kind, w.action) for w in wants] == [("ev_charger", "set_current")]
    # 1200 W over at 230 W an amp: 6 amps down, 16 → 10
    assert wants[0].value == 10 and "over" in wants[0].reason


def test_the_charger_stops_at_its_minimum_then_the_next_device_helps(ed):
    wants = ed.decide_peak(_view(ed, _charger(ed, amps=8.0), _tank(ed), house=11000.0))
    assert [(w.kind, w.action) for w in wants][:1] == [("ev_charger", "pause")]
    assert ("hot_water", "pause") in [(w.kind, w.action) for w in wants]


def test_the_charger_pauses_only_below_its_minimum(ed):
    wants = ed.decide_peak(_view(ed, _charger(ed, amps=16.0), house=9000.0))
    assert wants[0].action == "set_current" and wants[0].value >= 6


def test_hot_water_is_not_paused_below_never_colder_than(ed):
    assert ed.decide_peak(_view(ed, _tank(ed, temp_c=40.0))) == []


def test_hot_water_pauses_when_warm_enough(ed):
    wants = ed.decide_peak(_view(ed, _tank(ed)))
    assert [(w.kind, w.action) for w in wants] == [("hot_water", "pause")]


def test_the_heat_pump_is_lowered_by_its_step(ed):
    wants = ed.decide_peak(_view(ed, _pump(ed, value=21.0)))
    assert [(w.kind, w.action, w.value) for w in wants] == [("heat_pump", "set_setpoint", 19.0)]


def test_the_heat_pump_never_goes_below_its_floor(ed):
    wants = ed.decide_peak(_view(ed, _pump(ed, value=17.0)))
    assert wants and wants[0].value == 16.0
    assert ed.decide_peak(_view(ed, _pump(ed, value=16.0))) == []


def test_too_little_to_ease_does_nothing(ed):
    # 5000 W over; a 230 W step from 7 A to 6 A and a pause from 6 A: well
    # under a quarter of the excess.
    view = _view(ed, _charger(ed, amps=4.0, min_a=6.0, draw_w=900.0), house=13000.0)
    assert ed.decide_peak(view) == []
    assert "quarter" in ed.last_reason(view)


def test_only_as_much_as_needed_is_eased(ed):
    wants = ed.decide_peak(_view(ed, _charger(ed), _tank(ed), _pump(ed), house=8500.0))
    assert [w.kind for w in wants] == ["ev_charger"]


def test_restore_waits_five_minutes_ten_percent_under(ed):
    held = _charger(ed, amps=10.0, held=True, normal=16.0, changed_ts=NOW - 900)
    early = _view(ed, held, house=7000.0, under_since=NOW - 299)
    assert ed.decide_peak(early) == []
    ready = _view(ed, held, house=7000.0, under_since=NOW - 300)
    (w,) = ed.decide_peak(ready)
    assert (w.kind, w.action, w.value) == ("ev_charger", "restore", 16.0)


def test_not_ten_percent_under_restores_nothing(ed):
    held = _charger(ed, amps=10.0, held=True, normal=16.0, changed_ts=NOW - 900)
    assert ed.decide_peak(_view(ed, held, house=7500.0, under_since=NOW - 900)) == []


def test_the_last_eased_is_restored_first_one_at_a_time(ed):
    first = _charger(ed, amps=10.0, held=True, normal=16.0, changed_ts=NOW - 900)
    last = _tank(ed, value=0.0, held=True, normal=1.0, changed_ts=NOW - 600)
    (w,) = ed.decide_peak(_view(ed, first, last, house=6000.0, under_since=NOW - 400))
    assert w.kind == "hot_water" and w.action == "restore"


def test_a_device_is_not_flicked_within_its_minimum_time(ed):
    # Hot water was put back 2 minutes ago: it stays on for its 10 minutes.
    recent = _tank(ed, changed_ts=NOW - 120)
    assert ed.decide_peak(_view(ed, recent)) == []
    # A paused tank stays off for its 5 minutes before it is put back.
    paused = _tank(ed, value=0.0, held=True, normal=1.0, changed_ts=NOW - 120)
    assert ed.decide_peak(_view(ed, paused, house=6000.0, under_since=NOW - 900)) == []


@pytest.mark.parametrize("change", [
    {"mode": "off"}, {"available": False}, {"owner_changed": True}])
def test_a_device_off_or_unavailable_or_owner_changed_is_left_alone(ed, change):
    assert ed.decide_peak(_view(ed, _tank(ed, **change))) == []


def test_no_meter_reading_decides_nothing(ed):
    held = _charger(ed, amps=10.0, held=True, normal=16.0, changed_ts=NOW - 900)
    assert ed.decide_peak(_view(ed, _charger(ed), house=None)) == []
    assert ed.decide_peak(_view(ed, held, house=None, under_since=NOW - 900)) == []


def test_under_the_peak_nothing_is_eased(ed):
    assert ed.decide_peak(_view(ed, _charger(ed), _tank(ed), house=7900.0)) == []


def test_a_held_charger_at_its_minimum_is_paused_if_still_over(ed):
    held = _charger(ed, amps=6.0, held=True, normal=16.0, changed_ts=NOW - 900)
    (w,) = ed.decide_peak(_view(ed, held, house=9000.0))
    assert (w.kind, w.action) == ("ev_charger", "pause")


def test_a_lowered_heat_pump_is_not_lowered_again(ed):
    held = _pump(ed, value=19.0, held=True, normal=21.0, changed_ts=NOW - 900)
    assert ed.decide_peak(_view(ed, held)) == []
