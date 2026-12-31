"""Where Nova keeps the Nova Voice ID app's address and token (8.36.0).

The address is the panel setting ``voice_id_uri`` (config.json). The token is a
credential, so it lives in the config entry like the AI keys (credentials.py),
and is never written to config.json, a log, the Nova Log or a diagnostics export.

Supervisor discovery sends both. It may fill a field that is empty or still
holds what the last discovery sent; a value the user typed always wins. To
tell the two apart Nova keeps the last discovered address
(``voice_id_uri_discovered``) in config.json, and a SHA-256 of the last
discovered token (``voice_id_token_discovered_sha256``) in the entry.
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any

_LOGGER = logging.getLogger(__name__)

URI_KEY = "voice_id_uri"
URI_DISCOVERED_KEY = "voice_id_uri_discovered"
MAX_TOKEN_LEN = 256


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def valid_token(value: Any) -> bool:
    """Printable, no spaces or line breaks."""
    return (isinstance(value, str) and 0 < len(value) <= MAX_TOKEN_LEN
            and value.isprintable() and not any(c.isspace() for c in value))


def get_uri(hass, entry) -> str:
    try:
        from . import nova_config
        return str(nova_config.runtime_get(hass, entry, URI_KEY, "") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


async def async_get_token(hass) -> str:
    from . import credentials
    return credentials.get_voice_token(hass)


async def async_set_token(hass, token: str) -> bool:
    """Save (or, with "", clear) the token. Returns whether it was saved."""
    from . import credentials
    if token and not valid_token(token):
        return False
    return credentials.set_voice_token(hass, token)


async def _old_token_waits(hass, entry) -> bool:
    """Whether secrets.yaml may still hold a token that the next start brings
    into the entry. Discovery must not take its place."""
    from . import credentials, ha_secrets
    if credentials.VOICE_TOKEN in entry.data:
        return False
    try:
        secrets = await hass.async_add_executor_job(ha_secrets.read_strict)
    except Exception:  # noqa: BLE001 - unreadable, so unknown
        return True
    return bool(secrets.get(f"nova_{credentials.VOICE_TOKEN}"))


async def async_set_uri(hass, entry, uri: str) -> bool:
    from . import nova_config
    from .runtime import lifecycle_runtime
    runtime = lifecycle_runtime(entry) if entry is not None else None
    if runtime is not None:
        runtime.runtime_config[URI_KEY] = uri
    return await hass.async_add_executor_job(nova_config.set, URI_KEY, uri)


async def async_apply_discovery(hass, entry, uri: str, token: str | None) -> dict[str, bool]:
    """Save what discovery sent, where the user hasn't typed their own.

    Returns {"uri": filled?, "token": filled?}. Never logs the token."""
    from . import nova_config
    out = {"uri": False, "token": False}
    # Discovery can come before Nova's setup has read the settings.
    await hass.async_add_executor_job(nova_config.get_all)

    current_uri = get_uri(hass, entry)
    last_uri = str(nova_config.get(URI_DISCOVERED_KEY, "") or "")
    # current == uri: nothing to change, and it counts as filled (an 8.35.0
    # install saved the discovered address but no "last discovered" value).
    if uri and (not current_uri or current_uri == last_uri or current_uri == uri):
        if current_uri != uri:
            await async_set_uri(hass, entry, uri)
        out["uri"] = True
    if uri:
        await hass.async_add_executor_job(nova_config.set, URI_DISCOVERED_KEY, uri)

    if token and valid_token(token) and not await _old_token_waits(hass, entry):
        from . import credentials
        current = credentials.get_voice_token(hass)
        # 9.x kept the hash in config.json.
        last_sha = str(entry.data.get(credentials.VOICE_TOKEN_SHA)
                       or nova_config.get(credentials.VOICE_TOKEN_SHA, "") or "")
        if not current or _sha(current) == last_sha or current == token:
            out["token"] = credentials.set_voice_token(
                hass, token, discovered_sha=_sha(token))
    return out
