"""The energy control tick: every 30 seconds, read, decide, act.

It runs on its own schedule, whether or not proactive alerts are on. Each
tick reads the house meter and the energy devices, checks what Nova eased
earlier (energy_act.check), asks energy_decide what to change, and hands
that to energy_act.apply at the control level the owner set.

A peak spell starts when the house goes over the peak and ends once it is
back under with nothing still eased. In Ask first, Nova sends one phone
question per spell ("Ease the peak?") with a Yes button; an admin's Yes
lets it ease for the rest of the spell, no answer means nothing is eased.
Putting things back never needs a yes. A spell ends once the house has
been 10% under the peak for five minutes with nothing still eased.

While a restart's saved changes are being put back, nothing is decided.
No public function raises.
"""
from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import Any, Optional

_LOGGER = logging.getLogger(__name__)

ACTION_PREFIX = "NOVA_ENERGY_YES_"
RESTORE_AFTER_S = 300
VOLTS = 230.0
# What a device draws when it has no power sensor of its own and is on.
NOMINAL_W = {"hot_water": 3000.0, "heat_pump": 1500.0}
_ORDER = {"advisory": 0, "opt_in": 1, "autonomous": 2}
_UNREADABLE = ("unavailable", "unknown")
_DAY = timedelta(hours=24)

# How long a charger may take to show what Nova sent before a difference
# is taken as the owner's hand.
OWNER_GRACE_S = 180.0

_STATE: dict[str, Any] = {}


def _reset() -> None:
    _STATE.clear()
    _STATE.update(spell="", asked=False, under_since=None, restoring=False, restored={},
                  ran={}, last_t=None, day=None, date=None, max_w={}, sun_ts={},
                  ev_kwh=0.0, ev_plugged=None, ev_ts=0.0, ev_t=None, ev_left=None, ev_wpa=None,
                  ev_saved=0.0, ev_let_go=False, ev_snap=None, ev_sent_t=0.0, battery_plan=None, battery_now="off")


_reset()


def _num(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _power_w(hass, entity_id: str) -> Optional[float]:
    """A power sensor in watts (a kW sensor is multiplied), None when
    there is no reading."""
    st = _state(hass, entity_id)
    if st is None:
        return None
    value = _num(st.state)
    if value is not None and str((st.attributes or {}).get("unit_of_measurement") or "").lower() == "kw":
        value *= 1000.0
    return value


def _state(hass, entity_id: str):
    st = hass.states.get(entity_id) if entity_id else None
    if st is None or str(st.state).lower() in _UNREADABLE:
        return None
    return st


def _held_by_kind(held: dict, sun: bool = False) -> dict:
    """Nova's records by device kind: those eased at the peak, or with
    ``sun`` those started on spare sun. The battery's record is neither."""
    out: dict = {}
    for eid, rec in held.items():
        if rec.get("why") == "battery":
            continue
        if (rec.get("why") == "sun") == sun:
            out[str(rec.get("kind") or "")] = (eid, rec)
    return out


def _view_of(hass, dev, mode: str, held: dict, now: float, hot_min: float = 48.0):
    from . import energy_act
    from .energy_decide import DeviceView
    kind, eid, extra = dev.kind, dev.entity_id, dev.extra or {}
    st = _state(hass, eid)
    held_eid, rec = held.get(kind, ("", None))
    power = _power_w(hass, extra.get("power", ""))
    base = dict(kind=kind, entity_id=eid, mode=mode, available=st is not None,
                held=rec is not None,
                normal=None if rec is None else (_num(rec.get("normal")) or 1.0),
                changed_ts=(rec or {}).get("eased_ts") or _STATE["restored"].get(kind, 0.0),
                owner_changed=energy_act.let_go(eid) or (held_eid and energy_act.let_go(held_eid)),
                temp_c=None, value=None, min_a=6.0, watts_per_step=VOLTS, draw_w=0.0)
    if st is None:
        return DeviceView(**base)
    if kind == "ev_charger":
        amps = _num(st.state) or 0.0
        switch = _state(hass, extra.get("switch", ""))
        plugged = _state(hass, extra.get("plugged", ""))
        if (switch is not None and switch.state == "off") or (
                plugged is not None and plugged.state == "off"):
            amps = 0.0
        per_amp = (power / amps) if power and amps else VOLTS
        base.update(value=amps, min_a=_num(extra.get("min_a")) or 6.0,
                    watts_per_step=per_amp,
                    draw_w=power if power is not None else amps * VOLTS)
    else:
        on = str(st.state).lower() != "off"
        draw = power if power is not None else (NOMINAL_W[kind] if on else 0.0)
        setpoint = _num(st.attributes.get("temperature"))
        if kind == "hot_water":
            # A tank already set at or below its floor cannot be eased.
            low = setpoint is not None and setpoint <= hot_min
            base.update(value=0.0 if rec is not None or not on or low else 1.0,
                        temp_c=_num(st.attributes.get("current_temperature")), draw_w=draw)
        else:
            # Only a heat pump that is heating: lowering a cooling setpoint
            # would draw more.
            heating = str(st.state).lower() == "heat"
            base.update(value=setpoint, draw_w=draw if heating else 0.0)
    return DeviceView(**base)


def _settings() -> tuple[float, float, float]:
    from . import energy_devices
    return (float(_num(energy_devices._cfg("energy_hot_water_min_c", 48.0)) or 48.0),
            float(_num(energy_devices._cfg("energy_heat_pump_step_c", 2.0)) or 2.0),
            float(_num(energy_devices._cfg("energy_heat_pump_floor_c", 16.0)) or 16.0))


def _track_spell(house: Optional[float], peak: float, now: float, held: dict) -> None:
    from . import energy_act
    if house is None:
        return
    if house > peak:
        _STATE["under_since"] = None
        if not _STATE["spell"]:
            _STATE.update(spell=str(int(now)), asked=False)
        return
    if house <= peak * 0.9:
        _STATE["under_since"] = _STATE["under_since"] or now
    else:
        _STATE["under_since"] = None
    # A peak ends only once the house has been 10% under for five minutes
    # with nothing still eased, so a house hovering round the line is one
    # peak and one question.
    settled = (_STATE["under_since"] is not None
               and now - _STATE["under_since"] >= RESTORE_AFTER_S)
    if _STATE["spell"] and not held and settled:
        _STATE.update(spell="", asked=False)
        energy_act.end_spell()


def _peak_mode(mode: str) -> str:
    """Every mode but Off is eased at the peak like Peak only."""
    return "off" if mode == "off" else "peak"


def _is_day(hass) -> bool:
    """Sun up by HA's sun entity; without one, assume day (spare sun can
    only be there by day anyway)."""
    st = hass.states.get("sun.sun")
    return st is None or str(st.state).lower() != "below_horizon"


def _local_date(hass, t: float) -> str:
    from datetime import datetime
    from . import energy_outlook
    return datetime.fromtimestamp(t, energy_outlook._tz(hass)).date().isoformat()


def _count_run_time(hass, t: float, sun_held: dict, day: bool) -> None:
    """Add the time since the last look to each device Nova runs on sun.
    The day restarts after sunrise; a house without HA's sun entity
    restarts it at local midnight."""
    from . import energy_act
    last = _STATE["last_t"]
    if last is not None and t > last:
        for kind in sun_held:
            _STATE["ran"][kind] = _STATE["ran"].get(kind, 0.0) + (t - last)
    _STATE["last_t"] = t
    if hass.states.get("sun.sun") is None:
        date = _local_date(hass, t)
        new_day = _STATE["date"] is not None and date != _STATE["date"]
        _STATE["date"] = date
    else:
        new_day = day and _STATE["day"] is False
    if new_day:
        _STATE["ran"].clear()
        energy_act.new_day()
    _STATE["day"] = day


def _flow_readings(flow: dict) -> tuple:
    """(export W, import W, battery charge W, battery %, solar W); export
    and import are None without a grid reading, charge None without a
    battery one, solar None without a solar one."""
    grid = flow.get("grid") or {}
    gw = _num(grid.get("w"))
    if not flow.get("configured") or flow.get("error") or gw is None:
        export = imp = None
    else:
        export = gw if grid.get("state") == "exporting" else 0.0
        imp = gw if grid.get("state") == "importing" else 0.0
    bat = flow.get("battery") or {}
    bw = _num(bat.get("w"))
    charge = None if bw is None else (bw if bat.get("state") == "charging" else 0.0)
    return export, imp, charge, _num(bat.get("pct")), _num((flow.get("solar") or {}).get("w"))


def _discharge_w(flow: dict) -> float:
    """What the battery gives the house now, 0 without a reading."""
    bat = flow.get("battery") or {}
    bw = _num(bat.get("w"))
    return bw if bw is not None and bat.get("state") == "discharging" else 0.0


def _surplus_w(flow: dict, car_w: float) -> float:
    """Solar less what the house uses without the car. The house reading,
    or the balance of solar, grid and battery when there is none."""
    export, imp, charge, _pct, solar = _flow_readings(flow)
    if solar is None:
        return 0.0
    house = _num((flow.get("house") or {}).get("w"))
    if house is None:
        house = solar + (imp or 0.0) + _discharge_w(flow) - (export or 0.0) - (charge or 0.0)
    return solar - max(house - car_w, 0.0)


def _ev_path(hass) -> str:
    return hass.config.path("nova", "energy_ev.json")


async def _ev_save(hass) -> None:
    """Keep the car's count (and what it draws per amp) over a restart."""
    from . import energy_act
    data = {"kwh": _STATE["ev_kwh"], "wpa": _STATE["ev_wpa"], "let_go": _STATE["ev_let_go"],
            "before": energy_act._EV["before"], "set": energy_act._EV["set"]}
    try:
        await hass.async_add_executor_job(energy_act._write, _ev_path(hass), data)
        _STATE["ev_saved"] = _STATE["ev_kwh"]
        _STATE["ev_snap"] = _ev_snap()
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning("energy: could not save the car's count: %s", exc)


async def _ev_load(hass) -> None:
    from . import energy_act
    try:
        data = await hass.async_add_executor_job(energy_act._read, _ev_path(hass))
    except Exception:  # noqa: BLE001
        data = {}
    _STATE["ev_kwh"] = _STATE["ev_saved"] = float(_num(data.get("kwh")) or 0.0)
    _STATE["ev_wpa"] = _num(data.get("wpa"))
    _STATE["ev_let_go"] = bool(data.get("let_go"))
    for key in ("before", "set"):
        if isinstance(data.get(key), dict):
            energy_act._EV[key] = data[key]
    _STATE["ev_snap"] = _ev_snap()


def _ev_snap() -> str:
    """What about the car must survive a restart, to see when it changed."""
    import json
    from . import energy_act
    return json.dumps([_STATE["ev_let_go"], energy_act._EV["before"], energy_act._EV["set"]],
                      sort_keys=True)


def _cheap_now(out: dict, t: float) -> bool:
    """Whether now is in one of the tariff's low price bands. One price all
    day is all "low" in the outlook, but nothing is cheaper then."""
    from datetime import datetime, timezone
    bands = out.get("bands") or []
    if len({b.get("price") for b in bands}) < 2:
        return False
    now = datetime.fromtimestamp(t, timezone.utc)
    for band in bands:
        try:
            start = datetime.fromisoformat(band["start"])
            end = datetime.fromisoformat(band["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if band.get("label") == "low" and start <= now < end:
            return True
    return False


def _sun_ahead_s(out: dict, t: float, need_w: float) -> float:
    """Forecast time in the next 24 hours whose spare sun (forecast solar
    less usual use) covers ``need_w``: what the sun can still do."""
    from datetime import datetime, timezone
    now = datetime.fromtimestamp(t, timezone.utc)
    total = 0.0
    for p in out.get("points") or []:
        try:
            at = datetime.fromisoformat(p["t"])
            spare_kw = float(p.get("solar_kwh") or 0) - float(p.get("load_kwh") or 0)
        except (KeyError, TypeError, ValueError):
            continue
        if now < at <= now + _DAY and spare_kw * 1000 >= need_w:
            total += 3600.0
    return total


def _sun_cfg(kind: str, key: str, default):
    from . import energy_devices
    return energy_devices._cfg(f"energy_{kind}_{key}", default)


def _sun_device(hass, dev, mode: str, sun_held: dict, t: float):
    from .energy_sun import SunDevice
    kind, eid, extra = dev.kind, dev.entity_id, dev.extra or {}
    st = _state(hass, eid)
    running = kind in sun_held
    power = _power_w(hass, extra.get("power", ""))
    if running and power:
        _STATE["max_w"][kind] = max(_STATE["max_w"].get(kind, 0.0), power)
    # Only a switch can be seen to be on by its owner; a setpoint cannot.
    owner_on = (not running and eid.startswith("switch.") and st is not None
                and str(st.state).lower() == "on")
    can_run = st is not None and (kind != "heat_pump" or str(st.state).lower() == "heat")
    return SunDevice(
        kind=kind, entity_id=eid, mode=mode, available=st is not None, running=running,
        owner_on=owner_on, need_w=_STATE["max_w"].get(kind) or 1000.0,
        draw_w=power or 0.0, changed_ts=_STATE["sun_ts"].get(kind, 0.0),
        ran_s=_STATE["ran"].get(kind, 0.0),
        min_s=(_num(_sun_cfg(kind, "run_min_h", 0.0)) or 0.0) * 3600,
        max_s=(_num(_sun_cfg(kind, "run_max_h", 0.0)) or 0.0) * 3600,
        overnight=str(_sun_cfg(kind, "overnight", "off") or "off").lower(), can_run=can_run)


async def _sun_tick(hass, found: dict, t: float, agency: str, skip: set, step: float,
                    flow: dict) -> float:
    """Run on spare sun: after the peak, with what the peak left alone.
    Returns the watts the loads it started will take."""
    from . import energy_act, energy_devices
    from .energy_sun import SunView, decide_sun
    held = energy_act.held()
    sun_held = _held_by_kind(held, sun=True)
    peak_held = _held_by_kind(held)
    day = _is_day(hass)
    _count_run_time(hass, t, sun_held, day)
    kinds = [k for k in energy_devices.SUN_KINDS
             if found.get(k) is not None and found[k].entity_id
             and k not in skip and k not in peak_held]
    modes = {k: energy_devices.device_mode(k) for k in kinds}
    if not any(m in energy_devices.SUN_MODES for m in modes.values()) and not sun_held:
        return 0.0
    devices = tuple(_sun_device(hass, found[k], modes[k], sun_held, t) for k in kinds)
    export, imp, charge, pct, solar = _flow_readings(flow)
    cheap = False
    if not day and any(d.overnight == "cheap" and d.mode in energy_devices.SUN_MODES
                       for d in devices):
        from dataclasses import replace
        from . import energy_outlook
        out = await energy_outlook.energy_outlook_status(hass)
        cheap = _cheap_now(out, t)
        devices = tuple(replace(d, sun_ahead_s=_sun_ahead_s(out, t, d.need_w)) for d in devices)
    order = energy_devices._cfg("energy_sun_order", ["battery", "hot_water", "heat_pump"])
    wants = decide_sun(SunView(
        now=t, export_w=export, import_w=imp, battery_charge_w=charge, solar_w=solar,
        battery_pct=pct,
        floor_pct=float(_num(energy_devices._cfg("energy_battery_floor_pct", 30.0)) or 30.0),
        order=tuple(order) if isinstance(order, (list, tuple)) else (),
        day=day, cheap_now=bool(cheap), devices=devices,
        buffer_pct=_buffer_pct(), gate_w=_gate_w()))
    if _STATE["spell"]:
        # Never add load while the peak is being eased.
        wants = [w for w in wants if w.action != "sun_start"]
    if not wants:
        return 0.0
    need = {d.kind: d.need_w for d in devices}
    taken = sum(need.get(w.kind, 0.0) for w in wants if w.action == "sun_start")
    await energy_act.apply(
        hass, wants, agency, found,
        hot_water_sun_c=float(_num(energy_devices._cfg("energy_hot_water_sun_c", 60.0)) or 60.0),
        heat_pump_step_c=step,
        heat_pump_sun_max_c=float(_num(energy_devices._cfg("energy_heat_pump_sun_max_c", 23.0)) or 23.0))
    if agency == "advisory":
        return 0.0
    for w in wants:
        _STATE["sun_ts"][w.kind] = t
    return taken


def _buffer_pct() -> float:
    from . import energy_devices
    return float(_num(energy_devices._cfg("energy_battery_buffer_pct", 50.0)) or 50.0)


def _gate_w() -> float:
    from . import energy_devices
    value = _num(energy_devices._cfg("energy_battery_help_gate_w", 1200.0))
    return 1200.0 if value is None else value


def _hours_until(hass, t: float, hhmm: str) -> float:
    """Hours from now to the next local ``HH:MM`` (Charge by)."""
    from datetime import datetime, timedelta
    from . import energy_outlook
    try:
        h, m = (int(x) for x in str(hhmm).split(":", 1))
    except (TypeError, ValueError):
        h, m = 7, 0
    now = datetime.fromtimestamp(t, energy_outlook._tz(hass))
    at = now.replace(hour=h % 24, minute=m % 60, second=0, microsecond=0)
    if at <= now:
        at += timedelta(days=1)
    return (at - now).total_seconds() / 3600


def _bands_view(out: dict, t: float, hours_left: float) -> tuple[bool, bool, bool, float]:
    """(a tariff with price levels, cheap now, high now, cheap band hours
    before the deadline)."""
    from datetime import datetime, timedelta, timezone
    bands = out.get("bands") or []
    if len({b.get("price") for b in bands}) < 2:
        return False, False, False, 0.0
    now = datetime.fromtimestamp(t, timezone.utc)
    end = now + timedelta(hours=max(hours_left, 0.0))
    cheap = high = False
    left = 0.0
    for b in bands:
        try:
            s, e = datetime.fromisoformat(b["start"]), datetime.fromisoformat(b["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if s <= now < e:
            cheap = cheap or b.get("label") == "low"
            high = high or b.get("label") == "high"
        if b.get("label") == "low":
            overlap = (min(e, end) - max(s, now)).total_seconds()
            left += max(overlap, 0.0) / 3600
    return True, cheap, high, left


async def _ev_tick(hass, found: dict, t: float, agency: str, skip: set, flow: dict,
                   day: bool, taken_w: float = 0.0) -> None:
    """The car charger's mode: after the peak, never during one."""
    from . import energy_act, energy_devices
    from .energy_ev import EvView, decide_ev
    dev = found.get("ev_charger")
    mode = energy_devices.device_mode("ev_charger")
    if dev is None or not dev.entity_id or mode not in energy_devices.EV_MODES:
        _STATE["ev_t"] = None       # nothing is counted outside a car mode
        if dev is not None and "ev_charger" not in _held_by_kind(energy_act.held()):
            await energy_act.charger_put_back(hass, dev, "it left its car mode")
        await _ev_save_if_changed(hass)
        return
    extra = dev.extra or {}
    plug = _state(hass, extra.get("plugged", ""))
    plugged = None if plug is None else str(plug.state).lower() == "on"
    power = _power_w(hass, extra.get("power", ""))
    last = _STATE.get("ev_t")
    if last is not None and t > last and power:
        _STATE["ev_kwh"] += power * (t - last) / 3.6e6
    _STATE["ev_t"] = t
    cfg = energy_devices._cfg
    hours_left = _hours_until(hass, t, str(cfg("energy_ev_charge_by", "07:00") or "07:00"))
    if plugged is False and _STATE["ev_plugged"]:
        _STATE.update(ev_kwh=0.0, ev_let_go=False)
    prev = _STATE.get("ev_left")
    if plugged is None and prev is not None and hours_left > prev:
        # No plugged-in sensor: a new count, and a new say, at Charge by.
        _STATE.update(ev_kwh=0.0, ev_let_go=False)
    _STATE["ev_plugged"] = plugged
    _STATE["ev_left"] = hours_left
    if abs(_STATE["ev_kwh"] - _STATE["ev_saved"]) >= 0.05:
        await _ev_save(hass)
    held = _held_by_kind(energy_act.held())
    if _STATE["spell"] or "ev_charger" in skip or "ev_charger" in held:
        return
    st = _state(hass, dev.entity_id)
    if st is None or _STATE["ev_let_go"]:
        return
    # A charger's state can lag Nova's command (a cloud poll): only a
    # difference that lasts counts as the owner's.
    if t - _STATE["ev_sent_t"] >= OWNER_GRACE_S and energy_act.charger_owner_changed(hass, dev):
        # The owner wins: leave the car until it is unplugged.
        energy_act.charger_let_go()
        _STATE["ev_let_go"] = True
        until = "it is unplugged" if plugged is not None else "Charge by"
        energy_act._say(f"You changed the car charger, so Nova leaves it until {until}.")
        await _ev_save_if_changed(hass)
        return
    switch = _state(hass, extra.get("switch", ""))
    amps = _num(st.state) or 0.0
    on = switch is None or str(switch.state).lower() != "off"
    charging = (power > 100) if power is not None else (on and amps > 0)
    if switch is not None and not on:
        charging = False
    if power and amps and power > 100:
        _STATE["ev_wpa"] = power / amps    # measured: one phase or three
    min_a = float(_num(cfg("energy_ev_min_a", 6.0)) or _num(extra.get("min_a")) or 6.0)
    max_a = float(_num(cfg("energy_ev_max_a", 0.0)) or _num(extra.get("max_a")) or 16.0)
    at_least = float(_num(cfg("energy_ev_at_least_kwh", 0.0)) or 0.0)
    tariff = cheap = high = False
    cheap_left = 0.0
    if mode == "ev_cheap" and at_least > _STATE["ev_kwh"]:
        from . import energy_outlook
        tariff, cheap, high, cheap_left = _bands_view(
            await energy_outlook.energy_outlook_status(hass), t, hours_left)
    export, imp, _charge, pct, _solar = _flow_readings(flow)
    want = decide_ev(EvView(
        now=t, mode=mode, plugged=plugged, charging=charging, amps_now=amps,
        draw_w=power or 0.0,
        watts_per_amp=float(_STATE["ev_wpa"] or VOLTS),
        min_a=min_a, max_a=max(max_a, min_a), at_least_kwh=at_least,
        up_to_kwh=float(_num(cfg("energy_ev_up_to_kwh", 0.0)) or 0.0),
        # Spare sun a load was just started on is not the car's as well.
        got_kwh=_STATE["ev_kwh"], export_w=max((export or 0.0) - taken_w, 0.0),
        import_w=imp or 0.0,
        battery_pct=pct, buffer_pct=_buffer_pct(), gate_w=_gate_w(),
        battery_help=bool(cfg("energy_ev_battery_help", True)), day=day,
        discharge_w=_discharge_w(flow),
        surplus_w=_surplus_w(flow, (power or 0.0) if charging else 0.0) - taken_w,
        hours_left=hours_left, tariff=tariff, cheap_now=cheap, high_now=high,
        cheap_hours_left=cheap_left, changed_ts=_STATE["ev_ts"]))
    if want is None:
        return
    done = energy_act._EV["set"]
    await energy_act.set_charger(hass, dev, want, agency)
    if energy_act._EV["set"] != done:
        _STATE["ev_sent_t"] = t
    if agency != "advisory" and (want.amps > 0) != charging:
        _STATE["ev_ts"] = t
    await _ev_save_if_changed(hass)


async def _ev_save_if_changed(hass) -> None:
    if _ev_snap() != _STATE["ev_snap"]:
        await _ev_save(hass)


def _battery_options() -> dict:
    from . import energy_devices
    return {m: str(energy_devices._cfg(f"energy_battery_option_{m}", "") or "")
            for m in ("normal", "charge", "hold")}


async def _battery_tick(hass, t: float, agency: str, flow: dict) -> None:
    """The battery following the outlook's top up and hold."""
    from datetime import datetime, timezone
    from . import energy_act, energy_battery, energy_devices
    eid = await energy_battery.find_select(hass)
    mode = str(energy_devices._cfg("energy_battery_mode", "off") or "off")
    if not eid:
        _STATE["battery_now"] = "missing" if mode == "outlook" else "off"
        return
    if mode != "outlook":
        _STATE.update(battery_plan=None, battery_now="off")
        if eid in energy_act.held():
            await energy_act.set_battery(hass, eid, "normal", _battery_options(),
                                         "Follow the outlook was turned off", agency)
        return
    from . import energy_outlook
    out = await energy_outlook.energy_outlook_status(hass)
    now = datetime.fromtimestamp(t, timezone.utc)
    stored = _num((flow.get("battery") or {}).get("stored_kwh"))
    plan = energy_battery.plan_from_advice(_STATE["battery_plan"], out.get("advice") or [], now)
    plan, (what, why) = energy_battery.step(plan, now, stored)
    _STATE["battery_plan"] = plan
    if _STATE["spell"] and what in (energy_battery.CHARGE, energy_battery.HOLD):
        # Never add load while the peak is being eased.
        what, why = energy_battery.NORMAL, "the house is over the peak"   # the peak wins
    _STATE["battery_now"] = what
    await energy_act.set_battery(hass, eid, what, _battery_options(), why, agency)


def battery_status(hass) -> dict:
    """The battery for the Energy page: its mode, its select and what Nova
    does now (off, missing, normal, charge, hold)."""
    from . import energy_battery, energy_devices
    return {"mode": str(energy_devices._cfg("energy_battery_mode", "off") or "off"),
            "entity_id": energy_battery.last_found(), "now": _STATE["battery_now"]}


async def _ask(hass, config: Optional[dict], wants: list) -> None:
    from . import energy_act, notify_targets
    names = sorted({energy_act._name(w.kind) for w in wants})
    reason = wants[0].reason if wants else ""
    message = f"May Nova ease {' and '.join(names)}? {reason[0].upper() + reason[1:]}." if reason \
        else f"May Nova ease {' and '.join(names)}?"
    if config is None:
        from . import nova_config
        config = await hass.async_add_executor_job(nova_config.effective_config)
    await notify_targets.async_send_configured_notifications(
        hass, config,
        {"title": "Ease the peak?", "message": message,
         "data": {"actions": [{"action": f"{ACTION_PREFIX}{_STATE['spell']}", "title": "Yes"}]}},
        action="energy_ease", source="energy")
    _STATE["asked"] = True


async def energy_tick(hass, config: Optional[dict] = None, *, now: Optional[float] = None) -> None:
    """One look at the house and the energy devices, and what follows."""
    if _STATE["restoring"]:
        return
    try:
        from . import energy, energy_act, energy_devices
        from .energy_decide import PeakView, decide_peak
        t = time.time() if now is None else now
        energy_act.check(hass, now=t)
        await energy_act.resend(hass)
        agency = energy.effective_agency()
        found = energy_devices.find_devices(hass)
        held = _held_by_kind(energy_act.held())   # a sun run is not a peak hold
        house, _meter = energy._read_whole_home_watts(hass)
        peak = energy._peak_threshold()
        _track_spell(house, peak, t, held)
        hot_min, step, floor = _settings()
        # A device on Run on spare sun is eased at the peak like Peak only.
        devices = tuple(_view_of(hass, d, _peak_mode(energy_devices.device_mode(k)), held, t, hot_min)
                        for k, d in found.items() if d.entity_id)
        wants = decide_peak(PeakView(
            house_w=house, peak_w=peak, now=t, under_since=_STATE["under_since"],
            devices=devices, hot_water_min_c=hot_min, heat_pump_step_c=step,
            heat_pump_floor_c=floor))
        if wants:
            eases = [w for w in wants if w.action != "restore"]
            if eases and agency == "opt_in" and not _STATE["asked"]:
                await _ask(hass, config, eases)
            await energy_act.apply(hass, wants, agency, found, spell_id=_STATE["spell"],
                                   hot_water_min_c=hot_min)
            for w in wants:
                if w.action == "restore":
                    _STATE["restored"][w.kind] = t
        from . import energy_flow
        flow = await energy_flow.energy_flow_status(hass)
        skip = {w.kind for w in wants}
        taken = await _sun_tick(hass, found, t, agency, skip, step, flow)
        await _ev_tick(hass, found, t, agency, skip, flow, _is_day(hass), taken)
        await _battery_tick(hass, t, agency, flow)
    except Exception as exc:  # noqa: BLE001
        _LOGGER.debug("energy control tick failed: %s", exc)


async def _is_admin(hass, user_id: Optional[str]) -> bool:
    from .automation.phone_approvals import _is_admin as is_admin
    return await is_admin(hass, user_id)


async def on_phone_action(hass, action: Any, user_id: Optional[str]) -> bool:
    """A tap on the Ask first question's Yes. True when the action was ours;
    only an active admin's tap approves."""
    if not isinstance(action, str) or not action.startswith(ACTION_PREFIX):
        return False
    from . import energy_act
    if await _is_admin(hass, user_id):
        energy_act.approve(action[len(ACTION_PREFIX):])
    else:
        _LOGGER.info("energy: ignored a Yes from someone who is not an admin")
    return True


def async_listen(hass):
    """Listen for the Yes tap from setup on. Returns the unsubscribe."""
    from homeassistant.core import callback

    @callback
    def _on_action(event) -> None:
        action = event.data.get("action")
        if not isinstance(action, str) or not action.startswith(ACTION_PREFIX):
            return
        user_id = getattr(getattr(event, "context", None), "user_id", None)
        hass.async_create_task(on_phone_action(hass, action, user_id))
    return hass.bus.async_listen("mobile_app_notification_action", _on_action)


async def level_set(hass, level: str) -> None:
    """Called before a new control level is saved: a lower level puts back
    everything Nova eased."""
    try:
        from . import energy, energy_act
        old = energy.effective_agency()
        if _ORDER.get(str(level), 0) < _ORDER.get(old, 0):
            await energy_act.restore_all(hass, "the energy level was lowered")
            from . import energy_devices
            await energy_act.charger_put_back(
                hass, energy_devices.find_devices(hass).get("ev_charger"),
                "the energy level was lowered")
            await _ev_save_if_changed(hass)
    except Exception as exc:  # noqa: BLE001
        _LOGGER.debug("energy level change failed: %s", exc)


def devices_status(hass) -> list[dict]:
    """Each energy device for the Energy page. ``now`` is a short code:
    held (Nova has eased it), sun_running (Nova runs it on spare sun),
    sun_waiting (Run on spare sun, waiting for sun), off (mode Off), ready
    (Peak only, waiting for a peak), missing (nothing found or picked), refused (a security
    device)."""
    from . import energy_act, energy_devices
    held = {str(rec.get("kind") or "") for rec in energy_act.held().values()
            if not rec.get("why")}
    on_sun = {str(rec.get("kind") or "") for rec in energy_act.held().values()
              if rec.get("why") == "sun"}
    out = []
    for kind, dev in energy_devices.find_devices(hass).items():
        mode = energy_devices.device_mode(kind)
        if dev.reason == energy_devices.SECURITY:
            now = "refused"
        elif not dev.entity_id:
            now = "missing"
        elif kind in held:
            now = "held"
        elif kind in on_sun:
            now = "sun_running"
        elif mode in energy_devices.SUN_MODES:
            now = "sun_waiting"
        elif mode in energy_devices.EV_MODES:
            now = "ev_charging" if energy_act.charger_last() == "ev_charge" else "ev_waiting"
        else:
            now = "ready" if mode == energy_devices.MODE_PEAK else "off"
        out.append({"kind": kind, "entity_id": dev.entity_id, "source": dev.source,
                    "reason": dev.reason, "mode": mode, "now": now})
    return out


async def set_device_mode(hass, kind: str, mode: str) -> bool:
    """Save one device's mode. Turning a device Off puts back anything Nova
    eased on it. False for an unknown device or mode."""
    from . import energy_act, energy_devices, nova_config
    if mode not in energy_devices.MODES_BY_KIND.get(kind, ()):
        return False
    saved = energy_devices._cfg(energy_devices.MODES_KEY, {})
    modes = dict(saved) if isinstance(saved, dict) else {}
    was = energy_devices.device_mode(kind)
    modes[kind] = mode
    nova_config.set(energy_devices.MODES_KEY, modes)
    if mode == energy_devices.MODE_OFF and any(
            rec.get("kind") == kind for rec in energy_act.held().values()):
        await energy_act._put_back(hass, kind)
    if (kind == "ev_charger" and was in energy_devices.EV_MODES
            and mode not in energy_devices.EV_MODES):
        # Leaving a car mode puts the charger back; after that, Off sends nothing.
        await energy_act.charger_put_back(
            hass, energy_devices.find_devices(hass).get("ev_charger"), "it left its car mode")
        await _ev_save_if_changed(hass)
    return True


def stop() -> None:
    """On unload or reload: forget what is in memory. The saved file stays,
    so the next setup puts back what Nova eased, as after a restart."""
    from . import energy_act, energy_battery
    energy_act._reset()
    energy_battery._FOUND["entity_id"] = ""
    _reset()


async def async_start(hass) -> None:
    """After a restart: put back what was eased before, then let the tick run."""
    from . import energy_act
    _STATE["restoring"] = True
    await _ev_load(hass)
    try:
        await energy_act.load_and_restore(hass)
    finally:
        _STATE["restoring"] = False
