"""Nova's camera events are real event entities on its device (11.0.0),
against a real Home Assistant."""
import pytest
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .test_runtime_data import _no_real_config, _restore_nova_config, _setup  # noqa: F401
from .test_wiring_smoke import DOMAIN


@pytest.fixture(autouse=True)
def _learning(monkeypatch):
    from custom_components.nova import camera_semantic, cognitive_core
    camera_semantic.reset_dedup_state()
    monkeypatch.setattr(cognitive_core, "log_camera_event", lambda *a: True)


async def _see(hass, label="person", **over):
    from custom_components.nova import camera_semantic
    assert await camera_semantic.record_event(hass, **{
        "label": label, "camera_entity": "camera.porch", "source": "frigate", **over})
    await hass.async_block_till_done()


def _entity(hass, entry):
    return er.async_get(hass).async_get_entity_id(
        "event", DOMAIN, f"{entry.entry_id}-camera_event-porch")


async def test_a_camera_event_is_an_event_entity_on_novas_device(hass):
    entry = await _setup(hass)
    assert _entity(hass, entry) is None
    await _see(hass)

    entity_id = _entity(hass, entry)
    first = hass.states.get(entity_id)
    assert first.attributes["event_type"] == "person"
    assert (first.attributes["source"], first.attributes["area"]) == ("frigate", "porch")
    assert "Porch" in first.name
    device = dr.async_get(hass).async_get(er.async_get(hass).async_get(entity_id).device_id)
    assert (DOMAIN, entry.entry_id) in device.identifiers
    assert not [s for s in hass.states.async_all() if s.domain == "camera_event"]

    await _see(hass, "package", package_state="delivered")
    second = hass.states.get(entity_id)
    assert second.attributes["event_type"] == "package_delivered"
    assert second.state > first.state


async def test_the_entity_is_there_after_a_reload_and_keeps_a_new_name(hass):
    from custom_components.nova import camera_semantic
    entry = await _setup(hass)
    await _see(hass)
    er.async_get(hass).async_update_entity(_entity(hass, entry), new_entity_id="event.my_porch")
    await hass.async_block_till_done()
    assert camera_semantic.live_entity_id("camera_event.porch") == "event.my_porch"

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert camera_semantic.live_entity_id("camera_event.porch") is None
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("event.my_porch").attributes["event_type"] == "person"
    assert camera_semantic.live_entity_id("camera_event.porch") == "event.my_porch"


async def test_two_events_at_once_make_one_entity_with_the_last(hass):
    from homeassistant.helpers.dispatcher import async_dispatcher_send
    from custom_components.nova.camera_semantic import SIGNAL_CAMERA_EVENT
    entry = await _setup(hass)
    async_dispatcher_send(hass, SIGNAL_CAMERA_EVENT, "porch", "person", "eufy")
    async_dispatcher_send(hass, SIGNAL_CAMERA_EVENT, "porch", "vehicle", "eufy")
    await hass.async_block_till_done()
    assert hass.states.get(_entity(hass, entry)).attributes["event_type"] == "vehicle"


async def test_a_deleted_entity_comes_back_with_the_next_event_only(hass):
    entry = await _setup(hass)
    await _see(hass)
    er.async_get(hass).async_remove(_entity(hass, entry))
    await hass.async_block_till_done()
    assert _entity(hass, entry) is None
    await _see(hass, "vehicle")
    assert hass.states.get(_entity(hass, entry)).attributes["event_type"] == "vehicle"


async def test_an_event_that_waited_is_reported_once(hass):
    """A rename adds the entity again. An event that waited for the first
    time must not come back with the second."""
    from custom_components.nova import camera_semantic
    entry, registry = await _setup(hass), er.async_get(hass)
    await _see(hass)
    camera_semantic.event_entities.pop("porch").seen("animal", "eufy")   # still being added
    registry.async_update_entity(_entity(hass, entry), new_entity_id="event.first_name")
    await hass.async_block_till_done()
    assert hass.states.get("event.first_name").attributes["event_type"] == "animal"
    await _see(hass, "vehicle")
    registry.async_update_entity("event.first_name", new_entity_id="event.second_name")
    await hass.async_block_till_done()
    assert hass.states.get("event.second_name").attributes["event_type"] == "vehicle"


async def test_areas_in_any_script_get_their_own_entity(hass):
    from homeassistant.helpers import area_registry as ar
    from custom_components.nova import camera_semantic
    entry, areas, registry = await _setup(hass), ar.async_get(hass), er.async_get(hass)
    for number, name in enumerate(("Вход", "Гараж", "Küche", "Front Door")):
        camera = registry.async_get_or_create("camera", "demo", str(number)).entity_id
        registry.async_update_entity(camera, area_id=areas.async_create(name).id)
        await _see(hass, camera_entity=camera)
    prefix = f"{entry.entry_id}-camera_event-"
    assert {e.unique_id.removeprefix(prefix) for e in
            er.async_entries_for_config_entry(registry, entry.entry_id)
            if e.unique_id.startswith(prefix)} == {"vkhod", "garazh", "kuche", "front_door"}
    assert camera_semantic.live_entity_id("camera_event.front_door") == "event.nova_front_door_camera_event"
