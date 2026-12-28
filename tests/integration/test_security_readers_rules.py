"""Security watch readers against a REAL registry: the rules the other reader
tests leave open (which entities are sensitive, Z-Wave nodes and inclusion,
Zigbee2MQTT bridges, coordinator firmware, UPnP values that must be
skipped)."""
import time
from types import SimpleNamespace

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.nova.security import facts_ha, facts_radio, facts_router
from custom_components.nova.security.pseudonym import key_for

from .conftest import MockConfigEntry


@pytest.fixture(autouse=True)
async def _no_real_unload(hass):
    yield
    for entry in hass.config_entries.async_entries():
        entry.mock_state(hass, ConfigEntryState.NOT_LOADED)


def _entry(hass, domain, loaded=True, **kw):
    entry = MockConfigEntry(domain=domain, state=ConfigEntryState.LOADED if loaded
                            else ConfigEntryState.NOT_LOADED, **kw)
    entry.add_to_hass(hass)
    return entry


# ── facts_ha ────────────────────────────────────────────────────────────────

async def test_sensitive_ids_covers_words_switches_and_groups(hass):
    demo = _entry(hass, "demo")
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=demo.entry_id,
                                                 identifiers={("demo", "gate")})
    reg = er.async_get(hass)
    reg.async_get_or_create("cover", "demo", "gate-cover", device_id=dev.id,
                            suggested_object_id="drive_gate", original_device_class="gate")
    relay = reg.async_get_or_create("switch", "demo", "gate-relay", device_id=dev.id,
                                    suggested_object_id="gate_relay").entity_id
    hass.states.async_set("cover.drive_gate", "closed")
    hass.states.async_set("cover.side_entrance", "closed", {"friendly_name": "Side Door"})
    hass.states.async_set("cover.back_garage_door", "closed")
    hass.states.async_set("cover.blinds", "open", {"device_class": "blind"})
    # A garage door set up with another class still counts by its name.
    hass.states.async_set("cover.garage_shutter", "closed",
                          {"device_class": "shutter", "friendly_name": "Garage"})
    hass.states.async_set("switch.kettle", "off")
    hass.states.async_set("lock.front", "locked")
    hass.states.async_set("group.inner", "on", {"entity_id": ["lock.front"]})
    hass.states.async_set("group.outer", "on", {"entity_id": ["group.inner", "switch.kettle"]})
    hass.states.async_set("group.harmless", "on", {"entity_id": ["switch.kettle"]})

    assert facts_ha.sensitive_ids(hass) == sorted([
        "cover.back_garage_door", "cover.drive_gate", "cover.garage_shutter", "cover.side_entrance",
        "group.inner", "group.outer", "lock.front", relay])


async def test_failed_login_security_unavailable_and_updates(hass):
    from homeassistant.components import persistent_notification
    assert await async_setup_component(hass, "persistent_notification", {})
    assert facts_ha.collect_sync(hass, only=("failed_login",)) == {"failed_login": False}
    persistent_notification.async_create(hass, "Login attempt failed", notification_id="http-login")
    demo = _entry(hass, "demo")
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=demo.entry_id,
                                                 identifiers={("demo", "cam")})
    reg = er.async_get(hass)
    reg.async_get_or_create("camera", "demo", "cam", device_id=dev.id, suggested_object_id="porch")
    upd = reg.async_get_or_create("update", "demo", "cam-fw", device_id=dev.id).entity_id
    hass.states.async_set(upd, "on")
    hass.states.async_set("camera.porch", "unavailable")
    hass.states.async_set("lock.front", "locked")

    facts = facts_ha.collect_sync(hass, only=("failed_login", "security_unavailable",
                                              "updates", "http", "cloud_remote_ui"))
    assert facts["failed_login"] is True
    since = facts["security_unavailable"]
    assert set(since) == {"camera.porch"} and abs(since["camera.porch"] - time.time()) < 60
    assert facts["updates"] == [{"entity_id": upd, "on": True, "router": False, "security": True}]
    assert facts["http"] is None and facts["cloud_remote_ui"] is False


async def test_public_webhook_and_discovered_flows(hass, monkeypatch):
    assert await async_setup_component(hass, "automation", {"automation": [
        {"id": "a1", "alias": "Open hook",
         "triggers": [{"trigger": "webhook", "webhook_id": "abc", "local_only": False}],
         "actions": []},
        {"id": "a2", "alias": "Local hook",
         "triggers": [{"trigger": "webhook", "webhook_id": "def"}], "actions": []}]})
    await hass.async_block_till_done()
    monkeypatch.setattr(hass.config_entries.flow, "async_progress", lambda *a, **k: [
        {"handler": "shelly", "context": {"source": "zeroconf",
                                          "title_placeholders": {"name": "  Plug \n 2 "}}},
        {"handler": "hue", "context": {"source": "user"}},
        {"handler": "cast", "context": {"source": "dhcp"}}])
    facts = facts_ha.collect_sync(hass, only=("public_webhooks", "discovered_flows"))
    assert facts["public_webhooks"] == ["automation.open_hook"]
    assert facts["discovered_flows"] == [
        {"handler": "cast", "source": "dhcp", "title": ""},
        {"handler": "shelly", "source": "zeroconf", "title": "Plug 2"}]


# ── facts_radio ─────────────────────────────────────────────────────────────

def _zwave_client(home_id, nodes, inclusion=1):
    controller = SimpleNamespace(home_id=home_id, inclusion_state=inclusion, nodes={
        n.node_id: n for n in nodes})
    client = SimpleNamespace(driver=SimpleNamespace(controller=controller))
    for node in nodes:
        node.client = client   # as zwave-js-server's Node has
    return SimpleNamespace(client=client)


async def test_zwave_nodes_bridges_and_coordinator_updates(hass):
    devices, reg = dr.async_get(hass), er.async_get(hass)
    zw, mqtt = _entry(hass, "zwave_js"), _entry(hass, "mqtt")
    _entry(hass, "bluetooth", data={"source_device_id": "bt-dev"})
    stick = devices.async_get_or_create(config_entry_id=zw.entry_id,
                                        identifiers={("zwave_js", "77-1")}, name="Stick")
    lock = devices.async_get_or_create(config_entry_id=zw.entry_id,
                                       identifiers={("zwave_js", "77-5")}, name="Door lock",
                                       via_device_id=stick.id)
    devices.async_get_or_create(config_entry_id=zw.entry_id,
                                identifiers={("zwave_js", "provision_abc")}, name="Placeholder")
    bridge = devices.async_get_or_create(
        config_entry_id=mqtt.entry_id,
        identifiers={("mqtt", "zigbee2mqtt_bridge_0x00124b0001020304")}, name="Z2M Bridge")
    reg.async_get_or_create("lock", "zwave_js", "lock-5", device_id=lock.id,
                            suggested_object_id="door")
    zw.runtime_data = _zwave_client(77, [
        SimpleNamespace(node_id=1, is_controller_node=True, highest_security_class=None),
        SimpleNamespace(node_id=5, is_controller_node=False, highest_security_class=7),
        SimpleNamespace(node_id=9, is_controller_node=False, highest_security_class=0)])
    stick_fw = reg.async_get_or_create("update", "zwave_js", "fw-1", device_id=stick.id).entity_id
    lock_fw = reg.async_get_or_create("update", "zwave_js", "fw-5", device_id=lock.id).entity_id
    sky = reg.async_get_or_create("update", "homeassistant_sky_connect", "sky").entity_id
    for eid in (stick_fw, lock_fw, sky):
        hass.states.async_set(eid, "on")

    facts = await facts_radio.collect_radio(hass)

    by_name = {d["name"]: d for d in facts["radio_devices"]}
    assert set(by_name) == {"Stick", "Door lock", "Z2M Bridge"}
    assert by_name["Z2M Bridge"]["coordinator"] is True and by_name["Z2M Bridge"]["platform"] == "mqtt"
    assert by_name["Door lock"]["sensitive"] is True and by_name["Stick"]["sensitive"] is False
    assert facts["radio_present"] == ["zigbee", "zwave"]
    assert facts["zwave_inclusion_active"] is True
    assert facts["zwave_nodes"] == {lock.id: 7}
    assert facts["coordinator_updates"] == sorted([stick_fw, sky])
    assert by_name["Z2M Bridge"]["id"] == bridge.id


# ── facts_router ────────────────────────────────────────────────────────────

async def test_router_client_fields_and_upnp_values_skipped(hass):
    hass.states.async_set("device_tracker.tv", "home", {
        "source_type": "router", "mac": "aabb.cc00.0003", "vlan": True, "is_guest": "yes",
        "oui": "  Acme \n Corp ", "essid": "Home  Net"})
    upnp = _entry(hass, "upnp")
    reg = er.async_get(hass)
    ip = reg.async_get_or_create("sensor", "upnp", "uuid:gw_ip", config_entry=upnp)
    maps = reg.async_get_or_create("sensor", "upnp", "uuid:gw_port_mapping_number_of_entries",
                                   config_entry=upnp)
    hass.states.async_set(ip.entity_id, "0.0.0.0")
    hass.states.async_set(maps.entity_id, "70000")
    (client,) = (await facts_router.collect_router(hass, "s"))["router_clients"]
    assert client["key"] == key_for("s", "mac", "aa:bb:cc:00:00:03")
    assert client["vlan"] is None and client["is_guest"] is None
    assert client["maker"] == "Acme Corp" and client["essid"] == "Home Net"
    assert client["integration"] is None and client["trusted_by_registry"] is False
    upnp_fact = (await facts_router.collect_router(hass, "s"))["upnp"]
    assert upnp_fact == {"enabled": True, "public_ip_key": None, "port_mappings": None}
    for eid in (ip.entity_id, maps.entity_id):
        hass.states.async_set(eid, "unavailable")
    upnp_fact = (await facts_router.collect_router(hass, "s"))["upnp"]
    assert upnp_fact == {"enabled": None, "public_ip_key": None, "port_mappings": None}


# ── Home Assistant's device registry, used the supported way ───────────────

async def test_readers_use_no_deprecated_registry_call(hass, monkeypatch):
    """HA 2027.8 and 2027.9 remove async_get_device and reading
    device_registry.devices as a mapping. Every reader must avoid both."""
    reported = []
    monkeypatch.setattr(dr, "report_usage", lambda what, *a, **kw: reported.append(what))
    devices, reg = dr.async_get(hass), er.async_get(hass)
    zw, demo = _entry(hass, "zwave_js"), _entry(hass, "demo")
    lock = devices.async_get_or_create(config_entry_id=zw.entry_id,
                                       identifiers={("zwave_js", "77-5")}, name="Door lock")
    zw.runtime_data = _zwave_client(77, [
        SimpleNamespace(node_id=5, is_controller_node=False, highest_security_class=7)])
    plug = devices.async_get_or_create(
        config_entry_id=demo.entry_id,
        connections={(dr.CONNECTION_NETWORK_MAC, "aa:bb:cc:00:00:03")}, name="Plug")
    reg.async_get_or_create("switch", "demo", "plug", device_id=plug.id, config_entry=demo)
    hass.states.async_set("device_tracker.plug", "home", {
        "source_type": "router", "mac": "aa:bb:cc:00:00:03"})

    radio = await facts_radio.collect_radio(hass)
    (client,) = (await facts_router.collect_router(hass, "s"))["router_clients"]

    assert radio["zwave_nodes"] == {lock.id: 7}
    assert client["trusted_by_registry"] is True
    assert reported == []
