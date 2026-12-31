"""Following Assist's exposed entities (9.10.0) against a REAL Home
Assistant: the assistant's view leaves out exactly what Assist may not see,
and can be read from a worker thread."""
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.nova import exposure


async def _entity(hass, domain, object_id, state, options=None, **attrs):
    registry = er.async_get(hass)
    entry = registry.async_get_or_create(domain, "demo", f"{domain}-{object_id}",
                                         suggested_object_id=object_id)
    for assistant, opts in (options or {}).items():
        registry.async_update_entity_options(entry.entity_id, assistant, opts)
    hass.states.async_set(entry.entity_id, state, attrs)
    return entry.entity_id


async def _home(hass):
    assert await async_setup_component(hass, "homeassistant", {})
    return {
        # A light is exposed by default; a lock is not.
        "light": await _entity(hass, "light", "kitchen", "on"),
        "lock": await _entity(hass, "lock", "shed", "unlocked"),
        "chosen_lock": await _entity(hass, "lock", "front", "locked",
                                     {"conversation": {"should_expose": True}}),
        "hidden_light": await _entity(hass, "light", "attic", "off",
                                      {"conversation": {"should_expose": False}}),
    }


async def test_the_assistant_view_leaves_out_the_unexposed(hass, monkeypatch):
    ids = await _home(hass)
    monkeypatch.setattr(exposure, "following", lambda hass: True)
    seen = exposure.assistant_view(hass)
    assert sorted(s.entity_id for s in seen.states.async_all()) == sorted(
        [ids["light"], ids["chosen_lock"]])
    assert seen.states.get(ids["lock"]) is None
    assert seen.states.get(ids["light"]) is hass.states.get(ids["light"])


async def test_the_view_can_be_read_from_a_worker_thread(hass, monkeypatch):
    """The prompt is built in the executor, where Home Assistant's exposure
    must not be asked: it saves a new entity's default."""
    ids = await _home(hass)
    monkeypatch.setattr(exposure, "following", lambda hass: True)
    seen = exposure.assistant_view(hass)
    lights = await hass.async_add_executor_job(seen.states.async_entity_ids, "light")
    assert lights == [ids["light"]]


async def test_an_unloaded_exposure_store_shows_everything(hass, monkeypatch):
    monkeypatch.setattr(exposure, "following", lambda hass: True)
    from homeassistant.components.homeassistant.const import DATA_EXPOSED_ENTITIES
    hass.data.pop(DATA_EXPOSED_ENTITIES, None)
    assert exposure.assistant_view(hass) is hass
