"""Provider keys and the Voice ID token in the config entry (credentials.py).

One rule: a field present in entry.data is decided, and a blank value means
the user cleared it. Each start fills only the absent fields, from
secrets.yaml, then config.json, then the entry's options.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

MOVED = {"credentials_in_entry": True}


@pytest.fixture
def cred(load):
    return load("credentials")


@pytest.fixture
def fill(cred):
    return cred.fill


# ── filling absent fields ──────────────────────────────────────────────────

@pytest.mark.parametrize("options,config,secrets,expected", [
    ({"groq_api_key": "o"}, {"groq_api_key": "c"}, {"nova_groq_api_key": "s"}, "s"),
    ({"groq_api_key": "o"}, {"groq_api_key": "c"}, {}, "c"),
    ({"groq_api_key": "o"}, {}, {}, "o"),
    ({}, {}, {}, "d"),
])
def test_the_first_fill_keeps_the_key_in_use(fill, options, config, secrets, expected):
    data, left, unsettled = fill({"groq_api_key": "d"}, options, config, secrets)
    assert data == {**MOVED, "groq_api_key": expected}
    assert "groq_api_key" not in left and unsettled is False


@pytest.mark.parametrize("held", ["kept", ""])
def test_a_decided_field_is_never_replaced(fill, held):
    data, _, _ = fill({**MOVED, "groq_api_key": held}, {}, {"groq_api_key": "c"},
                      {"nova_groq_api_key": "old", "nova_openai_api_key": "back"})
    assert data["groq_api_key"] == held and data["openai_api_key"] == "back"


def test_an_unreadable_secrets_file_decides_nothing(fill):
    data, options, _ = fill({"groq_api_key": "d"}, {}, {"openai_api_key": "c"}, None)
    assert data == MOVED and options == {"groq_api_key": "d"}


def test_the_voice_token_is_filled_too(fill):
    assert fill({}, {}, {}, {"nova_voice_id_token": "tok"})[0]["voice_id_token"] == "tok"


@pytest.mark.parametrize("data,expected", [
    ({"gemini_api_key": "real"}, "real"),               # an older migration wrote blank options
    ({**MOVED, "gemini_api_key": "g"}, "g"),
])
def test_a_blank_option_never_hides_a_key_and_is_removed(fill, data, expected):
    out, options, _ = fill(data, {"gemini_api_key": "", "model": "m"}, {}, {})
    assert out["gemini_api_key"] == expected and options == {"model": "m"}


def test_the_inputs_are_not_changed(fill):
    data, options = {"groq_api_key": "d"}, {"openai_api_key": "o"}
    fill(data, options, {}, {})
    assert (data, options) == ({"groq_api_key": "d"}, {"openai_api_key": "o"})


# ── the old shared key ─────────────────────────────────────────────────────

@pytest.mark.parametrize("data,config,key,field", [
    ({}, {"llm_provider": "groq"}, "anything", "groq_api_key"),
    ({}, {"llm_provider": " OpenAI "}, "anything", "openai_api_key"),
    ({"llm_provider": "groq"}, {}, "anything", "groq_api_key"),      # saved only in the entry
    ({}, {"llm_provider": "openai"}, "gsk_x", "openai_api_key"),     # the saved provider beats the shape
    ({}, {}, "sk-ant-x", "anthropic_api_key"),
    ({}, {}, "gsk_x", "groq_api_key"),
    ({}, {}, "AIzax", "gemini_api_key"),
    ({}, {}, "sk-x", "openai_api_key"),
    ({}, {"llm_provider": "ollama"}, "sk-x", "openai_api_key"),
])
def test_the_shared_key_moves_to_its_provider(fill, data, config, key, field):
    out, _, unsettled = fill(data, {}, config, {"nova_api_key": key})
    assert out[field] == key and out["api_key"] == "" and unsettled is False


@pytest.mark.parametrize("config", [{}, {"llm_provider": "ollama"}])
def test_an_unclear_shared_key_is_kept_and_reported(fill, config):
    data, _, unsettled = fill({}, {}, config, {"nova_api_key": "mystery"})
    assert data["api_key"] == "mystery" and unsettled is True


@pytest.mark.parametrize("entered,settled", [("mystery", True), ("another", False)])
def test_an_unclear_shared_key_goes_once_a_provider_holds_it(fill, entered, settled):
    data, _, unsettled = fill({**MOVED, "api_key": "mystery", "openai_api_key": entered}, {},
                              {"llm_provider": "ollama"}, {"nova_api_key": "mystery"})
    assert unsettled is not settled
    assert data["api_key"] == ("" if settled else "mystery") and data["openai_api_key"] == entered


@pytest.mark.parametrize("own", ["own", ""])
def test_the_shared_key_never_replaces_a_decided_field(fill, own):
    data, _, _ = fill({**MOVED, "groq_api_key": own}, {}, {"llm_provider": "groq"},
                      {"nova_api_key": "old"})
    assert data["groq_api_key"] == own and data["api_key"] == ""


# ── old lines the user may delete ──────────────────────────────────────────

@pytest.mark.parametrize("data,config,expected", [
    ({"groq_api_key": ""}, {}, ["nova_groq_api_key"]),
    ({"groq_api_key": "x", "openai_api_key": "o"}, {}, ["nova_groq_api_key", "nova_openai_api_key"]),
    ({"groq_api_key": "x"}, {"groq_api_key": "older"}, []),    # 9.x would bring the older copy back
    ({}, {}, []),
])
def test_leftovers_name_only_novas_own_decided_lines(cred, data, config, expected):
    lines = {"nova_openai_api_key": "o", "nova_groq_api_key": "x", "nova_imap_password": "y",
             "nova_specialist_webhook_key": "z", "wifi": "w"}
    assert cred.leftover_names(lines, data, config) == expected


# ── sequences that lost a key in earlier designs ───────────────────────────

class _Install:
    """Nova 10 starts and Nova 9 starts over one set of files."""

    def __init__(self, cred, **extra):
        self.cred, self.data, self.broken = cred, {}, False
        self.secrets = {"nova_groq_api_key": "groq-A", "nova_openai_api_key": "openai-A", **extra}

    def start(self):
        self.data = self.cred.fill(self.data, {}, {"llm_provider": "groq"},
                                   None if self.broken else self.secrets)[0]

    def nine(self):
        """9.x moves the entry's provider keys to secrets.yaml; an existing line wins."""
        for field in self.cred.CREDENTIAL_KEYS:
            if self.data.get(field):
                self.secrets.setdefault(f"nova_{field}", self.data.pop(field))
                self.data.pop(field, None)

    def tidy(self):
        for name in self.cred.leftover_names(self.secrets, self.data, {}):
            del self.secrets[name]


def test_a_broken_file_then_a_downgrade_loses_no_key(cred):
    nova = _Install(cred)
    nova.broken = True
    nova.start()
    nova.data["openai_api_key"] = "openai-B"
    nova.broken = False
    nova.nine()
    nova.start()
    nova.tidy()
    nova.start()
    assert nova.data["groq_api_key"] == "groq-A" and nova.data["openai_api_key"]


def test_a_downgrade_then_a_broken_file_loses_no_key(cred):
    nova = _Install(cred)
    nova.start()
    nova.nine()
    nova.broken = True
    nova.start()
    nova.data["groq_api_key"] = "groq-B"
    nova.broken = False
    nova.start()
    assert (nova.data["groq_api_key"], nova.data["openai_api_key"]) == ("groq-B", "openai-A")


def test_a_downgrade_with_a_voice_token_loses_no_key(cred):
    nova = _Install(cred, nova_voice_id_token="tok")
    nova.start()
    nova.nine()
    nova.start()
    assert nova.data == {**MOVED, "groq_api_key": "groq-A", "openai_api_key": "openai-A",
                         "voice_id_token": "tok"}


def test_a_cleared_key_stays_cleared_through_a_downgrade(cred):
    nova = _Install(cred)
    nova.start()
    nova.data["groq_api_key"] = ""
    nova.nine()
    nova.start()
    assert nova.data["groq_api_key"] == ""


# ── reading, saving and clearing ───────────────────────────────────────────

class _Entries:
    """hass.config_entries with one Nova entry (or none), counting real changes."""

    def __init__(self, entry):
        self.entry, self.updates = entry, 0

    def async_entries(self, domain=None):
        return [self.entry] if self.entry else []

    def async_update_entry(self, entry, *, data, options):
        changed = (data, options) != (entry.data, entry.options)
        entry.data, entry.options = data, options
        self.updates += changed
        return changed


@pytest.fixture
def world(load, cred, tmp_path, monkeypatch):
    """world(data, options, config) -> hass, over a real config.json."""
    nc = load("nova_config")

    def make(data=None, options=None, config=None):
        path = tmp_path / "config.json"
        path.write_text(json.dumps(config or {}))
        monkeypatch.setattr(nc, "CONFIG_PATH", path)
        nc._forget()
        entry = SimpleNamespace(data=dict(data or {}), options=dict(options or {}))
        return SimpleNamespace(config_entries=_Entries(entry), entry=entry, config_file=path)
    yield make
    nc._forget()


@pytest.mark.parametrize("held", ["new", ""])
def test_a_decided_field_beats_every_older_copy(load, world, held):
    hass = world({"groq_api_key": held}, {"groq_api_key": "option"}, {"groq_api_key": "config"})
    assert load("nova_config").effective_config(hass.entry)["groq_api_key"] == held


def test_an_undecided_field_still_uses_an_older_copy(load, world):
    hass = world({}, {"openai_api_key": "option"}, {"groq_api_key": "config"})
    got = load("nova_config").effective_config(hass.entry)
    assert (got["groq_api_key"], got["openai_api_key"]) == ("config", "option")


def test_the_startup_backfill_never_copies_a_key(load, world):
    hass = world()
    load("nova_config").init_from_entry(
        {**MOVED, "groq_api_key": "g", "voice_id_token": "t",
         "voice_id_token_discovered_sha256": "h", "model": "m"}, {"openai_api_key": "o"})
    assert json.loads(hass.config_file.read_text()) == {"model": "m"}


@pytest.mark.parametrize("key", ["groq_api_key", "api_key", "voice_id_token"])
def test_config_json_refuses_a_key(load, world, key):
    hass, nc = world(), load("nova_config")
    assert nc.set(key, "secret") is False
    assert "secret" not in hass.config_file.read_text()


def test_several_changes_are_one_update(cred, world):
    hass = world({"gemini_api_key": "old"})
    assert cred.async_update_credentials(hass, {"groq": " g ", " OpenAI ": "o"}, ["gemini"])
    assert hass.entry.data == {"groq_api_key": "g", "openai_api_key": "o", "gemini_api_key": ""}
    assert hass.config_entries.updates == 1


def test_a_saved_key_removes_its_option_copy(cred, world):
    hass = world({}, {"groq_api_key": "old", "model": "m"})
    cred.async_update_credentials(hass, {"groq": "new"})
    assert hass.entry.data == {"groq_api_key": "new"} and hass.entry.options == {"model": "m"}


@pytest.mark.parametrize("config", [{}, {"llm_provider": "groq"}])
def test_a_cleared_main_key_is_not_replaced_by_the_shared_one(load, cred, world, config):
    hass = world({"groq_api_key": "g", "api_key": "shared"}, {}, {**config, "groq_api_key": "old"})
    assert cred.async_update_credentials(hass, {}, ["groq"])
    assert hass.entry.data == {"groq_api_key": "", "api_key": ""}
    resolve = load("providers.routing").resolve_provider_credential
    assert resolve(load("nova_config").effective_config(hass.entry), "groq") == ""


def test_clearing_another_provider_keeps_the_shared_key(cred, world):
    hass = world({"api_key": "shared", "openai_api_key": "o"}, {}, {"llm_provider": "groq"})
    cred.async_update_credentials(hass, {}, ["openai"])
    assert hass.entry.data == {"api_key": "shared", "openai_api_key": ""}


@pytest.mark.parametrize("writes,clears", [
    ({"nope": "x"}, []), ({"groq": "  "}, []), ({"groq": "a\nb"}, []), ({"groq": "ok", "openai": ""}, []),
    ({}, ["nope"]),
])
def test_a_bad_change_changes_nothing(cred, world, writes, clears):
    hass = world({"groq_api_key": "g"})
    assert cred.async_update_credentials(hass, writes, clears) is False
    assert hass.entry.data == {"groq_api_key": "g"} and hass.config_entries.updates == 0


def test_without_an_entry_nothing_is_saved_or_found(cred, world):
    hass = world()
    hass.config_entries.entry = None
    assert cred.async_update_credentials(hass, {"groq": "g"}) is False
    assert cred.set_voice_token(hass, "tok") is False
    assert cred.get_voice_token(hass) == "" and not any(cred.credential_status(hass).values())


def test_the_status_is_yes_or_no_only(cred, world):
    hass = world({"groq_api_key": "secret", "openai_api_key": ""}, {}, {"openai_api_key": "old"})
    assert cred.credential_status(hass) == {
        "groq": True, "openai": False, "anthropic": False, "gemini": False,
        "custom": False, "ollama": False}
