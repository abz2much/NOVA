"""Provider keys and the Voice ID token in the config entry (credentials.py).

One rule: a field present in entry.data is decided, and a blank value means
the user cleared it. Each start fills only the absent fields, from
secrets.yaml, then config.json, then the entry's options.
"""
from __future__ import annotations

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
