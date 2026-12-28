"""Security watch radio readers against a REAL device registry: devices are
classified by the integration that owns them, Zigbee2MQTT by its MQTT
identifiers, and a Z-Wave JS entry without a ready client is "not read"."""
from types import SimpleNamespace

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.nova.security import facts_radio

from .conftest import MockConfigEntry


@pytest.fixture(autouse=True)
async def _no_real_unload(hass):
    """The entries are only marked loaded; teardown must not unload the real
    integrations behind them."""
    yield
    for entry in hass.config_entries.async_entries():
        entry.mock_state(hass, ConfigEntryState.NOT_LOADED)


def _entry(hass, domain, loaded=True):
    entry = MockConfigEntry(domain=domain,
                            state=ConfigEntryState.LOADED if loaded else ConfigEntryState.NOT_LOADED)
    entry.add_to_hass(hass)
    return entry


async def test_radio_classifies_by_integration(hass):
    devices = dr.async_get(hass)
    zha, matter, mqtt = _entry(hass, "zha"), _entry(hass, "matter"), _entry(hass, "mqtt")
    coord = devices.async_get_or_create(config_entry_id=zha.entry_id,
                                        identifiers={("zha", "coordinator")}, name="Coordinator")
    devices.async_get_or_create(config_entry_id=zha.entry_id, identifiers={("zha", "plug")},
                                name="Hall plug", manufacturer="Acme", via_device_id=coord.id)
    devices.async_get_or_create(config_entry_id=matter.entry_id,
                                identifiers={("matter", "bulb")}, name="Bulb")
    devices.async_get_or_create(config_entry_id=mqtt.entry_id,
                                identifiers={("mqtt", "zigbee2mqtt_0x00124b0001020304")},
                                name="Z2M sensor")
    devices.async_get_or_create(config_entry_id=mqtt.entry_id,
                                identifiers={("mqtt", "some_other_mqtt_thing")}, name="Not radio")

    facts = await facts_radio.collect_radio(hass)

    by_name = {d["name"]: d for d in facts["radio_devices"]}
    assert set(by_name) == {"Coordinator", "Hall plug", "Bulb", "Z2M sensor"}
    assert by_name["Coordinator"]["coordinator"] is True
    assert by_name["Hall plug"]["coordinator"] is False
    assert by_name["Z2M sensor"]["protocol"] == "zigbee"
    assert by_name["Bulb"]["protocol"] == "matter"
    assert sorted(facts["radio_present"]) == ["matter", "zigbee"]
    assert facts["zha_permit_join"] is None              # ZHA is there but cannot be read
    assert facts["zwave_nodes"] == {} and facts["zwave_inclusion_active"] is False
    assert coord.id in {d["id"] for d in facts["radio_devices"]}


async def test_zwave_without_ready_client_is_not_read(hass):
    entry = _entry(hass, "zwave_js")
    entry.runtime_data = None
    facts = await facts_radio.collect_radio(hass)
    assert facts["zwave_nodes"] is None and facts["zwave_inclusion_active"] is None


async def test_z2m_permit_join_switch_on(hass):
    mqtt = _entry(hass, "mqtt")
    reg = er.async_get(hass)
    sw = reg.async_get_or_create("switch", "mqtt", "bridge_0x00124b0001020304_permit_join_zigbee2mqtt",
                                 config_entry=mqtt, suggested_object_id="z2m_permit_join")
    hass.states.async_set(sw.entity_id, "on")
    facts = await facts_radio.collect_radio(hass)
    assert facts["z2m_permit_join"] == [sw.entity_id]
    hass.states.async_set(sw.entity_id, "off")
    assert (await facts_radio.collect_radio(hass))["z2m_permit_join"] == []


async def test_zwave_set_up_but_not_loaded_is_not_read(hass):
    _entry(hass, "zwave_js", loaded=False)
    facts = await facts_radio.collect_radio(hass)
    assert facts["zwave_nodes"] is None and facts["zwave_inclusion_active"] is None


def _zwave_network(hass, inclusion_state=0, driver=True):
    """A loaded Z-Wave JS entry: a controller, a lock and a sensor that has
    never been interviewed."""
    entry = _entry(hass, "zwave_js")
    controller = SimpleNamespace(home_id=1234, inclusion_state=inclusion_state)
    client = SimpleNamespace(driver=SimpleNamespace(controller=controller) if driver else None)
    controller.nodes = {
        1: SimpleNamespace(node_id=1, client=client, is_controller_node=True,
                           highest_security_class=None),
        2: SimpleNamespace(node_id=2, client=client, is_controller_node=False,
                           highest_security_class=2),
        3: SimpleNamespace(node_id=3, client=client, is_controller_node=False,
                           highest_security_class=None)}
    entry.runtime_data = SimpleNamespace(client=client)
    registry = dr.async_get(hass)
    ids = {node_id: registry.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("zwave_js", f"1234-{node_id}")}).id
        for node_id in controller.nodes}
    # Left behind when node 2 was replaced, and one not joined yet.
    for old in ("1234-2-99:1:1", "provision_12345"):
        registry.async_get_or_create(config_entry_id=entry.entry_id,
                                     identifiers={("zwave_js", old)})
    return ids


@pytest.mark.parametrize(("state", "including"), [(0, False), (1, True), (None, False)])
async def test_zwave_nodes_and_inclusion(hass, state, including):
    ids = _zwave_network(hass, state)
    facts = await facts_radio.collect_radio(hass)
    assert facts["zwave_nodes"] == {ids[2]: 2, ids[3]: None}
    assert facts["zwave_inclusion_active"] is including


async def test_one_zwave_network_not_ready_leaves_both_facts_unread(hass):
    _zwave_network(hass)
    _zwave_network(hass, driver=False)
    facts = await facts_radio.collect_radio(hass)
    assert facts["zwave_nodes"] is None and facts["zwave_inclusion_active"] is None
