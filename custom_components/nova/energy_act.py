"""The one place Nova changes an energy device.

``apply`` takes the wanted changes from energy_decide and the control level:

* advisory (Tell me only): says "Would …" once per change, sends nothing;
* opt_in (Ask first): eases only after a yes for this peak spell; putting
  things back never needs a yes;
* autonomous (Do it): sends.

Every command goes through ``policy.authorize_now`` as Nova acting on its
own; a refusal sends nothing. A device reading unavailable is not touched.

Before a device is eased its record is saved (what to put back, and what
Nova set), and the record is dropped the moment it is put back, so the
saved file only ever holds what is eased right now. ``check`` compares each
device with what Nova set: a change that never shows is sent again, at most
three times, then Nova stops and says so once; a device that later shows
something else was changed by hand, so Nova lets go of it for the rest of
the spell. After a restart ``load_and_restore`` puts back each saved
device that still shows Nova's setting, and drops the rest.

No public function raises.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Any, Callable, Optional

from .ws_log import nova_log

_LOGGER = logging.getLogger(__name__)

CHECK_AFTER_S = 60
MAX_TRIES = 3
RESTORE_PASSES = 20
RESTORE_PAUSE_S = 30
WRITE_TIMEOUT_S = 10
_UNREADABLE = ("unavailable", "unknown")
_NAMES = {"ev_charger": "the car charger", "hot_water": "the hot water",
          "heat_pump": "the heat pump"}

_SUN_DEFAULTS = {"hot_water_sun_c": 60.0, "heat_pump_step_c": 2.0, "heat_pump_sun_max_c": 23.0}
_SUN_ACTIONS = ("sun_start", "sun_stop", "ev_charge", "ev_pause")
# The car's mode: what it last did (charge | pause), how the charger was
# before the mode first changed it, and what Nova last made it.
_EV: dict = {"last": None, "before": None, "set": None}

_HELD: dict[str, dict] = {}
_SAID: set = set()
_LET_GO: set = set()
_SUN_LET_GO: set = set()   # let go from a sun run: until the next day
_GAVE_UP: set = set()
_APPROVED: set = set()


def _reset() -> None:
    """Forget everything in memory (a restart; tests)."""
    _EV.update(last=None, before=None, set=None)
    for store in (_HELD, _SAID, _LET_GO, _SUN_LET_GO, _GAVE_UP, _APPROVED):
        store.clear()


def _now() -> float:
    return time.time()


def _store_path(hass) -> str:
    return hass.config.path("nova", "energy_held.json")


def _write(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def _read(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


async def _save(hass) -> None:
    try:
        await hass.async_add_executor_job(_write, _store_path(hass), dict(_HELD))
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("energy: could not save what is eased: %s", exc)


def held() -> dict[str, dict]:
    """What Nova has eased right now, by the entity it changed."""
    return {k: dict(v) for k, v in _HELD.items()}


def let_go(entity_id: str) -> bool:
    return entity_id in _LET_GO


def approve(spell_id: str) -> None:
    """A yes to the Ask first question for this peak spell."""
    if spell_id:
        _APPROVED.add(spell_id)


def end_spell() -> None:
    """The peak spell is over: forget what was said, let go of and given up.
    What was said about spare sun, and a sun run let go, last until the
    next day."""
    sun = {k for k in _SAID if len(k) == 2 and k[1] in _SUN_ACTIONS}
    for store in (_SAID, _LET_GO, _GAVE_UP, _APPROVED):
        store.clear()
    _SAID.update(sun)
    _LET_GO.update(_SUN_LET_GO)


def new_day() -> None:
    """Sunrise: spare sun lines may be said again, and a sun run its owner
    changed may run again."""
    for eid in list(_SUN_LET_GO):
        _LET_GO.discard(eid)
    _SUN_LET_GO.clear()
    for said in [k for k in _SAID if len(k) == 2 and (
            k[1] in _SUN_ACTIONS or k[0] in ("battery", "battery_option"))]:
        _SAID.discard(said)


def _name(kind: Any, fallback: str = "") -> str:
    return _NAMES.get(str(kind or ""), fallback or str(kind or ""))


def _say(line: str) -> str:
    nova_log("ENERGY", line)
    return line


def _num(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _amps(value: Optional[float]) -> str:
    return f"{value:g} A" if value is not None else "its minimum"


def _readable(hass, entity_id: str):
    st = hass.states.get(entity_id) if entity_id else None
    if st is None or str(st.state).lower() in _UNREADABLE:
        return None
    return st


# ── what a change is: the call, what to expect, how to put it back ─────────

def _plan_sun(st, want, sun: dict) -> Optional[dict]:
    """The record for starting ``want`` on spare sun, or None when there is
    nothing to raise (already on, or already at its target)."""
    eid = want.entity_id
    domain = eid.split(".", 1)[0]
    if want.kind == "hot_water" and domain == "switch":
        if str(st.state).lower() == "on":
            return None
        return {"entity": eid, "call": ["switch", "turn_on", {"entity_id": eid}],
                "restore": ["switch", "turn_off", {"entity_id": eid}],
                "normal": "off", "expect": {"state": "on"}}
    normal = _num(st.attributes.get("temperature"))
    if normal is None or domain not in ("water_heater", "climate"):
        return None
    if want.kind == "hot_water":
        target = float(sun["hot_water_sun_c"])
    elif want.kind == "heat_pump" and domain == "climate":
        target = min(normal + float(sun["heat_pump_step_c"]), float(sun["heat_pump_sun_max_c"]))
    else:
        return None
    if target <= normal:
        return None
    return {"entity": eid,
            "call": [domain, "set_temperature", {"entity_id": eid, "temperature": target}],
            "restore": [domain, "set_temperature", {"entity_id": eid, "temperature": normal}],
            "normal": normal, "expect": {"temperature": target}}


def _plan(hass, want, device, hot_water_min_c: float,
          sun: Optional[dict] = None) -> Optional[dict]:
    """The record for easing ``want``, or None when it cannot be done.
    ``expect`` is what the device shows once Nova's change took."""
    eid = want.entity_id
    domain = eid.split(".", 1)[0]
    st = _readable(hass, eid)
    if st is None:
        return None
    if want.action == "sun_start":
        rec = _plan_sun(st, want, sun or _SUN_DEFAULTS)
        if rec is not None:
            rec["why"] = "sun"
        return rec
    if want.kind == "ev_charger" and want.action == "set_current":
        return {"entity": eid, "call": ["number", "set_value", {"entity_id": eid, "value": want.value}],
                "restore": ["number", "set_value", {"entity_id": eid, "value": _num(st.state)}],
                "normal": _num(st.state), "expect": {"state": want.value}}
    if want.kind == "ev_charger" and want.action == "pause":
        switch = (device.extra or {}).get("switch") if device else ""
        sw = _readable(hass, switch) if switch else None
        if sw is not None:
            return {"entity": switch, "call": ["switch", "turn_off", {"entity_id": switch}],
                    "restore": ["switch", "turn_on", {"entity_id": switch}],
                    "normal": "on", "expect": {"state": "off"}}
        if _num((device.extra or {}).get("min_a") if device else None) == 0:
            return {"entity": eid, "call": ["number", "set_value", {"entity_id": eid, "value": 0.0}],
                    "restore": ["number", "set_value", {"entity_id": eid, "value": _num(st.state)}],
                    "normal": _num(st.state), "expect": {"state": 0.0}}
        return None
    if want.kind == "hot_water" and want.action == "pause":
        if domain == "switch":
            return {"entity": eid, "call": ["switch", "turn_off", {"entity_id": eid}],
                    "restore": ["switch", "turn_on", {"entity_id": eid}],
                    "normal": "on", "expect": {"state": "off"}}
        if domain in ("water_heater", "climate"):
            normal = _num(st.attributes.get("temperature"))
            # Already at or below the floor: setting the floor would heat more.
            if normal is None or normal <= hot_water_min_c:
                return None
            return {"entity": eid,
                    "call": [domain, "set_temperature", {"entity_id": eid, "temperature": hot_water_min_c}],
                    "restore": [domain, "set_temperature", {"entity_id": eid, "temperature": normal}],
                    "normal": normal, "expect": {"temperature": hot_water_min_c}}
        return None
    if want.kind == "heat_pump" and want.action == "set_setpoint" and domain == "climate":
        normal = _num(st.attributes.get("temperature"))
        if normal is None:
            return None
        return {"entity": eid,
                "call": ["climate", "set_temperature", {"entity_id": eid, "temperature": want.value}],
                "restore": ["climate", "set_temperature", {"entity_id": eid, "temperature": normal}],
                "normal": normal, "expect": {"temperature": want.value}}
    return None


def _shows(hass, entity_id: str, expect: dict) -> Optional[bool]:
    """Whether the device shows ``expect``; None while it cannot be read."""
    st = _readable(hass, entity_id)
    if st is None:
        return None
    if "temperature" in expect:
        got = _num(st.attributes.get("temperature"))
        return got is not None and abs(got - float(expect["temperature"])) < 0.01
    want = expect.get("state")
    if isinstance(want, (int, float)):
        got = _num(st.state)
        return got is not None and abs(got - float(want)) < 0.01
    return str(st.state).lower() == str(want).lower()


def _line(kind: str, action: str, value: Optional[float], reason: str, would: bool) -> str:
    name = _NAMES.get(kind, kind)
    if action == "set_current":
        what = f"turn {name} down to {_amps(value)}"
    elif action == "pause":
        what = f"pause {name}"
    elif action == "set_setpoint":
        what = f"lower {name} to {value:g} °C"
    elif action == "sun_start":
        what = f"start {name} on spare sun"
    elif action == "sun_stop":
        what = f"stop {name}"
    else:
        what = f"put {name} back"
    text = f"{what}: {reason}." if reason else f"{what}."
    if would:
        return f"Would {text}"
    return text[0].upper() + text[1:]


async def _send(hass, call: list, label: str) -> bool:
    """One command through the safety gate. False when refused or failed."""
    from . import policy
    domain, service, data = call
    try:
        decision = policy.authorize_now(hass, policy.AuthorityRequest(
            domain=domain, service=service, entity_id=str(data.get("entity_id", "")),
            source=policy.SOURCE_AUTOMATIC, label=label))
    except Exception as exc:  # noqa: BLE001 - fail closed
        _LOGGER.warning("energy: safety gate failed for %s.%s: %s", domain, service, exc)
        return False
    if not decision.allowed:
        return False
    try:
        await asyncio.wait_for(
            hass.services.async_call(domain, service, dict(data), blocking=True),
            WRITE_TIMEOUT_S)
        return True
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("energy: %s.%s on %s failed: %s", domain, service,
                        data.get("entity_id"), exc)
        return False


async def _put_back(hass, kind: str) -> list[str]:
    lines = []
    for eid, rec in list(_HELD.items()):
        if rec.get("kind") != kind:
            continue
        if await _send(hass, rec["restore"], f"put {_NAMES.get(kind, kind)} back"):
            _HELD.pop(eid, None)
    if not any(r.get("kind") == kind for r in _HELD.values()):
        lines.append(_say(_line(kind, "restore", None, "", False)))
        # Put back: a new ease of it later in the spell is said again.
        for said in [k for k in _SAID if len(k) == 2 and k[0] == kind]:
            _SAID.discard(said)
    await _save(hass)
    return lines


async def set_battery(hass, entity_id: str, move: str, options: dict, reason: str,
                      agency: str) -> list[str]:
    """Set the battery's mode select for ``move`` (normal, charge or hold),
    using the option the owner chose for it. The first change saves the
    option it had, so normal, a restart or a lower level puts that back.
    A battery set by hand is let go until the next day."""
    lines: list[str] = []
    try:
        rec = _HELD.get(entity_id)
        if move == "normal":
            if rec is not None and await _send(hass, rec["restore"], "put the battery back"):
                _HELD.pop(entity_id, None)
                await _save(hass)
                lines.append(_say(f"Put the battery back to {rec['normal']}: {reason}."))
            return lines
        option = str((options or {}).get(move) or "")
        if agency == "advisory":
            if ("battery", move) not in _SAID:
                _SAID.add(("battery", move))
                lines.append(_say(f"Would set the battery to {option or move}: {reason}."))
            return lines
        if agency not in ("opt_in", "autonomous") or entity_id in _LET_GO:
            return lines
        st = _readable(hass, entity_id)
        if st is None:
            return lines
        if not option or option not in (st.attributes.get("options") or []):
            if ("battery_option", move) not in _SAID:
                _SAID.add(("battery_option", move))
                lines.append(_say(f"Couldn't set the battery to {option or 'its ' + move + ' mode'}: "
                                  "pick the battery's option for it on the Energy page."))
            return lines
        if rec is not None and rec.get("expect") == {"state": option}:
            return lines
        if str(st.state) == option and rec is None:
            return lines
        new: dict[str, Any] = {"entity": entity_id, "kind": "battery", "why": "battery",
               "call": ["select", "select_option", {"entity_id": entity_id, "option": option}],
               "restore": (rec or {}).get("restore") or
               ["select", "select_option", {"entity_id": entity_id, "option": str(st.state)}],
               "normal": (rec or {}).get("normal") or str(st.state),
               "expect": {"state": option}, "eased_ts": _now(), "sent_ts": _now(),
               "confirmed": False, "resend": False, "tries": 0}
        _HELD[entity_id] = new
        await _save(hass)
        if await _send(hass, new["call"], f"set the battery to {option}"):
            lines.append(_say(f"Set the battery to {option}: {reason}."))
        elif rec is None:
            _HELD.pop(entity_id, None)
            await _save(hass)
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("energy: setting the battery failed: %s", exc)
    return lines


def charger_last() -> Optional[str]:
    """What the car's mode last did: ev_charge, ev_pause or None."""
    return _EV["last"]


async def set_charger(hass, device, want, agency: str) -> list[str]:
    """Set the car charger to ``want`` (an energy_ev.EvWant; 0 A pauses).
    A charger the peak has eased is left to the peak. A change under 1 A is
    not sent. A line is said when it starts or pauses, not as the current
    follows the sun."""
    lines: list[str] = []
    try:
        if device is None or not device.entity_id or want is None:
            return lines
        if any(r.get("kind") == "ev_charger" for r in _HELD.values()):
            return lines
        extra = device.extra or {}
        action = "ev_charge" if want.amps > 0 else "ev_pause"
        what = (f"charge the car at {_amps(want.amps)}" if want.amps > 0
                else "pause the car charger")
        if agency == "advisory":
            if ("ev_charger", action) not in _SAID:
                _SAID.add(("ev_charger", action))
                _SAID.discard(("ev_charger", "ev_pause" if want.amps > 0 else "ev_charge"))
                lines.append(_say(f"Would {what}: {want.reason}."))
            return lines
        if agency not in ("opt_in", "autonomous"):
            return lines
        eid = device.entity_id
        st = _readable(hass, eid)
        if st is None:
            return lines
        switch = extra.get("switch") or ""
        sw = _readable(hass, switch) if switch else None
        amps_now = _num(st.state)
        min_a = _num(extra.get("min_a"))
        note = ""
        head = (f"Charging the car at {_amps(want.amps)}" if want.amps > 0
                else "Paused the car charger")
        low = 0.0 if min_a == 0 else float(min_a or 6.0)

        async def to_low() -> bool:
            if amps_now is not None and abs(amps_now - low) < 1:
                return True
            return await _send(hass, ["number", "set_value", {"entity_id": eid, "value": low}], what)

        if _EV["before"] is None:
            _EV["before"] = {"switch": None if sw is None else str(sw.state).lower(),
                             "amps": amps_now}
        sw_after = None if sw is None else str(sw.state).lower()
        amps_after = amps_now
        ok = True
        if want.amps > 0:
            if sw is not None and str(sw.state).lower() == "off":
                ok = await _send(hass, ["switch", "turn_on", {"entity_id": switch}], what)
                sw_after = "on" if ok else sw_after
            if ok and (amps_now is None or abs(amps_now - want.amps) >= 1):
                ok = await _send(hass, ["number", "set_value", {"entity_id": eid, "value": want.amps}], what)
                amps_after = want.amps if ok else amps_after
        elif sw is not None:
            if str(sw.state).lower() != "off":
                if await _send(hass, ["switch", "turn_off", {"entity_id": switch}], what):
                    sw_after = "off"
                else:
                    ok = False
            if not ok:
                # The gate refused the switch: turn it down instead.
                ok = await to_low()
                amps_after = low if ok else amps_after
                head = f"Turned the car charger down to {_amps(low)}"
                note = " It could not pause: the safety check refused its switch."
        else:
            ok = await to_low()
            amps_after = low if ok else amps_after
            if min_a != 0:
                note = f" It has no on/off switch, so it is set to its lowest, {_amps(low)}."
        _EV["set"] = {"switch": sw_after, "amps": amps_after}
        if ok and _EV["last"] != action:
            _EV["last"] = action
            lines.append(_say(f"{head}: {want.reason}.{note}"))
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("energy: setting the car charger failed: %s", exc)
    return lines


def charger_owner_changed(hass, device) -> bool:
    """Someone changed the charger by hand since Nova last set it."""
    done = _EV.get("set")
    if not done or device is None:
        return False
    extra = device.extra or {}
    sw = _readable(hass, extra.get("switch") or "") if extra.get("switch") else None
    if done.get("switch") and sw is not None and str(sw.state).lower() != done["switch"]:
        return True
    st = _readable(hass, device.entity_id)
    now, was = (_num(st.state) if st is not None else None), done.get("amps")
    return now is not None and was is not None and abs(now - was) >= 1


def charger_let_go() -> None:
    """The owner has the charger now: nothing to put back."""
    _EV.update(last=None, before=None, set=None)


async def charger_put_back(hass, device, reason: str) -> list[str]:
    """Put the charger back to how it was before its mode first changed it.
    Nothing when the mode never changed it."""
    before = _EV.get("before")
    if not before or device is None or not device.entity_id:
        return []
    extra = device.extra or {}
    switch, eid = extra.get("switch") or "", device.entity_id
    sw = _readable(hass, switch) if switch else None
    st = _readable(hass, eid)
    what = "put the car charger back"
    if before.get("switch") in ("on", "off") and sw is not None \
            and str(sw.state).lower() != before["switch"]:
        await _send(hass, ["switch", f"turn_{before['switch']}", {"entity_id": switch}], what)
    amps, now = before.get("amps"), (_num(st.state) if st is not None else None)
    if amps is not None and (now is None or abs(now - amps) >= 1):
        await _send(hass, ["number", "set_value", {"entity_id": eid, "value": amps}], what)
    charger_let_go()
    return [_say(f"Put the car charger back as it was: {reason}.")]


async def _sun_stop(hass, want) -> list[str]:
    """Put back what Nova started on spare sun; a device the peak holds now
    is left to the peak."""
    for eid, rec in list(_HELD.items()):
        if rec.get("kind") != want.kind or rec.get("why") != "sun":
            continue
        if await _send(hass, rec["restore"], f"stop {_name(want.kind)}"):
            _HELD.pop(eid, None)
            await _save(hass)
            return [_say(_line(want.kind, "sun_stop", None, want.reason, False))]
    return []


async def apply(hass, wants: list, agency: str, devices: dict, *,
                spell_id: str = "", hot_water_min_c: float = 48.0,
                hot_water_sun_c: float = 60.0, heat_pump_step_c: float = 2.0,
                heat_pump_sun_max_c: float = 23.0) -> list[str]:
    """Carry out ``wants`` at ``agency``; returns the Activity lines said.
    Choosing Run on spare sun is the owner's yes, so in Ask first spare sun
    starts without a question."""
    lines: list[str] = []
    sun = {"hot_water_sun_c": hot_water_sun_c, "heat_pump_step_c": heat_pump_step_c,
           "heat_pump_sun_max_c": heat_pump_sun_max_c}
    try:
        for want in wants:
            # Once per device and action in a spell: a charger's target amps
            # follow the house, so the value would repeat the line each tick.
            key = (want.kind, want.action)
            if agency == "advisory":
                if key not in _SAID:
                    _SAID.add(key)
                    lines.append(_say(_line(want.kind, want.action, want.value, want.reason, True)))
                continue
            if want.action == "restore":
                lines += await _put_back(hass, want.kind)
                continue
            if want.action == "sun_stop":
                lines += await _sun_stop(hass, want)
                continue
            if agency == "opt_in" and spell_id not in _APPROVED and want.action not in _SUN_ACTIONS:
                continue
            if agency not in ("opt_in", "autonomous"):
                continue
            device = (devices or {}).get(want.kind)
            rec = _plan(hass, want, device, hot_water_min_c, sun)
            if rec is None and want.action == "sun_start":
                continue
            if rec is None:
                if key not in _SAID:
                    _SAID.add(key)
                    lines.append(_say(f"Couldn't {_line(want.kind, want.action, want.value, '', False).rstrip('.').lower()}: "
                                      "it cannot be read or has no way to do that."))
                continue
            eid = rec["entity"]
            if eid in _LET_GO or eid in _GAVE_UP:
                continue
            old = _HELD.get(eid)
            if old is not None and old.get("expect") == rec["expect"] and not old.get("resend"):
                continue
            if old is not None:
                rec["restore"], rec["normal"] = old["restore"], old["normal"]
                rec["tries"] = old.get("tries", 0) if old.get("expect") == rec["expect"] else 0
            rec.update(kind=want.kind, eased_ts=_now(), sent_ts=_now(), confirmed=False,
                       resend=False, tries=rec.get("tries", 0))
            _HELD[eid] = rec
            await _save(hass)
            if await _send(hass, rec["call"], _line(want.kind, want.action, want.value, "", False)):
                if old is None or key not in _SAID:
                    _SAID.add(key)
                    lines.append(_say(_line(want.kind, want.action, want.value, want.reason, False)))
            else:
                if old is None:
                    _HELD.pop(eid, None)
                    await _save(hass)
                if ("refused",) + key not in _SAID:
                    _SAID.add(("refused",) + key)
                    lines.append(_say(f"Not allowed to {_line(want.kind, want.action, want.value, '', False).rstrip('.').lower()}."))
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("energy: apply failed: %s", exc)
    return lines


def check(hass, now: Optional[float] = None) -> None:
    """Compare each eased device with what Nova set (see the module note)."""
    t = _now() if now is None else now
    for eid, rec in list(_HELD.items()):
        shows = _shows(hass, eid, rec.get("expect") or {})
        if shows is None:
            continue
        if rec.get("confirmed"):
            if not shows:
                _HELD.pop(eid, None)
                _LET_GO.add(eid)
                if rec.get("why") in ("sun", "battery"):
                    _SUN_LET_GO.add(eid)
                _say(f"{_name(rec.get('kind'), eid).capitalize()} was changed by hand, "
                     "so Nova has let go of it.")
            continue
        if shows:
            rec["confirmed"] = True
            continue
        if t - rec.get("sent_ts", t) < CHECK_AFTER_S:
            continue
        rec["tries"] = rec.get("tries", 0) + 1
        if rec["tries"] >= MAX_TRIES:
            _HELD.pop(eid, None)
            _GAVE_UP.add(eid)
            _say(f"Couldn't change {_name(rec.get('kind'), eid)}: it did not respond "
                 f"after {MAX_TRIES} tries.")
        else:
            rec["resend"] = True
            rec["sent_ts"] = t


async def resend(hass) -> None:
    """Send again each change ``check`` found had not shown."""
    for eid, rec in list(_HELD.items()):
        if not rec.get("resend"):
            continue
        rec["resend"] = False
        await _send(hass, rec["call"], f"try {_name(rec.get('kind'), eid)} again")


async def restore_all(hass, reason: str) -> None:
    """Put back everything Nova has eased (the level was lowered)."""
    try:
        for kind in {str(rec.get("kind") or "") for rec in _HELD.values()}:
            await _put_back(hass, kind)
        if reason:
            nova_log("ENERGY", f"Put everything back: {reason}.")
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("energy: restore_all failed: %s", exc)


async def load_and_restore(hass, *, passes: int = RESTORE_PASSES,
                           pause_s: float = RESTORE_PAUSE_S,
                           on_pass: Optional[Callable[[int], Any]] = None) -> None:
    """After a restart: put back each saved device that still shows Nova's
    setting; drop one that shows anything else (its owner changed it). A
    device not loaded yet is tried again, up to ``passes`` times."""
    try:
        pending = await hass.async_add_executor_job(_read, _store_path(hass))
    except Exception:  # noqa: BLE001
        pending = {}
    pending = {k: v for k, v in pending.items() if isinstance(v, dict)}
    if not pending:
        return
    for n in range(passes):
        for eid, rec in list(pending.items()):
            shows = _shows(hass, eid, rec.get("expect") or {})
            if shows is None:
                continue
            pending.pop(eid)
            if shows:
                if not await _send(hass, rec.get("restore") or [], "put back after a restart"):
                    nova_log("ENERGY", f"Couldn't put {_name(rec.get('kind'), eid)} back after a restart.")
            else:
                nova_log("ENERGY", f"{_name(rec.get('kind'), eid).capitalize()} was changed "
                                   "while Home Assistant was off, so it was left as it is.")
        if on_pass is not None:
            on_pass(n + 1)
        if not pending:
            break
        if pause_s:
            await asyncio.sleep(pause_s)
    for eid, rec in pending.items():
        nova_log("ENERGY", f"Nova gave up putting {_name(rec.get('kind'), eid)} back: "
                           "it did not come back after the restart.")
    await _save(hass)
