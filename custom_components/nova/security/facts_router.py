"""Security watch: facts about the home network, as router integrations see it.

No MAC, IP address or hostname leaves this module. Each address is turned
into a salted key at once. Every fact is guarded: one that cannot be read
is None ("not checked").
"""
from __future__ import annotations

import ipaddress
import logging
import re
from typing import Any, Callable

from .facts_ha import DISCOVERY_SOURCES, ROUTER_PLATFORMS, clean_label
from .pseudonym import is_randomized_mac, key_for

_LOGGER = logging.getLogger(__name__)

_SEPARATED = re.compile(r"[0-9a-f]{2}([:-])(?:[0-9a-f]{2}\1){4}[0-9a-f]{2}")
_DOTTED = re.compile(r"[0-9a-f]{4}\.[0-9a-f]{4}\.[0-9a-f]{4}")
_BARE = re.compile(r"[0-9a-f]{12}")
# Integrations whose entities never vouch for a device on their own.
_NEVER_VOUCH = frozenset(ROUTER_PLATFORMS) | frozenset(DISCOVERY_SOURCES) | {
    "device_tracker", "nmap_tracker"}
_NO_VALUE = ("unknown", "unavailable", "")


def normalize_mac(value) -> str | None:
    """A MAC in lower-case colon form, or None when the text is not a MAC.

    Stored keys depend on this exact form.
    """
    if not isinstance(value, str):
        return None
    text = value.strip().lower()
    if not (_SEPARATED.fullmatch(text) or _DOTTED.fullmatch(text) or _BARE.fullmatch(text)):
        return None
    digits = re.sub(r"[^0-9a-f]", "", text)
    return ":".join(digits[i:i + 2] for i in range(0, 12, 2))


def _guarded(name: str, read: Callable[[], Any]) -> Any:
    try:
        return read()
    except Exception as exc:
        _LOGGER.debug("security watch: %s not read: %s", name, exc)
        return None


def _router_trackers(hass) -> list[tuple[Any, str]]:
    """(state, normalised MAC) for every tracker a router reports."""
    found = []
    for state in hass.states.async_all("device_tracker"):
        if state.attributes.get("source_type") != "router":
            continue
        mac = normalize_mac(state.attributes.get("mac"))
        if mac:
            found.append((state, mac))
    return found


def _vouched(hass, devices, entities, mac: str, skip: set) -> bool:
    """True when the MAC's registry device has an entity from an integration
    that is not a router, a discovery source or a tracker."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    # Each integration can have its own device for the same address.
    for device in devices.async_get_devices(connections={(dr.CONNECTION_NETWORK_MAC, mac)}):
        for entity in er.async_entries_for_device(entities, device.id):
            if entity.domain == "device_tracker" or not entity.config_entry_id:
                continue
            entry = hass.config_entries.async_get_entry(entity.config_entry_id)
            if entry is not None and entry.domain not in skip:
                return True
    return False


def _optional_label(value) -> str | None:
    return clean_label(value) or None


def _read_clients(hass, salt: str, trackers: list) -> list | None:
    if not trackers:
        return None
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    devices, entities = dr.async_get(hass), er.async_get(hass)
    platforms = {}
    for state, _mac in trackers:
        entry = entities.async_get(state.entity_id)
        platforms[state.entity_id] = entry.platform if entry is not None else None
    skip = set(_NEVER_VOUCH) | {p for p in platforms.values() if p}
    rows = []
    for state, mac in trackers:
        attrs = state.attributes
        vlan, guest = attrs.get("vlan"), attrs.get("is_guest")
        rows.append({
            "key": key_for(salt, "mac", mac),
            "randomized": is_randomized_mac(mac),
            "connected": state.state == "home",
            "name": _optional_label(attrs.get("friendly_name")),
            "maker": _optional_label(attrs.get("oui")),
            "integration": platforms[state.entity_id],
            "vlan": vlan if isinstance(vlan, int) and not isinstance(vlan, bool) else None,
            "is_guest": guest if isinstance(guest, bool) else None,
            "essid": _optional_label(attrs.get("essid")),
            "trusted_by_registry": _vouched(hass, devices, entities, mac, skip),
        })
    rows.sort(key=lambda r: (r["key"], r["integration"] or ""))
    return rows


def _on_ids(hass, entries: list) -> list | None:
    if not entries:
        return None
    on = []
    for entry in entries:
        state = hass.states.get(entry.entity_id)
        if state is not None and state.state == "on":
            on.append(entry.entity_id)
    return sorted(on)


def _read_port_forwards(hass) -> list | None:
    from homeassistant.helpers import entity_registry as er
    entries = [e for e in er.async_get(hass).entities.values()
               if e.platform == "unifi" and e.domain == "switch"
               and str(e.unique_id or "").startswith("port_forward-")]
    return _on_ids(hass, entries)


def _read_router_updates(hass) -> list | None:
    from homeassistant.helpers import entity_registry as er
    entries = [e for e in er.async_get(hass).entities.values()
               if e.domain == "update" and e.platform in ROUTER_PLATFORMS]
    return _on_ids(hass, entries)


def _port_count(text: str) -> int | None:
    try:
        number = float(text)
    except (TypeError, ValueError):
        return None
    if not number.is_integer() or not 0 <= number <= 65535:
        return None
    return int(number)


def _public_ip_key(salt: str, text: str) -> str | None:
    try:
        address = ipaddress.ip_address(text.strip())
    except ValueError:
        return None
    if address.is_unspecified:
        return None
    return key_for(salt, "ip", text)


def _read_upnp(hass, salt: str) -> dict | None:
    if not hass.config_entries.async_loaded_entries("upnp"):
        return None
    from homeassistant.helpers import entity_registry as er
    enabled = None
    public_ip_key = None
    mappings = None
    for entry in er.async_get(hass).entities.values():
        if entry.platform != "upnp" or entry.disabled_by is not None:
            continue
        state = hass.states.get(entry.entity_id)
        if state is None or str(state.state).strip() in _NO_VALUE:
            continue
        enabled = True
        unique_id = str(entry.unique_id or "")
        if entry.domain != "sensor":
            continue
        if unique_id.endswith("_port_mapping_number_of_entries"):
            mappings = _port_count(state.state)
        elif unique_id.endswith("_ip"):
            public_ip_key = _public_ip_key(salt, str(state.state))
    return {"enabled": enabled, "public_ip_key": public_ip_key, "port_mappings": mappings}


def derived_facts(facts: dict) -> dict:
    """Facts some checks need on their own, so a check that cannot look says
    "Not checked" instead of passing: the UPnP/IGD port mapping count (its
    sensor is off by default) and whether the router reports guest Wi-Fi."""
    upnp = facts.get("upnp")
    clients = facts.get("router_clients")
    guest_known = clients is not None and any(
        isinstance(c.get("is_guest"), bool) for c in clients)
    return {
        "upnp_port_mappings": upnp.get("port_mappings") if isinstance(upnp, dict) else None,
        "router_guest_wifi": True if guest_known else None,
    }


async def collect_router(hass, salt: str) -> dict:
    """Every network fact, each guarded on its own."""
    trackers = _guarded("router_clients", lambda: _router_trackers(hass))
    facts = {
        "router_clients": None if trackers is None else _guarded(
            "router_clients", lambda: _read_clients(hass, salt, trackers)),
        "unifi_port_forwards": _guarded("unifi_port_forwards",
                                        lambda: _read_port_forwards(hass)),
        "router_updates": _guarded("router_updates", lambda: _read_router_updates(hass)),
        "upnp": _guarded("upnp", lambda: _read_upnp(hass, salt)),
    }
    facts.update(derived_facts(facts))
    return facts
