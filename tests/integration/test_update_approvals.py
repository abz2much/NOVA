"""Update approvals against Home Assistant's real update, entity, device and
repairs registries, on both CI cores. A fake store integration (named as
HACS, which both cores know as a custom integration) offers one integration
update, and a card update when a test asks. Home Assistant's own restart is never called: a
fake restart service stands in for it."""
import time
import types

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.const import EVENT_CALL_SERVICE
from homeassistant.core import Context
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.setup import async_setup_component

from custom_components.nova.updates import watch as uw

from homeassistant.config_entries import ConfigFlow

from .ha_test_common import (MockConfigEntry, MockModule, mock_config_flow, mock_integration,
                             mock_platform)

T0 = time.time() - 1000      # taps use the real clock: buttons must not look old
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

    async def async_install(self, version, backup, **kwargs):
        ir.async_create_issue(self.hass, "hacs", f"restart_required_{self.unique_id}_v1.1.0",
                              is_fixable=True, severity=ir.IssueSeverity.WARNING,
                              translation_key="restart_required")
        self._attr_installed_version = self._attr_latest_version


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
                           state_path=tmp_path / "u.json", token="tok00001", log=lambda t: None,
                           repo_url="https://example.invalid/nova")
    watch.started(T0)
    return watch


def _button(sent, title):
    return next(a["action"] for a in sent[-1]["data"]["actions"] if a["title"] == title)


async def test_a_real_update_entity_is_found_and_its_notes_read(hass, tmp_path):
    await _setup(hass)
    sent = []
    rows = await _watch(hass, tmp_path, sent).run_once(ON, T0 + 301)
    assert [r["name"] for r in rows] == ["Demo Lights"]
    assert rows[0]["summary"] == "30 characters of notes"
    assert rows[0]["unique_id"] == "4242" and rows[0]["platform"] == "hacs"
    assert sent[-1]["message"] == "Demo Lights 1.0.0 → 1.1.0: 30 characters of notes"


async def test_a_card_update_is_a_candidate_too(hass):
    await _setup(hass, card=True)
    assert [c.name for c in uw.find_candidates(hass)] == ["Demo Card", "Demo Lights"]


async def test_install_runs_through_ha_as_the_admin_and_asks_to_restart(hass, hass_admin_user, tmp_path):
    await _setup(hass)
    calls = []
    hass.bus.async_listen(EVENT_CALL_SERVICE, lambda e: calls.append(e))
    restarts = []

    async def fake_restart(call):
        restarts.append(call.context.user_id)
    hass.services.async_register("homeassistant", "restart", fake_restart)

    sent = []
    watch = _watch(hass, tmp_path, sent)
    await watch.run_once(ON, T0 + 301)
    runtime = types.SimpleNamespace(update_watch=watch)
    unsub = uw.async_listen(hass, runtime_of=lambda h: runtime)
    hass.bus.async_fire("mobile_app_notification_action", {"action": _button(sent, "Install now")},
                        context=Context(user_id=hass_admin_user.id))
    await hass.async_block_till_done()
    install = [e for e in calls if e.data["domain"] == "update" and e.data["service"] == "install"]
    assert len(install) == 1 and install[0].context.user_id == hass_admin_user.id
    assert hass.states.get("update.demo_lights").state == "off"
    assert watch.installed_keys() == {"hacs|restart_required_4242_v1.1.0"}
    assert sent[-2]["message"] == "Installed: Demo Lights."
    assert sent[-1]["message"] == "Restart Home Assistant to finish Demo Lights?"
    assert restarts == []                           # nothing restarts without the second tap

    hass.bus.async_fire("mobile_app_notification_action", {"action": _button(sent, "Restart now")},
                        context=Context(user_id=hass_admin_user.id))
    await hass.async_block_till_done()
    assert restarts == [hass_admin_user.id]
    unsub()


async def test_restart_refused_by_ha_is_reported(hass, hass_admin_user, tmp_path):
    await _setup(hass)

    async def refusing_restart(call):
        raise HomeAssistantError("Config invalid: bad.yaml line 3\nmore detail")
    hass.services.async_register("homeassistant", "restart", refusing_restart)
    sent = []
    watch = _watch(hass, tmp_path, sent)
    await watch.run_once(ON, T0 + 301)
    await watch.install(["update.demo_lights|1.1.0"], hass_admin_user.id, T0 + 400)
    outcome = await watch.restart(hass_admin_user.id)
    assert outcome == "failed: HomeAssistantError: Config invalid: bad.yaml line 3"


async def test_a_non_admin_cannot_install(hass, hass_read_only_user, tmp_path):
    await _setup(hass)
    sent = []
    watch = _watch(hass, tmp_path, sent)
    await watch.run_once(ON, T0 + 301)
    assert await watch.install(["update.demo_lights|1.1.0"], hass_read_only_user.id, T0 + 400) == {
        "refused": True}
    assert hass.states.get("update.demo_lights").state == "on"


async def test_scheduled_run_builds_the_watcher_once(hass):
    runtime = types.SimpleNamespace(update_watch=None)
    assert await uw.scheduled_run(hass, runtime, {"update_approvals_enabled": False}, T0) == []
    first = runtime.update_watch
    await uw.scheduled_run(hass, runtime, {"update_approvals_enabled": False}, T0 + 60)
    assert runtime.update_watch is first
