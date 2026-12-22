"""Nova's read-only view of Home Assistant's secrets.yaml.

Nova never writes this file. It reads the values the user puts there (the
mail password, the specialist webhook key), and the provider keys that
versions before 10.0.0 saved there (see credentials.py). Reading is
forgiving: a missing file is normal, and a broken one is logged and treated
as empty, so a typo in secrets.yaml can never stop Nova from setting up.

All file access blocks, so async callers go through the executor.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Optional

from . import paths

_LOGGER = logging.getLogger(__name__)

# Tests point this at a temporary file; None means the real config folder.
SECRETS_PATH: Optional[Path] = None

# (path, parsed mapping) for the default file, so repeated lookups during
# setup read the disk once.
_SECRETS_CACHE = None


def _secrets_path() -> Path:
    return SECRETS_PATH or Path(paths.config_path("secrets.yaml"))


def _reset_secrets_cache() -> None:
    global _SECRETS_CACHE
    _SECRETS_CACHE = None


def _parse_file(path: Path) -> dict:
    if not path.exists():
        return {}
    import yaml  # bundled with Home Assistant
    with open(path) as handle:
        data = yaml.safe_load(handle)
    if data is None or isinstance(data, dict):
        return data or {}
    _LOGGER.warning(
        "Nova: %s top level is %s, expected a mapping — ignoring",
        path, type(data).__name__,
    )
    return {}


def _read_secrets(path: Path | None = None, force: bool = False) -> dict:
    """The secrets file as a dict; {} when it is missing or unusable.

    Only the default file is cached. The default is looked up on every call
    (not bound as an argument default) so a patched SECRETS_PATH takes
    effect. Blocking.
    """
    global _SECRETS_CACHE
    cacheable = path is None
    target = _secrets_path() if (cacheable or path is None) else path
    cached = _SECRETS_CACHE
    if cacheable and not force and cached is not None and cached[0] == target:
        return cached[1]
    try:
        parsed = _parse_file(target)
    except Exception as exc:  # bad YAML, unreadable file, bad encoding
        _LOGGER.warning("Nova: could not read %s: %s", target, exc)
        parsed = {}
    if cacheable:
        _SECRETS_CACHE = (target, parsed)
    return parsed


def read_strict() -> dict:
    """The secrets file as a dict, {} when it is missing or empty. Raises
    when it cannot be read or is not a mapping, so a caller can tell "no
    secrets" from "unknown". Blocking."""
    import yaml  # bundled with Home Assistant
    path = _secrets_path()
    if not path.exists():
        return {}
    with open(path) as handle:
        data = yaml.safe_load(handle)
    if data is not None and not isinstance(data, dict):
        raise ValueError(f"top level is {type(data).__name__}, expected a mapping")
    return data or {}


def get_secret_sync(key: str, default: Any = None,
                    path: Path | None = None) -> Any:
    """One secret by name, or ``default`` when absent or blank. Blocking."""
    if not key:
        return default
    found = _read_secrets(path).get(key, default)
    if found is None or found == "":
        return default
    return found


async def async_get_secret(hass, key: str, default: Any = None) -> Any:
    """:func:`get_secret_sync` on the executor. Never raises."""
    if hass is not None:
        try:
            return await hass.async_add_executor_job(get_secret_sync, key, default)
        except Exception as exc:
            _LOGGER.debug("Nova async_get_secret(%s) failed: %s", key, exc)
            return default
    return get_secret_sync(key, default)
