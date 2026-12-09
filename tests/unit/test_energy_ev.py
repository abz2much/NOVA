"""What the car charger should do now (energy_ev.py). Pure: one test per
rule from the step 4 design."""
import pytest

NOW = 100_000.0


@pytest.fixture
def ev(load):
    return load("energy_ev")


def _view(ev, **kw):
    base = dict(now=NOW, mode="ev_sun", plugged=True, charging=False, amps_now=0.0,
                draw_w=0.0, watts_per_amp=230.0, min_a=6.0, max_a=16.0,
                at_least_kwh=0.0, up_to_kwh=0.0, got_kwh=0.0,
                export_w=0.0, import_w=0.0, battery_pct=None, buffer_pct=50.0,
                gate_w=1200.0, battery_help=False, day=True, hours_left=10.0,
                tariff=False, cheap_now=False, high_now=False, cheap_hours_left=0.0,
                changed_ts=0.0, discharge_w=0.0, surplus_w=0.0)
    base.update(kw)
    return ev.EvView(**base)


def test_sun_sets_the_current_to_the_spare_sun(ev):
    want = ev.decide_ev(_view(ev, export_w=2300.0))
    assert want.amps == 10.0 and "solar" in want.reason


def test_what_the_car_draws_now_counts_as_spare(ev):
    want = ev.decide_ev(_view(ev, charging=True, amps_now=8.0, draw_w=1840.0, export_w=460.0))
    assert want.amps == 10.0


def test_the_current_stays_between_the_lowest_and_highest(ev):
    assert ev.decide_ev(_view(ev, export_w=9000.0)).amps == 16.0
    assert ev.decide_ev(_view(ev, export_w=1000.0)).amps == 0.0


def test_sun_idles_at_night_without_an_at_least(ev):
    assert ev.decide_ev(_view(ev, day=False)).amps == 0.0


def test_sun_charges_at_least_at_night_at_the_charge_by_current(ev):
    want = ev.decide_ev(_view(ev, day=False, at_least_kwh=10.0, got_kwh=2.0, hours_left=5.0))
    assert want.amps == pytest.approx(8000 / 5 / 230, abs=0.01) and "Ready by" in want.reason


def test_the_charge_by_current_is_never_under_the_lowest(ev):
    assert ev.decide_ev(_view(ev, day=False, at_least_kwh=2.0, hours_left=8.0)).amps == 6.0


def test_a_passed_charge_by_time_charges_at_the_highest(ev):
    assert ev.decide_ev(_view(ev, day=False, at_least_kwh=5.0, hours_left=0.0)).amps == 16.0


def test_up_to_stops_every_mode(ev):
    for mode in ("ev_sun", "ev_cheap", "ev_now"):
        want = ev.decide_ev(_view(ev, mode=mode, export_w=5000.0, up_to_kwh=20.0, got_kwh=20.0))
        assert want.amps == 0.0 and "maximum charge" in want.reason


def test_now_charges_at_the_highest(ev):
    assert ev.decide_ev(_view(ev, mode="ev_now", day=False)).amps == 16.0


def test_an_unplugged_car_is_left_alone(ev):
    assert ev.decide_ev(_view(ev, plugged=False, export_w=5000.0)) is None


@pytest.mark.parametrize("mode", ["off", "peak"])
def test_other_modes_are_left_alone(ev, mode):
    assert ev.decide_ev(_view(ev, mode=mode, export_w=5000.0)) is None


def test_cheap_charges_at_least_in_a_cheap_band(ev):
    want = ev.decide_ev(_view(ev, mode="ev_cheap", day=False, tariff=True, cheap_now=True,
                              at_least_kwh=10.0, cheap_hours_left=4.0))
    assert want.amps == 16.0 and "off-peak" in want.reason


def test_cheap_waits_for_the_cheap_bands_when_they_are_long_enough(ev):
    want = ev.decide_ev(_view(ev, mode="ev_cheap", day=False, tariff=True,
                              at_least_kwh=10.0, cheap_hours_left=4.0))
    assert want.amps == 0.0


def test_cheap_charges_at_the_lowest_now_when_the_cheap_bands_are_too_short(ev):
    want = ev.decide_ev(_view(ev, mode="ev_cheap", day=False, tariff=True, high_now=False,
                              at_least_kwh=20.0, cheap_hours_left=1.0))
    assert want.amps == 6.0 and "too short" in want.reason


def test_cheap_without_a_tariff_charges_at_the_charge_by_current(ev):
    want = ev.decide_ev(_view(ev, mode="ev_cheap", day=False, at_least_kwh=10.0, hours_left=5.0))
    assert want.amps == pytest.approx(10000 / 5 / 230, abs=0.01)


def test_cheap_by_day_takes_the_sun_when_it_gives_more(ev):
    want = ev.decide_ev(_view(ev, mode="ev_cheap", tariff=True, export_w=3000.0,
                              at_least_kwh=10.0, cheap_hours_left=1.0))
    assert want.amps == 13.0


def test_the_battery_helps_above_its_buffer_once_the_sun_gate_is_met(ev):
    helped = ev.decide_ev(_view(ev, surplus_w=1300.0, battery_help=True, battery_pct=70.0))
    assert helped.amps == 16.0 and "battery" in helped.reason
    for kw in ({"battery_pct": 40.0}, {"surplus_w": 1000.0}, {"battery_help": False}):
        args = dict(surplus_w=1300.0, battery_help=True, battery_pct=70.0)
        args.update(kw)
        assert ev.decide_ev(_view(ev, **args)).amps == 0.0, kw


def test_a_paused_charger_rests_before_starting_again(ev):
    assert ev.decide_ev(_view(ev, export_w=2300.0, changed_ts=NOW - 60)) is None


def test_a_started_charger_runs_its_minimum_before_pausing(ev):
    view = _view(ev, charging=True, amps_now=6.0, draw_w=1380.0, export_w=0.0,
                 import_w=800.0, changed_ts=NOW - 60)
    assert ev.decide_ev(view) is None


def test_up_to_pauses_even_inside_the_minimum_run(ev):
    view = _view(ev, charging=True, amps_now=10.0, up_to_kwh=5.0, got_kwh=5.0, changed_ts=NOW - 60)
    assert ev.decide_ev(view).amps == 0.0


def test_buying_from_the_grid_lowers_the_current(ev):
    view = _view(ev, charging=True, amps_now=10.0, draw_w=2300.0, import_w=460.0,
                 changed_ts=NOW - 900)
    assert ev.decide_ev(view).amps == 8.0


def test_the_battery_covering_the_car_is_not_spare_sun(ev):
    view = _view(ev, charging=True, amps_now=10.0, draw_w=2300.0, discharge_w=2300.0,
                 changed_ts=NOW - 900)
    assert ev.decide_ev(view).amps == 0.0


def test_with_help_the_gate_is_the_sun_over_the_house_not_the_export(ev):
    running = dict(charging=True, amps_now=16.0, draw_w=3680.0, discharge_w=1500.0,
                   battery_help=True, changed_ts=NOW - 900, surplus_w=2000.0)
    assert ev.decide_ev(_view(ev, battery_pct=70.0, **running)).amps == 16.0
    assert ev.decide_ev(_view(ev, battery_pct=45.0, **running)).amps < 16.0


def test_without_a_tariff_at_least_is_not_bought_by_day(ev):
    want = ev.decide_ev(_view(ev, mode="ev_cheap", day=True, at_least_kwh=10.0, hours_left=20.0))
    assert want.amps == 0.0


def test_no_grid_charge_starts_in_a_high_price_band(ev):
    short = dict(mode="ev_cheap", day=False, at_least_kwh=20.0, hours_left=8.0, tariff=True,
                 cheap_hours_left=1.0)
    assert ev.decide_ev(_view(ev, **short)).amps == 6.0
    assert ev.decide_ev(_view(ev, high_now=True, **short)).amps == 0.0


def test_battery_help_turns_down_by_what_is_bought_from_the_grid(ev):
    helping = dict(battery_help=True, battery_pct=70.0, surplus_w=1500.0, charging=True,
                   changed_ts=NOW - 900, max_a=32.0, draw_w=7360.0)
    want = ev.decide_ev(_view(ev, amps_now=32.0, import_w=2900.0, **helping))
    assert want.amps == 19.0 and "battery" in want.reason
    steady = ev.decide_ev(_view(ev, amps_now=19.0, import_w=0.0, **helping))
    assert steady is None or steady.amps == 19.0
    more = ev.decide_ev(_view(ev, amps_now=19.0, export_w=700.0, **helping))
    assert more.amps == 22.0
