"""Update approvals against Home Assistant's real update, entity, device and
repairs registries, on both CI cores. A fake store integration (named as
HACS, which both cores know as a custom integration) offers one integration
update, and a card update when a test asks."""
import time
import types

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.setup import async_setup_component

from custom_components.nova.updates import watch as uw

from homeassistant.config_entries import ConfigFlow

from .ha_test_common import (MockConfigEntry, MockModule, mock_config_flow, mock_integration,
                             mock_platform)

T0 = time.time() - 1000
ON = {"update_approvals_enabled": True}


class DemoUpdate(UpdateEntity):
    _attr_supported_features = UpdateEntityFeature.INSTALL | UpdateEntityFeature.RELEASE_NOTES

    def __init__(self, uid, name, model):
        self._attr_unique_id = uid
        self._attr_name = name
        self._attr_installed_version = "1.0.0"
        self._attr_latest_version = "1.1.0"
        self._attr_device_info = DeviceInfo(identifiers={("hacs", uid)}, name=name, model=model)

    async def async_release_notes(self):
        return "## 1.1.0\nFixes the login loop."


async def _setup(hass, card=False):
    async def setup_store(hass_, entry):
        await hass_.config_entries.async_forward_entry_setups(entry, ["update"])
        return True
    mock_integration(hass, MockModule("hacs", async_setup_entry=setup_store), built_in=False)

    async def async_setup_entry(hass_, entry, async_add_entities):
        async_add_entities([DemoUpdate("4242", "Demo Lights", "integration")]
                           + ([DemoUpdate("5151", "Demo Card", "plugin")] if card else []))
    mock_platform(hass, "hacs.update", types.SimpleNamespace(async_setup_entry=async_setup_entry),
                  built_in=False)
    assert await async_setup_component(hass, "update", {})
    entry = MockConfigEntry(domain="hacs")
    entry.add_to_hass(hass)
    mock_platform(hass, "hacs.config_flow", None, built_in=False)
    with mock_config_flow("hacs", ConfigFlow):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


def _watch(hass, tmp_path, sent):
    async def send(payload):
        sent.append(payload)
        return ["notify.mobile_app_admin"]

    async def deliver(hass_, req, push=None):
        return types.SimpleNamespace(pushed=await push("r1"))

    async def summarise(hass_, name, old, new, notes):
        return f"{len(notes or '')} characters of notes"

    watch = uw.UpdateWatch(hass, deliver=deliver, send=send, summarise=summarise,
                           state_path=tmp_path / "u.json")
    watch.started(T0)
    return watch


async def test_a_real_update_entity_is_found_and_its_notes_read(hass, tmp_path):
    await _setup(hass)
    sent = []
    rows = await _watch(hass, tmp_path, sent).run_once(ON, T0 + 301)
    assert [r["name"] for r in rows] == ["Demo Lights"]
    assert rows[0]["summary"] == "30 characters of notes"
    assert sent[-1]["data"]["actions"][0]["uri"] == (
        "/config/updates?more-info-entity-id=update.demo_lights")
    assert sent[-1]["message"] == "Demo Lights 1.0.0 → 1.1.0: 30 characters of notes"


async def test_a_card_update_is_a_candidate_too(hass):
    await _setup(hass, card=True)
    assert [c.name for c in uw.find_candidates(hass)] == ["Demo Card", "Demo Lights"]


async def test_scheduled_run_builds_the_watcher_once(hass):
    runtime = types.SimpleNamespace(update_watch=None)
    assert await uw.scheduled_run(hass, runtime, {"update_approvals_enabled": False}, T0) == []
    first = runtime.update_watch
    await uw.scheduled_run(hass, runtime, {"update_approvals_enabled": False}, T0 + 60)
    assert runtime.update_watch is first


async def test_a_new_version_is_looked_at_again(hass, tmp_path):
    await _setup(hass)
    watch = _watch(hass, tmp_path, [])
    await watch.run_once(ON, T0 + 301)
    unsub = uw.async_listen(hass, runtime_of=lambda h: types.SimpleNamespace(update_watch=watch))
    assert not watch._dirty
    hass.states.async_set("update.demo_lights", "on", {"latest_version": "1.2.0"})
    await hass.async_block_till_done()
    assert watch._dirty
    unsub()
