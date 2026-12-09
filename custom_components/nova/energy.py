"""Whole house energy: how much the home is drawing and what to say about it.

appliance_monitor.py finds the whole home meter. This module reads the
live draw against a peak the user sets, gives one line of advice, and
passes on the energy outlook's advice (energy_outlook.py) through the
proactive tick.

It holds the control level (``energy_agency``: advisory, opt_in or
autonomous). Nothing here switches a device: easing the peak is
energy_control.py's tick, and the only code that changes an energy device
is energy_act.py.

No public function raises.
"""
from __future__ import annotations

import logging
import time
from typing import Optional

_LOGGER = logging.getLogger(__name__)

# How far Nova may go with the energy devices, lowest first.
AGENCY_ADVISORY, AGENCY_OPT_IN, AGENCY_AUTONOMOUS = "advisory", "opt_in", "autonomous"
_AGENCY_ORDER = {AGENCY_ADVISORY: 0, AGENCY_OPT_IN: 1, AGENCY_AUTONOMOUS: 2}

_DEFAULT_PEAK_W = 8000.0
_RUNNING_W = 50.0   # an appliance drawing more than this counts as running

# Friendly name fragments that identify a whole home meter when the
# appliance monitor found none.
_METER_NAMES = ("electric consumption", "home consumption", "home energy",
                "total consumption", "main power", "whole house",
                "grid consumption", "mains power")

def _cfg(key: str, default=None):
    try:
        from . import nova_config
        value = nova_config.get(key, default)
    except Exception:
        return default
    return default if value is None else value


def _configured_agency() -> str:
    agency = str(_cfg("energy_agency", AGENCY_ADVISORY) or AGENCY_ADVISORY).lower()
    return agency if agency in _AGENCY_ORDER else AGENCY_ADVISORY


def effective_agency() -> str:
    """How far Nova may go with energy: the level the owner set. Nothing
    else raises it (the mode extra was removed with energy control)."""
    return _configured_agency()


def _peak_threshold() -> float:
    """``energy_peak_watts``, or 8 kW when it is unset or not a number."""
    setting = _cfg("energy_peak_watts", _DEFAULT_PEAK_W) or _DEFAULT_PEAK_W
    try:
        return float(setting)
    except (ValueError, TypeError):
        return _DEFAULT_PEAK_W


def _watts(state) -> float:
    """A power reading in watts; raises ValueError or TypeError when the
    state is not a number."""
    value = float(state.state)
    if (state.attributes.get("unit_of_measurement") or "").lower() == "kw":
        value *= 1000.0
    return value


# ── the live picture ─────────────────────────────────────────────────────────

def _read_whole_home_watts(hass) -> tuple[Optional[float], str]:
    """(watts, meter entity). The meter is the one the appliance monitor
    found, else one recognised by name. (None, '') when there is no meter and
    (None, meter) when it exists but gives no number."""
    # A meter the user picked is used even when it gives no number: home
    # load is then unavailable, never a guess (8.85.0).
    meter: Optional[str] = _picked_meter()
    if not meter:
        try:
            from . import appliance_monitor
            found = appliance_monitor._discover_whole_home_meter(hass)
            meter = getattr(found, "entity_id", None) if found else None
        except Exception:
            meter = None
        meter = meter or _fallback_meter(hass)
    if not meter:
        return None, ""
    state = hass.states.get(meter)
    if state is None:
        return None, meter
    try:
        return _watts(state), meter
    except (ValueError, TypeError):
        return None, meter


def _picked_meter() -> str:
    """The home load sensor chosen in Settings (energy_home_meter_entity),
    or "" when none is chosen."""
    return str(_cfg("energy_home_meter_entity", "") or "").strip()


def _fallback_meter(hass) -> Optional[str]:
    for state in hass.states.async_all("sensor"):
        unit = (state.attributes.get("unit_of_measurement") or "").lower()
        if state.attributes.get("device_class", "") != "power" and unit not in ("w", "kw"):
            continue
        name = (state.attributes.get("friendly_name") or "").lower()
        if any(fragment in name for fragment in _METER_NAMES):
            return state.entity_id
    return None


def _running_appliances(hass) -> list[dict]:
    """Declared appliances (the ``appliances`` setting) drawing power now,
    biggest first. Each is {name, entity, watts}."""
    declared = _cfg("appliances", [])
    if not isinstance(declared, list):
        return []
    running: list[dict] = []
    for appliance in declared:
        if not isinstance(appliance, dict):
            continue
        name = str(appliance.get("name", "") or "")
        eid = str(appliance.get("entity", "") or "")
        state = hass.states.get(eid) if eid else None
        if state is None:
            continue
        try:
            watts = _watts(state)
        except (ValueError, TypeError):
            continue
        if watts > _RUNNING_W:
            running.append({"name": name, "entity": eid, "watts": round(watts)})
    running.sort(key=lambda item: -item["watts"])
    return running


def _advice_line(watts: Optional[float], meter: str, peak: float, running: list) -> str:
    kw, peak_kw = (watts or 0.0) / 1000, peak / 1000
    if watts is None and meter:
        return ("The whole home power meter isn't reporting right now, so the "
                "current draw is unknown.")
    if watts is None:
        return ("No whole-home power meter found — set one up (an Electric "
                "Consumption [W] sensor) to enable energy management.")
    if watts < peak:
        return f"Drawing {kw:.1f} kW — within the {peak_kw:.1f} kW comfort range."
    movable = running
    if len(movable) < 2:
        return f"Drawing {kw:.1f} kW, above the {peak_kw:.1f} kW peak."
    names = " + ".join(item["name"] for item in movable[:3] if item["name"])
    return (f"Drawing {kw:.1f} kW (over the {peak_kw:.1f} kW peak) — "
            f"{names or 'multiple loads'} running at once. Staggering them "
            f"would cut the peak.")


def power_status(hass) -> dict:
    """The energy picture for the panel and the agent."""
    watts, meter = _read_whole_home_watts(hass)
    peak = _peak_threshold()
    running = _running_appliances(hass)
    return {
        "watts": None if watts is None else round(watts),
        "kw": None if watts is None else round(watts / 1000, 2),
        "meter": meter,
        # picked: chosen in Settings; guessed: found by its name; none.
        "meter_source": "picked" if _picked_meter() else ("guessed" if meter else "none"),
        "peak_watts": round(peak),
        "over_peak": watts is not None and watts >= peak,
        "agency": effective_agency(),
        "configured_agency": _configured_agency(),
        "running": running,
        "advice": [_advice_line(watts, meter, peak, running)],
    }


# ── energy outlook advice (8.12.0) ───────────────────────────────────────────
# Offered through the same tick. Each advice key already holds its kind and
# the local date; the time it was last offered is kept in memory only.
OUTLOOK_COOLDOWN_S = 6 * 3600
_outlook_offered: dict[str, float] = {}
_ONCE_A_DAY = ("cheap_topup",)   # offered once per key, not every six hours
_OUTLOOK_KINDS = ("battery_hold", "cheap_topup", "high_use_today")


def _outlook_due(key: str, kind: str, now: float) -> bool:
    last = _outlook_offered.get(key)
    if last is None:
        return True
    return kind not in _ONCE_A_DAY and now - last >= OUTLOOK_COOLDOWN_S


def _forget_old_outlook_keys(now: float) -> None:
    for key in [k for k, at in _outlook_offered.items() if now - at > 2 * 86400]:
        _outlook_offered.pop(key, None)


async def evaluate_outlook_for_proactive(hass) -> Optional[dict]:
    """One piece of outlook advice, or None.

    Advice only at every agency level: auto_act is False and there is no
    action_data. The caller applies the kill switch and mode gate, and
    delivery handles quiet hours and urgency. The output gate (mutes, rate limit, duplicates) is checked here, because that
    delivery path does not check it. An offer the gate stops still uses its
    cooldown, so it is not retried every tick."""
    try:
        from . import energy_outlook
        outlook = await energy_outlook.energy_outlook_status(hass)
        if outlook.get("error") or not outlook.get("configured"):
            return None
        now = time.time()
        _forget_old_outlook_keys(now)
        for advice in outlook.get("advice") or []:
            kind, key = advice.get("kind"), advice.get("key")
            if kind not in _OUTLOOK_KINDS or not key or not _outlook_due(key, kind, now):
                continue
            _outlook_offered[key] = now
            return _gated_outlook_offer(hass, advice.get("message") or "")
    except Exception as exc:
        _LOGGER.debug("energy outlook offer failed: %s", exc)
    return None


def _gated_outlook_offer(hass, message: str) -> Optional[dict]:
    from . import output_gate
    allowed, reason = output_gate.can_announce(
        entity_id="energy_outlook", category="energy", urgency="low", message=message)
    output_gate.record_announcement(
        entity_id="energy_outlook", category="energy", urgency="low",
        message=message, was_spoken=allowed)
    if not allowed:
        _LOGGER.debug("energy outlook offer suppressed: %s", reason)
        return None
    try:
        from .core_common import _live_honorific, _persona
        message = _persona().lead_in(_live_honorific(hass), message[:1].lower() + message[1:])
    except Exception:
        pass
    return {"type": "energy_outlook_advice", "urgency": "low", "auto_act": False,
            "message": message, "energy": True}
