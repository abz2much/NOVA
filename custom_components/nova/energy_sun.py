"""What runs on spare sun, and when it stops. Pure: readings and settings
in, wanted changes with plain reasons out. No Home Assistant, no clock.

Spare sun is what goes to the grid, plus the battery's charging power for
a device that ranks above the battery. The priority list (hot water, the
heat pump and the battery) is walked from the top: a device starts when
the spare left covers what it draws, one device per look. A device that
cannot start leaves the sun to the next. Below its floor the battery
charges first, wherever it sits. Nothing starts on the battery.

A device Nova started stops when the house buys from the grid (the lowest
in the list first), when the panels make less than it draws (even if the
battery covers the gap), when the sun has gone, at its daily maximum, or
when it leaves Run on spare sun. Minimum run and pause times stop flicking; the
daily maximum ends a run even inside its minimum. A device its owner
turned on is never touched.

Run on spare sun, battery may help: above the battery's buffer, once
enough spare sun goes to the grid, the battery covers the rest, and a
short sun does not stop it. Finish overnight from the battery runs a
device at night while its daily minimum is owed, down to the floor.

Overnight, a device set to finish from cheap hours runs in a cheap band
while its daily minimum is still owed and the forecast sun still to come
cannot cover it. The day restarts at sunrise, so the
morning sun is a new day.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .energy_decide import Want

MIN_RUN_S = {"hot_water": 600, "heat_pump": 600}
MIN_PAUSE_S = {"hot_water": 300, "heat_pump": 300}
BUYING_W = 100.0      # importing more than this is buying from the grid
SUN_MODES = ("sun", "sun_battery")


@dataclass(frozen=True)
class SunDevice:
    kind: str
    entity_id: str
    mode: str
    available: bool
    running: bool          # Nova started it and it still runs
    owner_on: bool         # on, but not by Nova
    need_w: float          # what it needs to start
    draw_w: float          # what it draws now
    changed_ts: float      # when Nova last started or stopped it
    ran_s: float           # how long Nova ran it today
    min_s: float           # daily minimum, 0 = none
    max_s: float           # daily maximum, 0 = no limit
    overnight: str         # off | cheap
    can_run: bool          # e.g. a heat pump that is heating
    sun_ahead_s: float = 0.0   # forecast time with enough spare sun before the next sunset


@dataclass(frozen=True)
class SunView:
    now: float
    export_w: Optional[float]          # None: no grid reading
    import_w: Optional[float]
    battery_charge_w: Optional[float]  # None: no battery reading
    solar_w: Optional[float]
    battery_pct: Optional[float]
    floor_pct: float
    order: tuple
    day: bool
    cheap_now: bool
    devices: tuple
    buffer_pct: float = 50.0       # the battery helps only above this
    gate_w: float = 1200.0         # spare sun to the grid before it helps


def _kw(watts: float) -> str:
    return f"{watts / 1000:.1f} kW"


def _hours(seconds: float) -> str:
    return f"{seconds / 3600:g} h"


def _maxed(d: SunDevice) -> bool:
    return d.max_s > 0 and d.ran_s >= d.max_s


def _owed(d: SunDevice) -> bool:
    return d.min_s > 0 and d.ran_s < d.min_s


def _ran_enough(d: SunDevice, now: float) -> bool:
    return now - d.changed_ts >= MIN_RUN_S.get(d.kind, 600)


def _rested(d: SunDevice, now: float) -> bool:
    return now - d.changed_ts >= MIN_PAUSE_S.get(d.kind, 300)


def _battery_helps(view: SunView, d: SunDevice) -> bool:
    """Run on spare sun, battery may help: above the buffer, once enough
    spare sun goes to the grid (to start) or at all (to keep running)."""
    return (d.mode == "sun_battery" and view.battery_pct is not None
            and view.battery_pct >= view.buffer_pct)


def _battery_night(view: SunView, d: SunDevice) -> bool:
    return (d.overnight == "battery" and _owed(d) and view.battery_pct is not None
            and view.battery_pct >= view.floor_pct)


def _stop(d: SunDevice, reason: str) -> Want:
    return Want(d.kind, d.entity_id, "sun_stop", None, reason)


def _start(d: SunDevice, reason: str) -> Want:
    return Want(d.kind, d.entity_id, "sun_start", None, reason)


def _ranked(view: SunView) -> list:
    """The list order, battery first when it is below its floor; rows
    without a reading or a device are left out."""
    by_kind = {d.kind: d for d in view.devices}
    battery = view.battery_charge_w is not None or view.battery_pct is not None
    order = [k for k in view.order if k in by_kind or (k == "battery" and battery)]
    order += [k for k in by_kind if k not in order]
    low = view.battery_pct is not None and view.battery_pct < view.floor_pct
    if low and "battery" in order:
        order.remove("battery")
        order.insert(0, "battery")
    return order


def _forced_stops(view: SunView, running: list) -> list[Want]:
    out = []
    for d in running:
        if not d.available:
            continue
        if d.mode not in SUN_MODES or not d.can_run:
            out.append(_stop(d, "it is no longer set to run on spare sun"))
        elif _maxed(d):
            out.append(_stop(d, f"it has run its most for today ({_hours(d.max_s)})"))
        elif view.day and view.export_w is None:
            out.append(_stop(d, "the grid reading is missing"))
    return out


def _night_stops(view: SunView, running: list) -> list[Want]:
    out = []
    for d in running:
        cheap_run = d.overnight == "cheap" and view.cheap_now and _owed(d)
        if cheap_run or _battery_night(view, d) or not _ran_enough(d, view.now):
            continue
        why = {"cheap": "the cheap hours are over or it has run enough",
               "battery": "the battery is down to its floor or it has run enough"}
        out.append(_stop(d, why.get(d.overnight, "the sun has gone")))
    return out


def _buying_stop(view: SunView, running: list, order: list) -> list[Want]:
    if (view.import_w or 0.0) <= BUYING_W:
        return []
    # Only the lowest running device; inside its minimum run, nothing stops
    # this look (the last one started is usually the one that tipped it).
    lowest = next((r for kind in reversed(order) for r in running if r.kind == kind), None)
    if lowest is None or not _ran_enough(lowest, view.now):
        return []
    return [_stop(lowest, f"the house is buying {_kw(view.import_w or 0.0)} from the grid")]


def _short_sun_stop(view: SunView, running: list, order: list) -> list[Want]:
    """A device started on sun stops when the panels make less than it
    draws, even if the battery covers the gap and the grid reads 0 W."""
    if view.solar_w is None:
        return []
    for kind in reversed(order):
        d = next((r for r in running if r.kind == kind), None)
        if d is None or not _ran_enough(d, view.now):
            continue
        if _battery_helps(view, d):
            continue
        if view.solar_w < (d.draw_w or d.need_w):
            return [_stop(d, f"the sun makes {_kw(view.solar_w)}, less than it draws")]
    return []


def _may_start(d: SunDevice, now: float) -> bool:
    return (d.mode in SUN_MODES and d.available and d.can_run and not d.running
            and not d.owner_on and not _maxed(d) and _rested(d, now))


def _night_start(view: SunView, order: list, by_kind: dict) -> list[Want]:
    for kind in order:
        d = by_kind.get(kind)
        if d is not None and _battery_night(view, d) and _may_start(d, view.now):
            return [_start(d, f"the battery, to finish its {_hours(d.min_s)} for today")]
    if not view.cheap_now:
        return []
    for kind in order:
        d = by_kind.get(kind)
        # Only when the sun still to come cannot cover what is owed.
        if (d is not None and d.overnight == "cheap" and _owed(d) and _may_start(d, view.now)
                and d.sun_ahead_s < d.min_s - d.ran_s):
            return [_start(d, f"cheap hours, to finish its {_hours(d.min_s)} for today")]
    return []


def _day_start(view: SunView, order: list, by_kind: dict) -> list[Want]:
    export = view.export_w or 0.0
    if export <= 0:
        return []
    spare = export + max(view.battery_charge_w or 0.0, 0.0)
    for kind in order:
        if kind == "battery":
            spare -= max(view.battery_charge_w or 0.0, 0.0)
            continue
        d = by_kind.get(kind)
        if d is None or not _may_start(d, view.now):
            continue
        if spare >= d.need_w:
            return [_start(d, f"{_kw(export)} of spare sun is going to the grid")]
        if _battery_helps(view, d) and export >= view.gate_w:
            return [_start(d, f"{_kw(export)} of spare sun and the battery, above its "
                              f"{view.buffer_pct:g}% buffer")]
    return []


def decide_sun(view: SunView) -> list[Want]:
    """The wanted starts and stops now; [] when there is nothing to do."""
    order = _ranked(view)
    by_kind = {d.kind: d for d in view.devices if not d.owner_on}
    running = [d for d in view.devices if d.running and not d.owner_on]
    stops = _forced_stops(view, running)
    if stops:
        return stops
    if not view.day:
        return _night_stops(view, running) or _night_start(view, order, by_kind)
    stops = _buying_stop(view, running, order) or _short_sun_stop(view, running, order)
    return stops or _day_start(view, order, by_kind)
