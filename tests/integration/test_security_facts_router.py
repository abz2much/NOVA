"""Security watch router readers against a REAL Home Assistant: router
clients from any tracker with source_type router, keyed (never the raw MAC),
UniFi extras matched by registry platform and unique id, and the narrow
auto-trust rule."""
import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.nova.security import facts_router

from .conftest import MockConfigEntry

SALT = "a" * 64
MAC_PHONE = "AA:BB:CC:00:00:01"
MAC_PLUG = "aa:bb:cc:00:00:02"


@pytest.fixture(autouse=True)
async def _no_real_unload(hass):
    yield
    for entry in hass.config_entries.async_entries():
        entry.mock_state(hass, ConfigEntryState.NOT_LOADED)


def _tracker(hass, object_id, mac, **attrs):
    hass.states.async_set(f"device_tracker.{object_id}", attrs.pop("state", "home"),
                          {"source_type": "router", "mac": mac, "ip": "192.168.1.20",
                           "host_name": "secret-host", "friendly_name": object_id, **attrs})


async def test_clients_are_keyed_never_raw(hass):
    _tracker(hass, "phone", MAC_PHONE, is_guest=True, vlan=20, essid="Home")
    _tracker(hass, "laptop", "02:00:00:00:00:09", state="not_home")
    hass.states.async_set("device_tracker.gps_phone", "home", {"source_type": "gps"})
    facts = await facts_router.collect_router(hass, SALT)
    clients = {c["name"]: c for c in facts["router_clients"]}
    assert set(clients) == {"phone", "laptop"}
    assert clients["phone"]["is_guest"] is True and clients["phone"]["vlan"] == 20
    assert clients["laptop"]["randomized"] is True and clients["laptop"]["connected"] is False
    text = repr(facts)
    assert "aa:bb:cc" not in text.lower() and "192.168" not in text and "secret-host" not in text


async def test_no_router_tracker_is_not_read(hass):
    facts = await facts_router.collect_router(hass, SALT)
    assert facts["router_clients"] is None
    assert facts["unifi_port_forwards"] is None and facts["router_updates"] is None


async def test_registry_device_from_another_integration_vouches(hass):
    shelly = MockConfigEntry(domain="shelly")
    shelly.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(
        config_entry_id=shelly.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, MAC_PLUG)}, name="Plug")
    er.async_get(hass).async_get_or_create("switch", "shelly", "plug-relay", device_id=dev.id,
                                          config_entry=shelly)
    _tracker(hass, "plug", MAC_PLUG)
    _tracker(hass, "phone", MAC_PHONE)
    facts = await facts_router.collect_router(hass, SALT)
    trusted = {c["name"]: c["trusted_by_registry"] for c in facts["router_clients"]}
    assert trusted == {"plug": True, "phone": False}


async def test_unifi_port_forwards_and_updates(hass):
    unifi = MockConfigEntry(domain="unifi")
    unifi.add_to_hass(hass)
    reg = er.async_get(hass)
    pf = reg.async_get_or_create("switch", "unifi", "port_forward-abc123", config_entry=unifi,
                                 suggested_object_id="game_server")
    wlan = reg.async_get_or_create("switch", "unifi", "wlan-xyz", config_entry=unifi)
    upd = reg.async_get_or_create("update", "unifi", "device_update-11", config_entry=unifi)
    hass.states.async_set(pf.entity_id, "on")
    hass.states.async_set(wlan.entity_id, "on")
    hass.states.async_set(upd.entity_id, "on")
    _tracker(hass, "phone", MAC_PHONE)
    facts = await facts_router.collect_router(hass, SALT)
    assert facts["unifi_port_forwards"] == [pf.entity_id]
    assert facts["router_updates"] == [upd.entity_id]


async def test_upnp_sensors(hass):
    upnp = MockConfigEntry(domain="upnp", state=ConfigEntryState.LOADED)
    upnp.add_to_hass(hass)
    reg = er.async_get(hass)
    ip = reg.async_get_or_create("sensor", "upnp", "uuid:gw_ip", config_entry=upnp)
    maps = reg.async_get_or_create("sensor", "upnp", "uuid:gw_port_mapping_number_of_entries",
                                   config_entry=upnp)
    hass.states.async_set(ip.entity_id, "203.0.113.7")
    hass.states.async_set(maps.entity_id, "3")
    facts = await facts_router.collect_router(hass, SALT)
    assert facts["upnp"]["enabled"] is True
    assert facts["upnp"]["port_mappings"] == 3
    assert facts["upnp"]["public_ip_key"] and "203.0" not in facts["upnp"]["public_ip_key"]


async def test_port_mapping_sensor_off_reads_as_unknown(hass):
    """Home Assistant disables the port mapping sensor by default: the count
    is unknown, so the port mapping check says Not checked."""
    upnp = MockConfigEntry(domain="upnp", state=ConfigEntryState.LOADED)
    upnp.add_to_hass(hass)
    reg = er.async_get(hass)
    ip = reg.async_get_or_create("sensor", "upnp", "uuid:gw_ip", config_entry=upnp)
    reg.async_get_or_create("sensor", "upnp", "uuid:gw_port_mapping_number_of_entries",
                            config_entry=upnp,
                            disabled_by=er.RegistryEntryDisabler.INTEGRATION)
    hass.states.async_set(ip.entity_id, "203.0.113.7")
    facts = await facts_router.collect_router(hass, SALT)
    assert facts["upnp"]["enabled"] is True
    assert facts["upnp_port_mappings"] is None


async def test_guest_wifi_known_only_when_a_tracker_reports_it(hass):
    _tracker(hass, "phone", MAC_PHONE)
    facts = await facts_router.collect_router(hass, SALT)
    assert facts["router_clients"] and facts["router_guest_wifi"] is None
    _tracker(hass, "tablet", MAC_PLUG, is_guest=False)
    facts = await facts_router.collect_router(hass, SALT)
    assert facts["router_guest_wifi"] is True
