"""Nova's provider keys and Voice ID token, kept in the config entry.

One rule: a field present in ``entry.data`` is decided, and a blank value
means the user cleared it. Nova never replaces a decided field by itself.
Each start fills only the absent fields, from secrets.yaml, then
config.json, then the entry's options. secrets.yaml is only ever read.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Iterable

from homeassistant.core import callback

from .const import CREDENTIAL_LEGACY_FALLBACK_PROVIDERS, DOMAIN, PROVIDER_API_KEY_FIELDS

_LOGGER = logging.getLogger(__name__)

# Config fields that hold an AI provider credential. ``api_key`` is the old
# shared key, from before each provider had its own.
CREDENTIAL_KEYS = ("api_key", "gemini_api_key", "anthropic_api_key",
                   "openai_api_key", "groq_api_key",
                   "custom_api_key", "ollama_api_key")
VOICE_TOKEN = "voice_id_token"
VOICE_TOKEN_SHA = "voice_id_token_discovered_sha256"
# Set once the entry's own older copies (before 10.0.0) were moved below the
# other sources. Nothing else depends on it.
MOVED = "credentials_in_entry"

FIELDS = (*CREDENTIAL_KEYS, VOICE_TOKEN)
NEVER_IN_CONFIG = frozenset((*FIELDS, VOICE_TOKEN_SHA, MOVED))

_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")
_KEY_PREFIXES = (("sk-ant-", "anthropic"), ("gsk_", "groq"),
                 ("AIza", "gemini"), ("sk-", "openai"))


def _provider_from_prefix(key: str) -> str | None:
    """The provider a key's prefix proves, or None. Unlike
    llm_provider.detect_provider_from_key it never guesses: a wrong guess
    here would file a saved key under the wrong provider."""
    return next((provider for prefix, provider in _KEY_PREFIXES
                 if key.strip().startswith(prefix)), None)


def fill(data: dict, options: dict, config: dict,
         secrets: dict | None) -> tuple[dict, dict, bool]:
    """(new data, new options, is the shared key still without a provider?).

    ``secrets`` is secrets.yaml, or None when it could not be read: then no
    field is decided and the next start tries again.
    """
    data, options = dict(data), dict(options)
    saved = str({**data, **options, **{k: v for k, v in config.items() if v}}
                .get("llm_provider") or "").strip().lower()
    if not data.get(MOVED):
        for field in FIELDS:
            older = data.pop(field, None)
            if older and not options.get(field):
                options[field] = older
        data[MOVED] = True
    if secrets is None:
        return data, options, bool(data.get("api_key"))

    for field in FIELDS:
        option = options.pop(field, None)
        if field not in data:
            found = secrets.get(f"nova_{field}") or config.get(field) or option
            if found:
                data[field] = str(found)

    shared = data.get("api_key")
    if not shared:
        return data, options, False
    owner = (saved if saved in CREDENTIAL_LEGACY_FALLBACK_PROVIDERS
             else _provider_from_prefix(shared))
    if owner is None:
        # Settled once the user has entered it under its provider.
        settled = shared.strip() in [data.get(f) for f in PROVIDER_API_KEY_FIELDS.values()]
        if settled:
            data["api_key"] = ""
        return data, options, not settled
    data.setdefault(f"{owner}_api_key", shared)
    data["api_key"] = ""
    return data, options, False


def leftover_names(secrets: dict, data: dict, config: dict) -> list[str]:
    """Nova's own old secrets.yaml names that nothing needs any more. A key
    with a copy left in config.json is not named: after a return to 9.x that
    older copy would replace the one in use."""
    return sorted(f"nova_{field}" for field in FIELDS
                  if f"nova_{field}" in secrets and field in data and not config.get(field))


async def async_fill(hass, entry) -> None:
    """Fill the entry's absent key fields, in one update. Setup calls this
    before anything reads the config. Values never reach the log."""
    from homeassistant.core import CoreState

    from . import ha_secrets, nova_config, repair_notices
    run = hass.async_add_executor_job
    config = await run(nova_config.get_all)
    try:
        secrets = await run(ha_secrets.read_strict)
    except Exception as exc:  # noqa: BLE001 - bad YAML, unreadable, bad encoding
        # The type only: a YAML error can quote part of the file.
        _LOGGER.warning("Nova: could not read secrets.yaml (%s). Any key still in it "
                        "is picked up on the next start", type(exc).__name__)
        secrets = None

    loaded = dict(entry.data)
    data, options, unsettled = fill(loaded, dict(entry.options), config, secrets)
    hass.config_entries.async_update_entry(entry, data=data, options=options)

    # Only while Home Assistant starts was the entry read from disk, so only
    # then is its copy known to be safe there.
    if hass.state is CoreState.not_running and loaded.get(MOVED):
        for field in FIELDS:
            if field in loaded and field in config:
                await run(nova_config.delete, field)
                config.pop(field)

    if unsettled:
        repair_notices.note_credential_migration_ambiguous(hass)
    else:
        repair_notices.clear_credential_migration_ambiguous(hass)
    if secrets is not None:
        names = leftover_names(secrets, data, config)
        if names:
            repair_notices.note_secrets_leftovers(hass, names)
        else:
            repair_notices.clear_secrets_leftovers(hass)


# Reading and saving. All in memory, on the event loop. No value is ever
# logged or handed to the panel.

def _entry(hass):
    return next(iter(hass.config_entries.async_entries(DOMAIN)), None)


def _provider_field(provider: str) -> str | None:
    return PROVIDER_API_KEY_FIELDS.get(str(provider or "").strip().lower())


def credential_status(hass) -> dict[str, bool]:
    """Which providers have a key of their own, as {provider: bool}."""
    from . import nova_config
    entry = _entry(hass)
    config = nova_config.effective_config(entry) if entry else {}
    return {provider: bool(config.get(field))
            for provider, field in PROVIDER_API_KEY_FIELDS.items()}


def has_provider_credential(hass, provider: str) -> bool:
    return credential_status(hass).get(provider, False)


@callback
def async_update_credentials(hass, writes: dict[str, str],
                             clears: Iterable[str] = ()) -> bool:
    """Save and clear provider keys in one entry update, which reloads Nova
    when something changed. False, with nothing changed, for an unknown
    provider, a blank value, a control character or no entry."""
    from . import nova_config
    entry = _entry(hass)
    if entry is None:
        return False
    change: dict[str, str] = {}
    for provider, value in writes.items():
        field, cleaned = _provider_field(provider), str(value or "").strip()
        if not field or not cleaned or _CONTROL_CHARS.search(cleaned):
            return False
        change[field] = cleaned
    main = _provider_field(nova_config.effective_config(entry).get("llm_provider") or "groq")
    for provider in clears:
        field = _provider_field(provider)
        if not field:
            return False
        change[field] = ""
        if field == main:
            # Nova would otherwise fall back to the old shared key.
            change["api_key"] = ""
    _update(hass, entry, change)
    return True


def _update(hass, entry, change: dict[str, str]) -> None:
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, **change},
        options={k: v for k, v in entry.options.items() if k not in change})


def get_voice_token(hass) -> str:
    entry = _entry(hass)
    return str(entry.data.get(VOICE_TOKEN) or "") if entry else ""


@callback
def set_voice_token(hass, token: str, *, discovered_sha: str | None = None) -> bool:
    """Save the Voice ID token, or clear it with "". ``discovered_sha`` marks
    a token that discovery sent. False when there is no entry."""
    entry = _entry(hass)
    if entry is None:
        return False
    change = {VOICE_TOKEN: token}
    if discovered_sha is not None:
        change[VOICE_TOKEN_SHA] = discovered_sha
    _update(hass, entry, change)
    return True
