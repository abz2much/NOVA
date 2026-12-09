"""The battery following the outlook. Pure: the outlook's advice and the
battery's reading in, the move it means now out.

The outlook already works out two moves (energy_outlook):
- Top up in the cheap window before a dull day: charge from the grid from
  the band's start to its end, or until the kWh it asked for are in.
- Hold the battery for the expensive hours: hold until they start.

The advice is shown only before its window, so the move is kept as a plan
until the window ends. Anything else is the battery's normal mode.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

NORMAL, CHARGE, HOLD = "normal", "charge", "hold"
MOVES = (NORMAL, CHARGE, HOLD)


def _at(value) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _active(plan: Optional[dict], now: datetime) -> bool:
    end = _at((plan or {}).get("end"))
    return end is not None and now < end


def plan_from_advice(plan: Optional[dict], advice: list, now: datetime) -> Optional[dict]:
    """The plan to follow: the current one until its window ends, else the
    first battery move in the outlook's advice."""
    if _active(plan, now):
        return plan
    for a in advice or []:
        kind = a.get("kind")
        if kind == "cheap_topup" and _at(a.get("when")) and _at(a.get("until")):
            return {"move": CHARGE, "start": a["when"], "end": a["until"],
                    "kwh": float(a.get("kwh") or 0), "from": None}
        hold_end = _at(a.get("when")) if kind == "battery_hold" else None
        if hold_end is not None and now < hold_end:
            return {"move": HOLD, "start": now.isoformat(), "end": a["when"],
                    "kwh": float(a.get("kwh") or 0), "from": None}
    return None


def move(plan: Optional[dict], now: datetime, stored_kwh: Optional[float]) -> tuple[str, str]:
    """(normal | charge | hold, the reason) for now."""
    if not plan or not _active(plan, now):
        return NORMAL, "no battery move is planned now"
    start = _at(plan.get("start"))
    if start is None or now < start:
        return NORMAL, "the planned move has not started"
    if plan["move"] == HOLD:
        return HOLD, f"power costs more from {_at(plan['end']):%H:%M}"
    began = plan.get("from")
    got = (stored_kwh or 0.0) - (float(began) if began is not None else (stored_kwh or 0.0))
    if plan.get("kwh") and got >= plan["kwh"]:
        return NORMAL, f"it has the {plan['kwh']:g} kWh from the cheap window"
    return CHARGE, f"the cheap window until {_at(plan['end']):%H:%M}, before a dull day"


def step(plan: Optional[dict], now: datetime, stored_kwh: Optional[float]
         ) -> tuple[Optional[dict], tuple[str, str]]:
    """The move now, and the plan to keep: a charge remembers what the
    battery held when it began; an ended plan is dropped."""
    if plan and not _active(plan, now):
        return None, (NORMAL, "the planned move is over")
    what = move(plan, now, stored_kwh)
    if plan and what[0] == CHARGE and plan.get("from") is None and stored_kwh is not None:
        plan = {**plan, "from": stored_kwh}
    return plan, what


_FOUND: dict = {"entity_id": ""}


def last_found() -> str:
    """The battery select the last look used ("" when none)."""
    return _FOUND["entity_id"]


async def find_select(hass) -> str:
    """The battery's mode select: the picked one, else the one select with
    "mode" in its id on the device of an Energy dashboard battery entity.
    "" when there is none or more than one. Never raises."""
    found = ""
    try:
        from . import energy_devices
        picked = str(energy_devices._cfg("energy_battery_select_entity", "") or "")
        if picked:
            found = picked
        else:
            from .solar import _read_prefs
            prefs = await _read_prefs(hass) or {}
            ids = [s.get(k) for s in prefs.get("energy_sources") or [] if s.get("type") == "battery"
                   for k in ("stat_soc", "stat_rate", "stat_energy_from", "stat_energy_to")]
            ents, _devs = energy_devices._registries(hass)
            devices = {energy_devices._device_id(ents, e) for e in ids if e}
            devices.discard(None)
            selects = sorted(e.entity_id for e in ents.entities.values()
                             if e.entity_id.startswith("select.") and "mode" in e.entity_id
                             and e.device_id in devices)
            found = selects[0] if len(selects) == 1 else ""
        if found and energy_devices.is_security_device(hass, found):
            found = ""              # never a select on a camera, alarm, lock or siren device
    except Exception:  # noqa: BLE001
        found = ""
    _FOUND["entity_id"] = found
    return found
