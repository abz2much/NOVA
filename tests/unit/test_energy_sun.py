"""What runs on spare sun, and when it stops (energy_sun.py). Pure: no
Home Assistant, no clock. One test per rule from the step 3 design."""
import pytest

NOW = 100_000.0


@pytest.fixture
def es(load):
    return load("energy_sun")


def _dev(es, kind, **kw):
    base = dict(kind=kind, entity_id={"hot_water": "water_heater.tank",
                                      "heat_pump": "climate.heat_pump"}[kind],
                mode="sun", available=True, running=False, owner_on=False,
                need_w=2000.0, draw_w=0.0, changed_ts=0.0, ran_s=0.0, min_s=0.0,
                max_s=0.0, overnight="off", can_run=True, sun_ahead_s=0.0)
    base.update(kw)
    return es.SunDevice(**base)


def _view(es, *devices, export=2500.0, imp=0.0, charge=0.0, pct=80.0, day=True,
          cheap=False, order=("hot_water", "heat_pump", "battery"), solar=5000.0):
    return es.SunView(now=NOW, export_w=export, import_w=imp, battery_charge_w=charge, solar_w=solar,
                      battery_pct=pct, floor_pct=30.0, order=tuple(order), day=day,
                      cheap_now=cheap, devices=tuple(devices))


def _acts(wants):
    return [(w.kind, w.action) for w in wants]


def test_a_device_starts_when_spare_sun_covers_its_draw(es):
    wants = es.decide_sun(_view(es, _dev(es, "hot_water")))
    assert _acts(wants) == [("hot_water", "sun_start")]
    assert "2.5 kW" in wants[0].reason


def test_too_little_spare_sun_starts_nothing(es):
    assert es.decide_sun(_view(es, _dev(es, "hot_water"), export=1500.0)) == []


def test_only_one_device_starts_per_look(es):
    wants = es.decide_sun(_view(es, _dev(es, "hot_water"), _dev(es, "heat_pump"), export=9000.0))
    assert _acts(wants) == [("hot_water", "sun_start")]


def test_the_order_decides_who_goes_first(es):
    view = _view(es, _dev(es, "hot_water"), _dev(es, "heat_pump"),
                 order=("heat_pump", "hot_water", "battery"))
    assert _acts(es.decide_sun(view)) == [("heat_pump", "sun_start")]


def test_a_device_too_big_for_the_sun_leaves_it_to_the_next(es):
    view = _view(es, _dev(es, "hot_water", need_w=3000.0), _dev(es, "heat_pump", need_w=1000.0))
    assert _acts(es.decide_sun(view)) == [("heat_pump", "sun_start")]


def test_a_device_below_the_battery_waits_while_it_charges(es):
    view = _view(es, _dev(es, "hot_water"), export=500.0, charge=2000.0,
                 order=("battery", "hot_water", "heat_pump"))
    assert es.decide_sun(view) == []


def test_a_device_above_the_battery_may_use_its_charge(es):
    view = _view(es, _dev(es, "hot_water"), export=500.0, charge=2000.0,
                 order=("hot_water", "battery", "heat_pump"))
    assert _acts(es.decide_sun(view)) == [("hot_water", "sun_start")]


def test_below_the_floor_the_battery_charges_first_wherever_it_sits(es):
    view = _view(es, _dev(es, "hot_water"), export=500.0, charge=2000.0, pct=20.0,
                 order=("hot_water", "battery", "heat_pump"))
    assert es.decide_sun(view) == []


def test_never_starts_on_the_battery(es):
    assert es.decide_sun(_view(es, _dev(es, "hot_water"), export=0.0)) == []


def test_buying_from_the_grid_stops_the_lowest_running_device(es):
    view = _view(es, _dev(es, "hot_water", running=True, changed_ts=NOW - 900),
                 _dev(es, "heat_pump", running=True, changed_ts=NOW - 900),
                 export=0.0, imp=800.0)
    assert _acts(es.decide_sun(view)) == [("heat_pump", "sun_stop")]


def test_a_device_keeps_its_minimum_run(es):
    view = _view(es, _dev(es, "hot_water", running=True, changed_ts=NOW - 300),
                 export=0.0, imp=800.0)
    assert es.decide_sun(view) == []


def test_a_device_waits_its_minimum_pause_before_starting_again(es):
    assert es.decide_sun(_view(es, _dev(es, "hot_water", changed_ts=NOW - 120))) == []


def test_the_daily_maximum_stops_it_even_inside_its_minimum_run(es):
    view = _view(es, _dev(es, "hot_water", running=True, changed_ts=NOW - 60,
                          ran_s=7200.0, max_s=7200.0))
    wants = es.decide_sun(view)
    assert _acts(wants) == [("hot_water", "sun_stop")] and "most" in wants[0].reason


def test_the_daily_maximum_stops_a_new_start(es):
    assert es.decide_sun(_view(es, _dev(es, "hot_water", ran_s=3600.0, max_s=3600.0))) == []


def test_a_device_its_owner_turned_on_is_never_stopped_or_started(es):
    view = _view(es, _dev(es, "hot_water", owner_on=True), export=0.0, imp=3000.0)
    assert es.decide_sun(view) == []


@pytest.mark.parametrize("change", [{"mode": "peak"}, {"mode": "off"}, {"can_run": False}])
def test_a_running_device_no_longer_on_sun_is_stopped(es, change):
    view = _view(es, _dev(es, "hot_water", running=True, changed_ts=NOW - 60, **change))
    assert _acts(es.decide_sun(view)) == [("hot_water", "sun_stop")]


@pytest.mark.parametrize("change", [{"mode": "peak"}, {"available": False}, {"can_run": False}])
def test_a_device_not_on_sun_or_unable_is_not_started(es, change):
    assert es.decide_sun(_view(es, _dev(es, "hot_water", **change))) == []


def test_no_grid_reading_starts_nothing_and_stops_what_runs(es):
    view = _view(es, _dev(es, "hot_water", running=True, changed_ts=NOW - 900),
                 _dev(es, "heat_pump"), export=None, imp=None)
    assert _acts(es.decide_sun(view)) == [("hot_water", "sun_stop")]


def test_at_night_a_device_running_on_sun_stops(es):
    view = _view(es, _dev(es, "hot_water", running=True, changed_ts=NOW - 900),
                 day=False, export=0.0)
    assert _acts(es.decide_sun(view)) == [("hot_water", "sun_stop")]


def test_cheap_hours_finish_what_is_owed_overnight(es):
    owed = _dev(es, "hot_water", overnight="cheap", min_s=7200.0, ran_s=3600.0)
    wants = es.decide_sun(_view(es, owed, day=False, export=0.0, cheap=True))
    assert _acts(wants) == [("hot_water", "sun_start")] and "cheap" in wants[0].reason
    assert es.decide_sun(_view(es, owed, day=False, export=0.0, cheap=False)) == []
    met = _dev(es, "hot_water", overnight="cheap", min_s=3600.0, ran_s=3600.0)
    assert es.decide_sun(_view(es, met, day=False, export=0.0, cheap=True)) == []
    off = _dev(es, "hot_water", min_s=7200.0, ran_s=0.0)
    assert es.decide_sun(_view(es, off, day=False, export=0.0, cheap=True)) == []


def test_a_cheap_hours_run_stops_when_the_cheap_hours_end_or_it_is_done(es):
    running = dict(overnight="cheap", running=True, changed_ts=NOW - 900, min_s=7200.0)
    keep = _view(es, _dev(es, "hot_water", ran_s=3600.0, **running), day=False, export=0.0, cheap=True)
    assert es.decide_sun(keep) == []
    dear = _view(es, _dev(es, "hot_water", ran_s=3600.0, **running), day=False, export=0.0)
    assert _acts(es.decide_sun(dear)) == [("hot_water", "sun_stop")]
    done = _view(es, _dev(es, "hot_water", ran_s=7200.0, **running), day=False, export=0.0, cheap=True)
    assert _acts(es.decide_sun(done)) == [("hot_water", "sun_stop")]


def test_no_battery_reading_means_no_battery_row(es):
    view = _view(es, _dev(es, "hot_water"), charge=None, pct=None,
                 order=("battery", "hot_water", "heat_pump"))
    assert _acts(es.decide_sun(view)) == [("hot_water", "sun_start")]


def test_buying_waits_for_the_lowest_device_rather_than_stopping_a_higher_one(es):
    view = _view(es, _dev(es, "hot_water", running=True, changed_ts=NOW - 900),
                 _dev(es, "heat_pump", running=True, changed_ts=NOW - 120),
                 export=0.0, imp=800.0)
    assert es.decide_sun(view) == []


def test_a_device_stops_when_the_sun_makes_less_than_it_draws(es):
    view = _view(es, _dev(es, "hot_water", running=True, changed_ts=NOW - 900, draw_w=2000.0),
                 export=0.0, imp=0.0, solar=1200.0)
    wants = es.decide_sun(view)
    assert _acts(wants) == [("hot_water", "sun_stop")] and "less" in wants[0].reason


def test_with_the_battery_covering_a_gap_it_runs_on_while_the_sun_covers_its_draw(es):
    view = _view(es, _dev(es, "hot_water", running=True, changed_ts=NOW - 900, draw_w=2000.0),
                 export=0.0, imp=0.0, solar=2400.0)
    assert es.decide_sun(view) == []


def test_cheap_hours_wait_when_the_sun_ahead_can_cover_what_is_owed(es):
    owed = dict(overnight="cheap", min_s=7200.0, ran_s=3600.0)
    covered = _dev(es, "hot_water", sun_ahead_s=3600.0, **owed)
    assert es.decide_sun(_view(es, covered, day=False, export=0.0, cheap=True)) == []
    short = _dev(es, "hot_water", sun_ahead_s=1800.0, **owed)
    assert _acts(es.decide_sun(_view(es, short, day=False, export=0.0, cheap=True))) == [
        ("hot_water", "sun_start")]


# ── step 4: battery help and Finish overnight from Battery ──────────────────

def test_battery_may_help_start_a_load_above_its_buffer_once_the_gate_is_met(es):
    dev = _dev(es, "hot_water", mode="sun_battery", need_w=3000.0)
    wants = es.decide_sun(_view(es, dev, export=1300.0, pct=70.0))
    assert _acts(wants) == [("hot_water", "sun_start")] and "battery" in wants[0].reason
    assert es.decide_sun(_view(es, dev, export=1300.0, pct=40.0)) == []
    assert es.decide_sun(_view(es, dev, export=1000.0, pct=70.0)) == []
    plain = _dev(es, "hot_water", need_w=3000.0)
    assert es.decide_sun(_view(es, plain, export=1300.0, pct=70.0)) == []


def test_with_battery_help_a_short_sun_does_not_stop_it_above_the_buffer(es):
    running = dict(mode="sun_battery", running=True, changed_ts=NOW - 900, draw_w=3000.0)
    above = _view(es, _dev(es, "hot_water", **running), export=0.0, solar=1500.0, pct=70.0)
    assert es.decide_sun(above) == []
    below = _view(es, _dev(es, "hot_water", **running), export=0.0, solar=1500.0, pct=45.0)
    assert _acts(es.decide_sun(below)) == [("hot_water", "sun_stop")]


def test_battery_finishes_what_is_owed_overnight_down_to_the_floor(es):
    owed = dict(overnight="battery", min_s=7200.0, ran_s=3600.0)
    start = es.decide_sun(_view(es, _dev(es, "hot_water", **owed), day=False, export=0.0, pct=60.0))
    assert _acts(start) == [("hot_water", "sun_start")] and "battery" in start[0].reason
    assert es.decide_sun(_view(es, _dev(es, "hot_water", **owed), day=False, export=0.0, pct=25.0)) == []
    run = dict(owed, running=True, changed_ts=NOW - 900)
    assert es.decide_sun(_view(es, _dev(es, "hot_water", **run), day=False, export=0.0, pct=60.0)) == []
    assert _acts(es.decide_sun(_view(es, _dev(es, "hot_water", **run), day=False, export=0.0,
                                     pct=29.0))) == [("hot_water", "sun_stop")]
