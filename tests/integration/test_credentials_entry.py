"""Provider keys in the config entry, on a real hass: first start, reload,
restart, the panel's commands and the reinstall import. Nova only ever reads
secrets.yaml."""
from __future__ import annotations

import json
from unittest.mock import patch

import pytest
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.core import CoreState
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from .ha_test_common import MockConfigEntry

SECRETS = 'wifi: "pw"\nnova_groq_api_key: "groq-A"\n'


@pytest.fixture
def home(hass, tmp_path):
    """The config folder, with one groq key in an old secrets.yaml line."""
    from custom_components.nova import repair_notices
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "nova").mkdir()
    (tmp_path / "secrets.yaml").write_text(SECRETS)
    for state in (repair_notices._cred_state, repair_notices._leftover_state):
        state.update(dict.fromkeys(state))
    return tmp_path


@pytest.fixture
def clients():
    """The key each start-up AI client was built with, in order."""
    from custom_components import nova
    keys, real = [], nova.create_provider

    def spy(provider, key, model, base_url):
        keys.append(key)
        return real(provider, key, model, base_url)
    with patch.object(nova, "create_provider", spy):
        yield keys


async def _start(hass, data=None, options=None):
    assert await async_setup_component(hass, "homeassistant", {})
    entry = MockConfigEntry(domain="nova", unique_id="nova", options=options or {},
                            data={"llm_provider": "groq", "schema_version": 10, **(data or {})})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _reload(hass, entry):
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()


def _config(home, **values):
    (home / "nova/config.json").write_text(json.dumps(values))


def _saved(home):
    return json.loads((home / "nova/config.json").read_text())


def _issue(hass, name):
    return ir.async_get(hass).async_get_issue("nova", name)


async def test_the_first_start_uses_the_key_from_secrets_and_leaves_the_file(hass, home, clients):
    entry = await _start(hass)
    assert clients == ["groq-A"] and entry.data["groq_api_key"] == "groq-A"
    assert (home / "secrets.yaml").read_text() == SECRETS
    assert "groq_api_key" not in _saved(home)


async def test_an_unreadable_secrets_file_is_tried_again(hass, home):
    (home / "secrets.yaml").write_text('"broken')
    entry = await _start(hass)
    assert "groq_api_key" not in entry.data
    (home / "secrets.yaml").write_text(SECRETS)
    await _reload(hass, entry)
    assert entry.data["groq_api_key"] == "groq-A"


async def test_config_json_copies_go_only_while_home_assistant_starts(hass, home):
    _config(home, groq_api_key="older")
    entry = await _start(hass)
    await _reload(hass, entry)
    assert _saved(home)["groq_api_key"] == "older"      # the entry may not be on disk yet
    hass.set_state(CoreState.not_running)
    await _reload(hass, entry)
    hass.set_state(CoreState.running)
    assert "groq_api_key" not in _saved(home) and entry.data["groq_api_key"] == "groq-A"


async def test_an_undecided_config_json_key_is_never_deleted(hass, home):
    (home / "secrets.yaml").write_text('"broken')
    _config(home, openai_api_key="only-copy")
    hass.set_state(CoreState.not_running)
    await _start(hass, {"credentials_in_entry": True})
    hass.set_state(CoreState.running)
    assert _saved(home)["openai_api_key"] == "only-copy"


async def test_an_unclear_shared_key_is_reported_on_every_start(hass, home):
    from custom_components.nova import repair_notices
    (home / "secrets.yaml").write_text('nova_api_key: "mystery"\n')
    entry = await _start(hass, {"llm_provider": "ollama",
                                "llm_base_url": "http://localhost:11434"})
    assert _issue(hass, "credential_migration_ambiguous")
    ir.async_delete_issue(hass, "nova", "credential_migration_ambiguous")   # as after a restart
    repair_notices._cred_state["active"] = False
    await _reload(hass, entry)
    assert _issue(hass, "credential_migration_ambiguous")


async def test_the_leftover_notice_names_the_lines_and_clears(hass, home):
    entry = await _start(hass)
    assert _issue(hass, "secrets_yaml_leftovers").translation_placeholders == {
        "names": "nova_groq_api_key"}
    (home / "secrets.yaml").write_text('wifi: "pw"\n')
    await _reload(hass, entry)
    assert _issue(hass, "secrets_yaml_leftovers") is None


async def test_saving_a_key_reloads_nova_once_and_the_panel_stays(hass, home, clients):
    from custom_components.nova import credentials
    await _start(hass)
    there = []
    hass.bus.async_listen("panels_updated", lambda _event: there.append("nova" in hass.data[DATA_PANELS]))
    for _ in range(2):                                  # the same key again changes nothing
        assert credentials.async_update_credentials(hass, {"groq": "groq-B"})
        await hass.async_block_till_done()
    assert clients == ["groq-A", "groq-B"]
    assert all(there) and "nova" in hass.data[DATA_PANELS]


@pytest.mark.parametrize("how", ["disable", "remove"])
async def test_the_panel_goes_with_nova(hass, home, how):
    entry = await _start(hass)
    if how == "disable":
        await hass.config_entries.async_set_disabled_by(entry.entry_id, ConfigEntryDisabler.USER)
    else:
        await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert "nova" not in hass.data[DATA_PANELS]


async def test_the_panel_goes_when_setup_fails_early(hass, home):
    from custom_components.nova import nova_config
    entry = await _start(hass)
    # A bad address raises before anything of Nova's is built.
    assert nova_config.set_many({"llm_provider": "ollama", "ollama_base_url": "ftp://bad"})
    assert not await hass.config_entries.async_reload(entry.entry_id)
    assert "nova" not in hass.data[DATA_PANELS]


async def test_the_leftover_notice_goes_with_nova(hass, home):
    # Without Nova those lines may be the only copy of the keys.
    entry = await _start(hass)
    assert _issue(hass, "secrets_yaml_leftovers")
    await hass.config_entries.async_remove(entry.entry_id)
    assert _issue(hass, "secrets_yaml_leftovers") is None


async def test_configure_saves_and_clears_keys_in_the_entry(hass, home, clients):
    entry = await _start(hass, {"credentials_in_entry": True, "openai_api_key": "openai-A"},
                         {"openai_api_key": "older", "honorific": "Boss"})
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    flow = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"next_step_id": "credentials"})
    result = await hass.config_entries.options.async_configure(
        flow["flow_id"], {"groq_credential": "groq-B", "clear_openai": True})
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    assert entry.data["groq_api_key"] == "groq-B" and entry.data["openai_api_key"] == ""
    assert entry.options == {"honorific": "Boss"}
    assert clients[-1] == "groq-B" and (home / "secrets.yaml").read_text() == SECRETS


async def test_a_broken_secrets_file_never_puts_a_key_in_the_log(hass, home, caplog):
    caplog.set_level("DEBUG")
    (home / "secrets.yaml").write_text('nova_groq_api_key: "SECRETVALUE"\nnova_openai_api_key: SECRETVALUE: x\n')
    await _start(hass)
    assert "could not read secrets.yaml" in caplog.text
    assert "SECRETVALUE" not in caplog.text


async def test_a_key_saved_during_a_reload_is_used(hass, home, clients):
    from custom_components import nova
    from custom_components.nova import credentials
    await _start(hass)
    spy = nova.create_provider

    def save_again(provider, key, model, base_url):
        if key == "typo" and "typo" not in clients:
            hass.loop.call_soon_threadsafe(
                credentials.async_update_credentials, hass, {"groq": "right"})
        return spy(provider, key, model, base_url)
    with patch.object(nova, "create_provider", save_again):
        credentials.async_update_credentials(hass, {"groq": "typo"})
        await hass.async_block_till_done()
    assert clients[-1] == "right"


async def test_apply_right_after_a_key_save_waits_for_the_reload(hass, home, hass_ws_client):
    await _start(hass)
    ws = await hass_ws_client(hass)
    await ws.send_json({"id": 1, "type": "nova/set_credential", "provider": "openai", "value": "o"})
    await ws.send_json({"id": 2, "type": "nova/apply_ai_config", "updates": {"model": "m"}})
    replies = [(await ws.receive_json())["result"] for _ in range(2)]
    await hass.async_block_till_done()
    assert replies[0] == {"ok": True} and replies[1].get("error") != "apply_failed"


async def test_a_reinstall_keeps_each_key_with_its_provider(hass, home):
    from custom_components.nova.nova_config import effective_config
    from custom_components.nova.providers.routing import resolve_provider_credential
    (home / "secrets.yaml").write_text('nova_gemini_api_key: "gemini-A"\n')
    _config(home, llm_provider="openai", model="m", groq_api_key="old-groq")
    assert await async_setup_component(hass, "homeassistant", {})
    result = await hass.config_entries.flow.async_init("nova", context={"source": "user"})
    await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    config = effective_config(hass.config_entries.async_entries("nova")[0])
    assert {p: resolve_provider_credential(config, p) for p in ("groq", "openai", "gemini")} == {
        "groq": "old-groq", "openai": "", "gemini": "gemini-A"}
