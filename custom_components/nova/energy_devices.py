"""The energy devices Nova may ease: an EV charger, hot water, a heat pump.

Nova finds them from Home Assistant's own entities and device list, and the
owner can correct each with one picker on the Energy page. A picked entity
wins over finding. When two entities fit one role Nova leaves it empty and
says so, rather than guess. A device that also has a camera, alarm, lock or
siren entity is never found and a picked one is refused.

Each device has a mode (``MODES_BY_KIND``): ``off``, ``peak``; for hot
water and the heat pump ``sun`` and ``sun_battery``; for the charger
``ev_sun``, ``ev_cheap`` and ``ev_now``. Every device starts ``off``:
Nova never touches a device until its owner picks a mode.

Household appliances (washer, dryer, oven) are never energy devices here.
No public function raises.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional

_LOGGER = logging.getLogger(__name__)

KINDS = ("ev_charger", "hot_water", "heat_pump")
MODE_OFF, MODE_PEAK, MODE_SUN = "off", "peak", "sun"
MODE_SUN_BATTERY = "sun_battery"          # Run on spare sun, battery may help
MODE_EV_SUN, MODE_EV_CHEAP, MODE_EV_NOW = "ev_sun", "ev_cheap", "ev_now"
SUN_KINDS = ("hot_water", "heat_pump")
EV_MODES = (MODE_EV_SUN, MODE_EV_CHEAP, MODE_EV_NOW)
# The modes each kind may have; anything else is Off.
MODES_BY_KIND = {
    "ev_charger": (MODE_OFF, MODE_PEAK) + EV_MODES,
    "hot_water": (MODE_OFF, MODE_PEAK, MODE_SUN, MODE_SUN_BATTERY),
    "heat_pump": (MODE_OFF, MODE_PEAK, MODE_SUN, MODE_SUN_BATTERY),
}
MODES = (MODE_OFF, MODE_PEAK, MODE_SUN, MODE_SUN_BATTERY) + EV_MODES
SUN_MODES = (MODE_SUN, MODE_SUN_BATTERY)

# The setting that picks each kind's main entity.
PICK_KEYS = {
    "ev_charger": "energy_ev_current_entity",
    "hot_water": "energy_hot_water_entity",
    "heat_pump": "energy_heat_pump_entity",
}
EV_SWITCH_KEY = "energy_ev_switch_entity"
EV_PLUGGED_KEY = "energy_ev_plugged_entity"
MODES_KEY = "energy_device_modes"

# A device with any of these is a security device: never an energy device.
SECURITY_DOMAINS = frozenset({"camera", "alarm_control_panel", "lock", "siren"})

# Words in a device's model, name or maker that mark a heat pump.
_HEAT_PUMP_WORDS = ("heat pump", "heatpump", "heat_pump", "air source", "ground source")

EV_MIN_A = 6.0

SEVERAL = "several fit: pick one"
SECURITY = "security device"


@dataclass(frozen=True)
class Device:
    kind: str
    entity_id: str = ""
    source: str = ""          # "found" | "picked" | "" (none)
    reason: str = ""
    extra: dict = field(default_factory=dict)


def _cfg(key: str, default: Any = None) -> Any:
    try:
        from . import nova_config
        value = nova_config.get(key, default)
    except Exception:
        return default
    return default if value is None else value


def _registries(hass):
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    return er.async_get(hass), dr.async_get(hass)


def _device_id(ents, entity_id: str) -> Optional[str]:
    entry = ents.async_get(entity_id)
    return getattr(entry, "device_id", None) if entry is not None else None


def _device_entities(ents, device_id: str) -> list[str]:
    return [e.entity_id for e in list(ents.entities.values())
            if getattr(e, "device_id", None) == device_id]


def is_security_device(hass, entity_id: str) -> bool:
    """The entity's device also has a camera, alarm, lock or siren entity.
    True when the registry cannot be read, so a doubt never lets one in."""
    try:
        ents, _devs = _registries(hass)
        did = _device_id(ents, entity_id)
        if not did:
            return entity_id.split(".", 1)[0] in SECURITY_DOMAINS
        return any(eid.split(".", 1)[0] in SECURITY_DOMAINS
                   for eid in _device_entities(ents, did))
    except Exception as exc:  # noqa: BLE001 - fail closed
        _LOGGER.debug("energy_devices: security check failed for %s: %s", entity_id, exc)
        return True


def device_mode(kind: str) -> str:
    """One of the kind's modes; anything else is ``off``."""
    modes = _cfg(MODES_KEY, {})
    if not isinstance(modes, dict):
        return MODE_OFF
    mode = str(modes.get(kind) or MODE_OFF).lower()
    return mode if mode in MODES_BY_KIND.get(kind, (MODE_OFF,)) else MODE_OFF


def _usable(hass, entity_id: str) -> bool:
    return hass.states.get(entity_id) is not None and not is_security_device(hass, entity_id)


def _one(kind: str, candidates: list[str], why: str) -> Device:
    if len(candidates) == 1:
        return Device(kind, candidates[0], "found", why)
    if len(candidates) > 1:
        return Device(kind, "", "", SEVERAL)
    return Device(kind, "", "", "none found")


def _device_text(devs, ents, entity_id: str) -> str:
    did = _device_id(ents, entity_id)
    dev = devs.async_get(did) if did else None
    if dev is None:
        return ""
    return " ".join(str(getattr(dev, a, "") or "") for a in
                    ("name", "name_by_user", "model", "manufacturer")).lower()


def _find_hot_water(hass) -> Device:
    found = [st.entity_id for st in hass.states.async_all("water_heater")
             if _usable(hass, st.entity_id)]
    return _one("hot_water", found, "the only water heater")


def _find_heat_pump(hass, ents, devs) -> Device:
    found = [st.entity_id for st in hass.states.async_all("climate")
             if _usable(hass, st.entity_id)
             and any(w in _device_text(devs, ents, st.entity_id) for w in _HEAT_PUMP_WORDS)]
    return _one("heat_pump", found, "the only heating device named a heat pump")


def _is_amps(state) -> bool:
    return str(state.attributes.get("unit_of_measurement") or "") == "A"


def _is_power(state) -> bool:
    unit = str(state.attributes.get("unit_of_measurement") or "")
    return state.attributes.get("device_class") == "power" or unit in ("W", "kW")


def _number(value: Any, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _power_of(hass, ents, entity_id: str) -> str:
    """The one power sensor on the entity's device, or "" (none, or two)."""
    did = _device_id(ents, entity_id)
    states = [hass.states.get(e) for e in (_device_entities(ents, did) if did else [])]
    found = [s.entity_id for s in states
             if s is not None and s.entity_id.startswith("sensor.") and _is_power(s)]
    return found[0] if len(found) == 1 else ""


def _charger_extra(hass, ents, current: str) -> dict:
    """The charger's switch, plug sensor, power sensor and amp range, from
    the device that holds its current setting. Picked ones win; two that fit
    leave that part empty."""
    did = _device_id(ents, current)
    siblings = _device_entities(ents, did) if did else []
    states = [hass.states.get(e) for e in siblings]
    states = [s for s in states if s is not None]

    def _only(items: list[str]) -> str:
        return items[0] if len(items) == 1 else ""

    picked_switch = str(_cfg(EV_SWITCH_KEY, "") or "")
    if picked_switch and is_security_device(hass, picked_switch):
        picked_switch = ""          # never accepted in a picker
    switch = picked_switch or _only(
        [s.entity_id for s in states if s.entity_id.startswith("switch.")])
    plugged = str(_cfg(EV_PLUGGED_KEY, "") or "") or _only(
        [s.entity_id for s in states if s.entity_id.startswith("binary_sensor.")
         and s.attributes.get("device_class") == "plug"])
    power = _only([s.entity_id for s in states
                   if s.entity_id.startswith("sensor.") and _is_power(s)])
    cur = hass.states.get(current)
    attrs = cur.attributes if cur is not None else {}
    return {"switch": switch, "plugged": plugged, "power": power,
            "min_a": _number(attrs.get("min"), EV_MIN_A),
            "max_a": _number(attrs.get("max"), 32.0)}


def _find_charger(hass, ents) -> Device:
    found = []
    for st in hass.states.async_all("number"):
        if not _is_amps(st) or not _usable(hass, st.entity_id):
            continue
        did = _device_id(ents, st.entity_id)
        if not did:
            continue
        sib = [hass.states.get(e) for e in _device_entities(ents, did)]
        if any(s is not None and s.entity_id.startswith("sensor.") and _is_power(s) for s in sib):
            found.append(st.entity_id)
    return _one("ev_charger", found, "the only current setting on a device that reads its power")


def _picked(hass, kind: str, entity_id: str) -> Device:
    if is_security_device(hass, entity_id):
        return Device(kind, "", "", SECURITY)
    if hass.states.get(entity_id) is None:
        return Device(kind, "", "", "the picked entity does not exist")
    return Device(kind, entity_id, "picked", "picked on the Energy page")


def find_devices(hass) -> dict[str, Device]:
    """One Device per kind; an empty entity_id says why in ``reason``."""
    out: dict[str, Device] = {}
    try:
        ents, devs = _registries(hass)
    except Exception as exc:  # noqa: BLE001
        _LOGGER.debug("energy_devices: registries unreadable: %s", exc)
        return {k: Device(k, "", "", "Home Assistant's device list is not ready") for k in KINDS}
    for kind in KINDS:
        try:
            pick = str(_cfg(PICK_KEYS[kind], "") or "").strip()
            if pick:
                dev = _picked(hass, kind, pick)
            elif kind == "hot_water":
                dev = _find_hot_water(hass)
            elif kind == "heat_pump":
                dev = _find_heat_pump(hass, ents, devs)
            else:
                dev = _find_charger(hass, ents)
            if kind == "ev_charger" and dev.entity_id:
                dev = Device(kind, dev.entity_id, dev.source, dev.reason,
                             _charger_extra(hass, ents, dev.entity_id))
            elif dev.entity_id:
                dev = Device(kind, dev.entity_id, dev.source, dev.reason,
                             {"power": _power_of(hass, ents, dev.entity_id)})
        except Exception as exc:  # noqa: BLE001
            _LOGGER.debug("energy_devices: finding %s failed: %s", kind, exc)
            dev = Device(kind, "", "", "could not be read")
        out[kind] = dev
    return out
