"""A spoken "turn off the lights" means the room it was spoken in, through
the real conversation stack and Home Assistant's own registries. The light
services are fakes registered on the test hass."""
import pytest
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .test_voice_confirm_turn import _say, _setup
from .test_wiring_smoke import _make_entry  # noqa: F401  (same entry as _setup_nova)


@pytest.mark.parametrize("text, rooms", [
    ("turn off the lights", {"living"}),
    ("turn off all the lights", {"living", "work"}),
])
async def test_the_lights_of_the_room_spoken_in(hass, tmp_path, monkeypatch, text, rooms):
    entity_id, living, _sat, work, _calls, _pc = await _setup(hass, monkeypatch, tmp_path)
    lights = {}
    for slug, device_id in (("living", living), ("work", work)):
        area = ar.async_get(hass).async_create(f"{slug} area")
        dr.async_get(hass).async_update_device(device_id, area_id=area.id)
        light = er.async_get(hass).async_get_or_create("light", "test", slug)
        er.async_get(hass).async_update_entity(light.entity_id, area_id=area.id)
        hass.states.async_set(light.entity_id, "on")
        lights[light.entity_id] = slug
    touched = set()

    async def turn_off(call):
        ids = call.data["entity_id"]
        for eid in [ids] if isinstance(ids, str) else ids:
            touched.add(lights[eid])
            hass.states.async_set(eid, "off")
    hass.services.async_register("light", "turn_off", turn_off)
    await _say(hass, entity_id, text, living)
    await hass.async_block_till_done()
    assert touched == rooms
