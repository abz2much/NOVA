"""Nova's provider keys and Voice ID token, kept in the config entry.

One rule: a field present in ``entry.data`` is decided, and a blank value
means the user cleared it. Nova never replaces a decided field by itself.
Each start fills only the absent fields, from secrets.yaml, then
config.json, then the entry's options. secrets.yaml is only ever read.
"""
from __future__ import annotations

from .const import CREDENTIAL_LEGACY_FALLBACK_PROVIDERS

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
        return data, options, False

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
        return data, options, True
    data.setdefault(f"{owner}_api_key", shared)
    data["api_key"] = ""
    return data, options, False


def leftover_names(secrets: dict, data: dict, config: dict) -> list[str]:
    """Nova's own old secrets.yaml names that nothing needs any more. A key
    with a copy left in config.json is not named: after a return to 9.x that
    older copy would replace the one in use."""
    return sorted(f"nova_{field}" for field in FIELDS
                  if f"nova_{field}" in secrets and field in data and not config.get(field))
