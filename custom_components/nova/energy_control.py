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
from typing import Any, Optional

_LOGGER = logging.getLogger(__name__)

ACTION_PREFIX = "NOVA_ENERGY_YES_"
RESTORE_AFTER_S = 300
VOLTS = 230.0
# What a device draws when it has no power sensor of its own and is on.
NOMINAL_W = {"hot_water": 3000.0, "heat_pump": 1500.0}
_ORDER = {"advisory": 0, "opt_in": 1, "autonomous": 2}
_UNREADABLE = ("unavailable", "unknown")

_STATE: dict[str, Any] = {}


def _reset() -> None:
    _STATE.clear()
    _STATE.update(spell="", asked=False, under_since=None, restoring=False, restored={})


_reset()


def _num(value: Any) -> Optional[float]:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _state(hass, entity_id: str):
    st = hass.states.get(entity_id) if entity_id else None
    if st is None or str(st.state).lower() in _UNREADABLE:
        return None
    return st


def _held_by_kind(held: dict) -> dict:
    out: dict = {}
    for eid, rec in held.items():
        out[str(rec.get("kind") or "")] = (eid, rec)
    return out


def _view_of(hass, dev, mode: str, held: dict, now: float, hot_min: float = 48.0):
    from . import energy_act
    from .energy_decide import DeviceView
    kind, eid, extra = dev.kind, dev.entity_id, dev.extra or {}
    st = _state(hass, eid)
    held_eid, rec = held.get(kind, ("", None))
    power = _num(getattr(_state(hass, extra.get("power", "")), "state", None))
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
        held = _held_by_kind(energy_act.held())
        house, _meter = energy._read_whole_home_watts(hass)
        peak = energy._peak_threshold()
        _track_spell(house, peak, t, held)
        hot_min, step, floor = _settings()
        devices = tuple(_view_of(hass, d, energy_devices.device_mode(k), held, t, hot_min)
                        for k, d in found.items() if d.entity_id)
        wants = decide_peak(PeakView(
            house_w=house, peak_w=peak, now=t, under_since=_STATE["under_since"],
            devices=devices, hot_water_min_c=hot_min, heat_pump_step_c=step,
            heat_pump_floor_c=floor))
        if not wants:
            return
        eases = [w for w in wants if w.action != "restore"]
        if eases and agency == "opt_in" and not _STATE["asked"]:
            await _ask(hass, config, eases)
        await energy_act.apply(hass, wants, agency, found, spell_id=_STATE["spell"],
                               hot_water_min_c=hot_min)
        for w in wants:
            if w.action == "restore":
                _STATE["restored"][w.kind] = t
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
    except Exception as exc:  # noqa: BLE001
        _LOGGER.debug("energy level change failed: %s", exc)


def devices_status(hass) -> list[dict]:
    """Each energy device for the Energy page. ``now`` is a short code:
    held (Nova has eased it), off (mode Off), ready (Peak only, waiting for
    a peak), missing (nothing found or picked), refused (a security
    device)."""
    from . import energy_act, energy_devices
    held = {str(rec.get("kind") or "") for rec in energy_act.held().values()}
    out = []
    for kind, dev in energy_devices.find_devices(hass).items():
        mode = energy_devices.device_mode(kind)
        if dev.reason == energy_devices.SECURITY:
            now = "refused"
        elif not dev.entity_id:
            now = "missing"
        elif kind in held:
            now = "held"
        else:
            now = "ready" if mode == energy_devices.MODE_PEAK else "off"
        out.append({"kind": kind, "entity_id": dev.entity_id, "source": dev.source,
                    "reason": dev.reason, "mode": mode, "now": now})
    return out


async def set_device_mode(hass, kind: str, mode: str) -> bool:
    """Save one device's mode. Turning a device Off puts back anything Nova
    eased on it. False for an unknown device or mode."""
    from . import energy_act, energy_devices, nova_config
    if kind not in energy_devices.KINDS or mode not in energy_devices.MODES:
        return False
    saved = energy_devices._cfg(energy_devices.MODES_KEY, {})
    modes = dict(saved) if isinstance(saved, dict) else {}
    modes[kind] = mode
    nova_config.set(energy_devices.MODES_KEY, modes)
    if mode == energy_devices.MODE_OFF and any(
            rec.get("kind") == kind for rec in energy_act.held().values()):
        await energy_act._put_back(hass, kind)
    return True


def stop() -> None:
    """On unload or reload: forget what is in memory. The saved file stays,
    so the next setup puts back what Nova eased, as after a restart."""
    from . import energy_act
    energy_act._reset()
    _reset()


async def async_start(hass) -> None:
    """After a restart: put back what was eased before, then let the tick run."""
    from . import energy_act
    _STATE["restoring"] = True
    try:
        await energy_act.load_and_restore(hass)
    finally:
        _STATE["restoring"] = False
