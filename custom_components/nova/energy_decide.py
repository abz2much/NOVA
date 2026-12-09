"""What to ease when the house goes over the grid peak, and when to put it
back. Pure: readings and settings in, wanted states with plain reasons out.
No Home Assistant and no clock, so every rule has its own test.

Order (cheapest to the household first): the EV charger is turned down to
its minimum, then paused; then hot water is paused, unless the tank is
below its "never colder than" temperature; then the heat pump's setpoint is
lowered by its step, never below its floor. Only as much is eased as covers
the excess. If everything that may be eased covers less than a quarter of
the excess, nothing is eased.

Things are put back once the house has been 10% under the peak for five
minutes, the last eased first, one device per decision. Minimum on and off
times keep a device from being flicked. Only devices in mode ``peak`` that
are available and not just changed by their owner take part.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

RESTORE_UNDER = 0.9
RESTORE_AFTER_S = 300
MIN_SHARE = 0.25
MIN_ON_S = {"ev_charger": 300, "hot_water": 600, "heat_pump": 600}
MIN_OFF_S = {"ev_charger": 300, "hot_water": 300, "heat_pump": 300}
_ORDER = ("ev_charger", "hot_water", "heat_pump")


@dataclass(frozen=True)
class DeviceView:
    kind: str
    entity_id: str
    mode: str
    available: bool
    value: Optional[float]       # amps, setpoint °C, or 1/0 for on/off
    normal: Optional[float]      # its value before Nova eased it
    temp_c: Optional[float]
    held: bool
    changed_ts: float
    owner_changed: bool
    min_a: float = 6.0
    watts_per_step: float = 0.0  # a charger's watts per amp
    draw_w: float = 0.0          # what it draws now


@dataclass(frozen=True)
class PeakView:
    house_w: Optional[float]
    peak_w: float
    now: float
    under_since: Optional[float]
    devices: tuple
    hot_water_min_c: float
    heat_pump_step_c: float
    heat_pump_floor_c: float


@dataclass(frozen=True)
class Want:
    kind: str
    entity_id: str
    action: str                  # set_current | pause | set_setpoint | restore
    value: Optional[float]
    reason: str


def _takes_part(d: DeviceView) -> bool:
    return d.mode == "peak" and d.available and not d.owner_changed


def _settled(d: DeviceView, now: float, table: dict) -> bool:
    return now - d.changed_ts >= table.get(d.kind, 300)


def _kw(watts: float) -> str:
    return f"{watts / 1000:.1f} kW"


def _offers(view: PeakView, excess: float) -> list[tuple[Want, float]]:
    """Each ease a device could make now, in order, with what it saves.
    The charger offers a turn down first, then a pause."""
    reason = f"the house is at {_kw(view.house_w or 0)}, over your {_kw(view.peak_w)} peak"
    by_kind = {d.kind: d for d in view.devices if _takes_part(d)}
    out: list[tuple[Want, float]] = []
    for kind in _ORDER:
        d = by_kind.get(kind)
        if d is None or d.value is None or not _settled(d, view.now, MIN_ON_S):
            continue
        if kind == "ev_charger":
            if d.value <= 0:
                continue
            step_w = d.watts_per_step or 230.0
            room_a = max(d.value - d.min_a, 0.0)
            if room_a > 0:
                need_a = math.ceil(excess / step_w)
                down = min(room_a, need_a)
                target = d.value - down
                out.append((Want(kind, d.entity_id, "set_current", float(target), reason),
                            down * step_w))
                if need_a <= room_a:
                    continue
                excess -= down * step_w
            out.append((Want(kind, d.entity_id, "pause", 0.0, reason),
                        (d.draw_w or d.value * step_w) - room_a * step_w))
        elif kind == "hot_water":
            if d.value <= 0 or d.draw_w <= 0:
                continue
            if d.temp_c is not None and d.temp_c < view.hot_water_min_c:
                continue
            out.append((Want(kind, d.entity_id, "pause", 0.0, reason), d.draw_w))
        elif kind == "heat_pump":
            if d.held:
                continue
            target = max(d.value - view.heat_pump_step_c, view.heat_pump_floor_c)
            if target >= d.value or d.draw_w <= 0:
                continue
            out.append((Want(kind, d.entity_id, "set_setpoint", target, reason), d.draw_w))
    return out


def _ease(view: PeakView) -> tuple[list[Want], str]:
    excess = (view.house_w or 0) - view.peak_w
    offers = _offers(view, excess)
    total = sum(saving for _w, saving in offers)
    if total < MIN_SHARE * excess:
        return [], (f"Not easing: what may be eased ({_kw(total)}) covers less than a "
                    f"quarter of the {_kw(excess)} over the peak.")
    wants: list[Want] = []
    covered = 0.0
    for want, saving in offers:
        if covered >= excess:
            break
        # A charger turn down and its pause are one device: a pause replaces
        # the turn down when both are needed.
        if want.action == "pause" and wants and wants[-1].kind == want.kind:
            wants.pop()
        wants.append(want)
        covered += saving
    return wants, ""


def _restore(view: PeakView) -> list[Want]:
    held = [d for d in view.devices
            if d.held and d.available and not d.owner_changed and d.normal is not None]
    if not held:
        return []
    last = max(held, key=lambda d: d.changed_ts)
    if not _settled(last, view.now, MIN_OFF_S):
        return []
    return [Want(last.kind, last.entity_id, "restore", last.normal,
                 f"the house has been under your {_kw(view.peak_w)} peak for five minutes")]


def decide_peak(view: PeakView) -> list[Want]:
    """The wanted changes now; [] when there is nothing to do."""
    if view.house_w is None:
        return []
    if view.house_w > view.peak_w:
        return _ease(view)[0]
    if (view.house_w <= view.peak_w * RESTORE_UNDER and view.under_since is not None
            and view.now - view.under_since >= RESTORE_AFTER_S):
        return _restore(view)
    return []


def last_reason(view: PeakView) -> str:
    """Why decide_peak eased nothing while over the peak, or ""."""
    if view.house_w is None or view.house_w <= view.peak_w:
        return ""
    return _ease(view)[1]
