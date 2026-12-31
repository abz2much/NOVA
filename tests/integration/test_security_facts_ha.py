"""Security watch readers against a REAL Home Assistant: reading exposure
must write nothing, and the auth inventory never carries a token value."""
import copy
from types import SimpleNamespace

import pytest
from homeassistant.components.homeassistant.const import DATA_EXPOSED_ENTITIES
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.nova.security import facts_ha


async def _lock(hass, object_id="front_door", options=None):
    registry = er.async_get(hass)
    entry = registry.async_get_or_create("lock", "demo", f"lock-{object_id}",
                                         suggested_object_id=object_id)
    if options:
        for assistant, opts in options.items():
            registry.async_update_entity_options(entry.entity_id, assistant, opts)
    hass.states.async_set(entry.entity_id, "locked", {"friendly_name": "Front door"})
    return entry.entity_id


async def test_exposure_read_writes_nothing(hass):
    assert await async_setup_component(hass, "homeassistant", {})
    lock = await _lock(hass)
    registry = er.async_get(hass)
    garage = registry.async_get_or_create("cover", "demo", "cover-garage",
                                          suggested_object_id="garage",
                                          original_device_class="garage").entity_id
    hass.states.async_set(garage, "closed", {"device_class": "garage"})
    store = hass.data[DATA_EXPOSED_ENTITIES]
    before = {e: copy.deepcopy(dict(registry.async_get(e).options)) for e in (lock, garage)}
    before_legacy = dict(store.entities)

    exposed = facts_ha.collect_sync(hass, only=("exposed_sensitive",))["exposed_sensitive"]

    assert {e: dict(registry.async_get(e).options) for e in (lock, garage)} == before
    assert dict(store.entities) == before_legacy
    # No assistant has been offered them yet.
    assert exposed["conversation"] == exposed["cloud.alexa"] == []
    # Once one asks, Home Assistant saves its answer: covers are exposed to
    # Assist by default, locks are not, and nothing is to Alexa.
    from homeassistant.components.homeassistant.exposed_entities import async_should_expose
    for assistant in ("conversation", "cloud.alexa"):
        for eid in (lock, garage):
            async_should_expose(hass, assistant, eid)
    exposed = facts_ha.collect_sync(hass, only=("exposed_sensitive",))["exposed_sensitive"]
    assert exposed["conversation"] == [garage]
    assert exposed["cloud.alexa"] == []


async def test_stored_setting_wins(hass):
    assert await async_setup_component(hass, "homeassistant", {})
    eid = await _lock(hass, "back_door", {"conversation": {"should_expose": False},
                                          "cloud.alexa": {"should_expose": True}})
    exposed = facts_ha.collect_sync(hass, only=("exposed_sensitive",))["exposed_sensitive"]
    assert eid not in exposed["conversation"]
    assert exposed["cloud.alexa"] == [eid]


async def test_auth_inventory_has_no_token_values(hass, hass_admin_user):
    users, tokens = await facts_ha.read_auth(hass)
    assert any(u["id"] == hass_admin_user.id and u["is_admin"] for u in users)
    for token in tokens:
        assert set(token) == {"id", "user_id", "type", "client_name", "created"}


async def test_addons_off_ha_os_is_none(hass):
    assert facts_ha.collect_sync(hass, only=("addons",)) == {"addons": None}


async def test_whole_collection_runs(hass):
    assert await async_setup_component(hass, "homeassistant", {})
    await _lock(hass)
    facts = await facts_ha.collect_ha(hass)
    assert facts["auth_users"] is not None
    assert facts["security_unavailable"] == {}
    assert facts["trusted_networks_bypass"] is False


async def test_router_updates_are_left_to_the_router_check(hass):
    from homeassistant.helpers import device_registry as dr
    from .conftest import MockConfigEntry
    unifi = MockConfigEntry(domain="unifi")
    unifi.add_to_hass(hass)
    dev = dr.async_get(hass).async_get_or_create(config_entry_id=unifi.entry_id,
                                                 identifiers={("unifi", "gw")})
    upd = er.async_get(hass).async_get_or_create("update", "unifi", "gw-fw", device_id=dev.id,
                                                 config_entry=unifi)
    hass.states.async_set(upd.entity_id, "on")
    (row,) = facts_ha.collect_sync(hass, only=("updates",))["updates"]
    assert row["router"] is True and row["security"] is False


async def test_app_reader_imports_work_on_this_home_assistant(hass, monkeypatch):
    """The app reader's imports are only reached on Home Assistant OS, so CI
    never ran them. Force that path: before the Supervisor data loads the
    reader returns None, it does not raise."""
    from homeassistant.helpers import hassio as hassio_helper
    monkeypatch.setattr(hassio_helper, "is_hassio", lambda hass: True)
    assert facts_ha._read_addons(hass) is None


async def test_app_reader_reads_the_supervisor_shapes(hass, monkeypatch):
    """Rows built from the shapes Home Assistant's Supervisor helpers return."""
    from homeassistant.components import hassio
    from homeassistant.helpers import hassio as hassio_helper
    monkeypatch.setattr(hassio_helper, "is_hassio", lambda hass: True)
    monkeypatch.setattr(hassio, "get_addons_list", lambda hass: [
        {"slug": "core_example", "name": "Example app", "state": "started"}])
    monkeypatch.setattr(hassio, "get_addons_info", lambda hass: {
        "core_example": {"network": {"8080/tcp": 8080, "53/udp": None},
                         "protected": False, "state": "started"}})
    assert facts_ha._read_addons(hass) == [{
        "slug": "core_example", "name": "Example app", "ports": [8080],
        "protected": False, "running": True, "info_known": True}]


@pytest.mark.parametrize(("logged_in", "remote", "remote_ui"), [
    (True, True, True), (True, False, False), (False, True, False)])
async def test_cloud_login_and_remote_access(hass, logged_in, remote, remote_ui):
    hass.config.components.add("cloud")
    hass.data["cloud"] = SimpleNamespace(
        is_logged_in=logged_in,
        client=SimpleNamespace(prefs=SimpleNamespace(remote_enabled=remote, remote_domain=None)),
        remote=SimpleNamespace(instance_domain="example.ui.nabu.casa"))
    assert facts_ha.collect_sync(hass, only=("cloud_remote_ui", "cloud_logged_in")) == {
        "cloud_remote_ui": remote_ui, "cloud_logged_in": logged_in}


async def test_without_cloud_there_is_no_remote_access(hass):
    assert facts_ha.collect_sync(hass, only=("cloud_remote_ui", "cloud_logged_in")) == {
        "cloud_remote_ui": False, "cloud_logged_in": False}


async def test_a_garage_door_nobody_asked_about_is_reported_after_startup(hass):
    """Home Assistant saves its answer for every entity when it starts, and
    for each one added later, so the watch misses none."""
    registry = er.async_get(hass)

    def garage(name):
        eid = registry.async_get_or_create("cover", "demo", name, suggested_object_id=name,
                                           original_device_class="garage").entity_id
        hass.states.async_set(eid, "closed", {"device_class": "garage"})
        return eid
    first = garage("garage")
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    await hass.async_block_till_done()
    later = garage("side_garage")
    await hass.async_block_till_done()
    exposed = facts_ha.collect_sync(hass, only=("exposed_sensitive",))["exposed_sensitive"]
    assert exposed["conversation"] == [first, later]
