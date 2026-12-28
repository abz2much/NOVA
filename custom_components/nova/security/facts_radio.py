"""Security watch: facts about the home's radio networks.

Zigbee (ZHA or Zigbee2MQTT), Z-Wave JS and Matter. Every reader only reads
and is guarded: a fact that cannot be read is None ("not checked"). A home
without a protocol gives empty answers, not None.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Callable

from .facts_ha import ENTRY_COVER_CLASSES, SECURITY_DOMAINS, clean_label, device_class_of

_LOGGER = logging.getLogger(__name__)

# Integration domain and the protocol it speaks, in the order they are tried.
_PROTOCOLS = (("zha", "zigbee"), ("zwave_js", "zwave"), ("matter", "matter"))
_ROOT_PLATFORMS = ("zha", "zwave_js")
_FIRMWARE_PLATFORMS = ("homeassistant_sky_connect", "homeassistant_connect_zbt2",
                       "homeassistant_yellow")
_Z2M_DEVICE = re.compile(r"zigbee2mqtt_0x[0-9a-f]{16}")
_Z2M_BRIDGE = re.compile(r"zigbee2mqtt_bridge_0x[0-9a-fA-F]{16}")
_Z2M_PERMIT_JOIN = re.compile(r"bridge_0x[0-9a-fA-F]{16}_permit_join_.*", re.DOTALL)
_INCLUDING = 1


def _guarded(name: str, read: Callable[[], Any]) -> Any:
    try:
        return read()
    except Exception as exc:
        _LOGGER.debug("security watch: %s not read: %s", name, exc)
        return None


def _entry_ids(device) -> list[str]:
    """A device's config entry ids. Newer registries keep one, older ones a set."""
    single = getattr(device, "config_entry_id", None)
    if isinstance(single, str) and single:
        return [single]
    many = getattr(device, "config_entries", None) or ()
    return [many] if isinstance(many, str) else [str(e) for e in many]


def _sensitive_devices(hass, registry) -> set[str]:
    """Devices that own a lock, alarm panel, camera or entry cover."""
    out = set()
    for entry in registry.entities.values():
        if not entry.device_id:
            continue
        if entry.domain in SECURITY_DOMAINS:
            out.add(entry.device_id)
        elif entry.domain == "cover" and \
                device_class_of(hass, entry.entity_id, entry) in ENTRY_COVER_CLASSES:
            out.add(entry.device_id)
    return out


def _z2m_role(device) -> bool | None:
    """True for a Zigbee2MQTT bridge, False for a Zigbee2MQTT device, else None."""
    for domain, value in device.identifiers:
        if domain != "mqtt":
            continue
        if _Z2M_BRIDGE.fullmatch(str(value)):
            return True
        if _Z2M_DEVICE.fullmatch(str(value)):
            return False
    return None


def _read_devices(hass) -> list:
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    entries = {e.entry_id: e.domain for e in hass.config_entries.async_entries()}
    sensitive = _sensitive_devices(hass, er.async_get(hass))
    rows = []
    for device in dr.async_get(hass).devices:
        domains = {entries.get(eid) for eid in _entry_ids(device)}
        platform = protocol = None
        for domain, proto in _PROTOCOLS:
            if domain in domains:
                platform, protocol = domain, proto
                break
        if platform == "zwave_js" and any(
                d == "zwave_js" and str(v).startswith("provision_")
                for d, v in device.identifiers):
            continue
        if platform is not None:
            coordinator = platform in _ROOT_PLATFORMS and device.via_device_id is None
        elif "mqtt" in domains and (role := _z2m_role(device)) is not None:
            platform, protocol, coordinator = "mqtt", "zigbee", role
        else:
            continue
        rows.append({
            "id": device.id, "protocol": protocol, "platform": platform,
            "name": clean_label(device.name_by_user or device.name),
            "maker": clean_label(device.manufacturer) or None,
            "model": clean_label(device.model) or None,
            "coordinator": bool(coordinator), "sensitive": device.id in sensitive,
        })
    rows.sort(key=lambda r: (r["protocol"], r["name"], r["id"]))
    return rows


def _present(hass, devices: list) -> list:
    loaded = hass.config_entries.async_loaded_entries
    found = {proto for domain, proto in _PROTOCOLS if loaded(domain)}
    if loaded("mqtt") and any(d["platform"] == "mqtt" for d in devices):
        found.add("zigbee")
    return sorted(found)


def _read_zwave(hass) -> tuple[dict, bool]:
    """Each Z-Wave node's highest security class, and whether inclusion is on.

    Raises when any loaded controller cannot be read, or Z-Wave JS is set up
    but not loaded yet, so both facts are None. No Z-Wave JS: nothing to check.
    """
    entries = hass.config_entries.async_loaded_entries("zwave_js")
    if not entries:
        if any(getattr(e, "disabled_by", None) is None
               for e in hass.config_entries.async_entries("zwave_js")):
            raise RuntimeError("Z-Wave JS is set up but not loaded")
        return {}, False
    from homeassistant.components.zwave_js import helpers
    from homeassistant.helpers import device_registry as dr
    registry = dr.async_get(hass)
    nodes: dict[str, int | None] = {}
    including = False
    for entry in entries:
        ready = False
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            try:
                node = helpers.async_get_node_from_device_id(hass, device.id)
            except ValueError:   # not a node, or the driver is not ready
                continue
            driver = node.client.driver
            if helpers.get_device_id(driver, node) not in device.identifiers:
                continue         # an endpoint, or left by a replaced node
            ready = True
            if driver.controller.inclusion_state == _INCLUDING:
                including = True
            if not node.is_controller_node:
                level = node.highest_security_class
                nodes[device.id] = int(level) if level is not None else None
        if not ready:
            raise RuntimeError("Z-Wave JS driver not ready")
    return nodes, including


def _read_z2m_permit_join(hass) -> list:
    from homeassistant.helpers import entity_registry as er
    found = []
    for entry in er.async_get(hass).entities.values():
        if entry.platform != "mqtt" or entry.domain != "switch":
            continue
        if not _Z2M_PERMIT_JOIN.fullmatch(str(entry.unique_id or "")):
            continue
        state = hass.states.get(entry.entity_id)
        if state is not None and state.state == "on":
            found.append(entry.entity_id)
    return sorted(found)


def _read_coordinator_updates(hass, devices: list) -> list:
    from homeassistant.helpers import entity_registry as er
    roots = {d["id"] for d in devices if d["coordinator"]}
    for entry in hass.config_entries.async_entries("bluetooth"):
        source = (entry.data or {}).get("source_device_id")
        if source:
            roots.add(source)
    registry = er.async_get(hass)
    found = []
    for state in hass.states.async_all("update"):
        if state.state != "on":
            continue
        entry = registry.async_get(state.entity_id)
        if entry is None:
            continue
        if entry.platform in _FIRMWARE_PLATFORMS or (entry.device_id and entry.device_id in roots):
            found.append(state.entity_id)
    return sorted(found)


async def collect_radio(hass) -> dict:
    """Every radio fact, each guarded on its own."""
    devices = _guarded("radio_devices", lambda: _read_devices(hass))
    present = [] if devices is None else _guarded("radio_present",
                                                  lambda: _present(hass, devices))
    zwave = _guarded("zwave_nodes", lambda: _read_zwave(hass))
    nodes, including = zwave if zwave is not None else (None, None)
    return {
        "radio_devices": devices,
        "radio_present": present,
        "zwave_nodes": nodes,
        "zwave_inclusion_active": including,
        "z2m_permit_join": _guarded("z2m_permit_join", lambda: _read_z2m_permit_join(hass)),
        "zha_permit_join": _guarded(
            "zha_permit_join",
            lambda: None if hass.config_entries.async_entries("zha") else []),
        "coordinator_updates": None if devices is None else _guarded(
            "coordinator_updates", lambda: _read_coordinator_updates(hass, devices)),
    }
