"""The rename listener against Home Assistant's real entity registry: an
entity id change is saved, from the event loop, with no error logged."""
import logging
import time

from homeassistant.helpers import entity_registry as er

from custom_components.nova.repairs import renames


async def test_rename_is_saved_without_an_error(hass, tmp_path, caplog):
    store = renames.RenameStore(tmp_path / "renames.json")
    renames.async_listen(hass, store)
    reg = er.async_get(hass)
    e = reg.async_get_or_create("sensor", "fake", "u1", suggested_object_id="old")
    reg.async_update_entity(e.entity_id, new_entity_id="sensor.new")
    await hass.async_block_till_done()
    await hass.async_block_till_done()
    assert store.lookup("sensor.old", time.time())[0] == "sensor.new"
    assert not [r for r in caplog.records if r.levelno >= logging.ERROR]
