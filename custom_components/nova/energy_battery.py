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
