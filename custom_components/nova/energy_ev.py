"""What the car charger should do now. Pure: readings and settings in, the
wanted current (0 = paused) with a plain reason out. No Home Assistant,
no clock.

The modes:
- Sun: spare sun only. The current follows the spare sun between the
  lowest and highest current; below the lowest it pauses. At night it
  idles, unless At least is set: then it charges to it from the grid at
  the current that makes the Charge by time.
- Sun + cheap hours: the sun by day as Sun. At least comes from the grid
  in the cheap price bands before Charge by; if those are too short, it
  charges at the lowest current now. Without a tariff with price levels,
  at the Charge by current.
- Now: the highest current.

Up to stops every mode. When the battery may help, it does so above its
Buffer once the sun makes enough more than the house uses (without the
car): the car then gets the highest current and the battery covers the
rest. Otherwise what the battery gives is never counted as spare sun. Minimum run and pause
times stop flicking; reaching Up to ends a charge at once.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

EV_MODES = ("ev_sun", "ev_cheap", "ev_now")
MIN_RUN_S = 300
MIN_PAUSE_S = 300


@dataclass(frozen=True)
class EvView:
    now: float
    mode: str
    plugged: Optional[bool]      # None: no plugged-in sensor
    charging: bool               # the charger is on and set above 0 A
    amps_now: float
    draw_w: float                # what the car draws now
    watts_per_amp: float
    min_a: float
    max_a: float
    at_least_kwh: float          # 0 = none
    up_to_kwh: float             # 0 = none
    got_kwh: float               # this plug-in
    export_w: float
    import_w: float
    battery_pct: Optional[float]
    buffer_pct: float
    gate_w: float
    battery_help: bool
    day: bool
    hours_left: float            # until Charge by
    tariff: bool                 # a tariff with price levels
    cheap_now: bool
    high_now: bool
    cheap_hours_left: float      # cheap band hours before Charge by
    changed_ts: float            # when Nova last started or paused it
    discharge_w: float = 0.0     # what the battery gives now
    surplus_w: float = 0.0       # solar less the house's use without the car


@dataclass(frozen=True)
class EvWant:
    amps: float
    reason: str


def _kw(watts: float) -> str:
    return f"{watts / 1000:.1f} kW"


BUYING_W = 100.0     # more than this from the grid is buying


def _sun(v: EvView) -> tuple[float, str]:
    if not v.day:
        return 0.0, ""
    if (v.battery_help and v.battery_pct is not None and v.battery_pct >= v.buffer_pct
            and v.surplus_w >= v.gate_w):
        why = f"spare sun and the battery, above its {v.buffer_pct:g}% buffer"
        if not v.charging or v.watts_per_amp <= 0:
            return v.max_a, why
        # The battery covers what it can: turn down by what is bought from
        # the grid, and up only by what still goes to it.
        if v.import_w > BUYING_W:
            helped = float(math.floor(v.amps_now - v.import_w / v.watts_per_amp))
        else:
            helped = float(math.floor(v.amps_now + v.export_w / v.watts_per_amp))
        if helped >= v.min_a:
            return min(helped, v.max_a), why
    # What the battery gives the house is not spare sun.
    spare = v.export_w - v.import_w - v.discharge_w + (v.draw_w if v.charging else 0.0)
    amps = math.floor(spare / v.watts_per_amp) if v.watts_per_amp > 0 else 0.0
    if amps < v.min_a:
        return 0.0, ""
    return min(float(amps), v.max_a), f"{_kw(max(spare, 0.0))} of spare sun"


def _by_charge_by(v: EvView, owed: float) -> float:
    if v.hours_left <= 0 or v.watts_per_amp <= 0:
        return v.max_a
    amps = owed * 1000 / v.hours_left / v.watts_per_amp
    return round(min(max(amps, v.min_a), v.max_a), 2)


def _floor(v: EvView) -> tuple[float, str]:
    owed = v.at_least_kwh - v.got_kwh
    if owed <= 0:
        return 0.0, ""
    if v.mode == "ev_sun":
        if v.day:
            return 0.0, ""
        return _by_charge_by(v, owed), f"to reach At least ({v.at_least_kwh:g} kWh) by Charge by"
    if not v.tariff:
        # Without price levels, no grid charge by day; the night makes Charge by.
        if v.day:
            return 0.0, ""
        return _by_charge_by(v, owed), f"to reach At least ({v.at_least_kwh:g} kWh) by Charge by"
    if v.cheap_now:
        return v.max_a, f"cheap hours, to reach At least ({v.at_least_kwh:g} kWh)"
    if v.high_now and not v.charging:
        return 0.0, ""              # no grid charge starts in a high price band
    if v.cheap_hours_left * v.max_a * v.watts_per_amp / 1000 < owed:
        return v.min_a, "the cheap hours before Charge by are too short for At least"
    return 0.0, ""


def decide_ev(v: EvView) -> Optional[EvWant]:
    """The wanted current now, or None to leave the charger as it is."""
    if v.mode not in EV_MODES or v.plugged is False:
        return None
    if v.up_to_kwh > 0 and v.got_kwh >= v.up_to_kwh:
        return EvWant(0.0, f"it has its Up to ({v.up_to_kwh:g} kWh)")
    if v.mode == "ev_now":
        amps, reason = v.max_a, "Now: full speed"
    else:
        sun, sun_why = _sun(v)
        floor, floor_why = _floor(v)
        amps, reason = (sun, sun_why) if sun >= floor else (floor, floor_why)
    if amps > 0 and not v.charging and v.now - v.changed_ts < MIN_PAUSE_S:
        return None
    if amps <= 0 and v.charging and v.now - v.changed_ts < MIN_RUN_S:
        return None
    if amps <= 0:
        return EvWant(0.0, "there is not enough spare sun" if v.day else "waiting")
    return EvWant(amps, reason)
