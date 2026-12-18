"""Entity renames, remembered for 90 days (9.13.0).

When an entity id changes, Home Assistant's entity registry says so with the
old id. Nova keeps old -> new and the date, so a repair or Setup Doctor can
say "renamed to X on 12 Dec" instead of "missing". Nothing is kept past 90
days. File reads and writes run off the event loop.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional, Union

from ..comms import _local
from ..persistence.files import OK, read_json, write_json_atomic

_LOGGER = logging.getLogger(__name__)

MAX_AGE = 90 * 86400
_MAX_HOPS = 5


def _default_path() -> str:
    from .. import paths
    return paths.nova_path("renames.json")


class RenameStore:
    def __init__(self, path: Union[str, Path, None] = None) -> None:
        self.path = path or _default_path()
        # Renaming a device fires one event per entity, each its own executor
        # job: without this, they read and write the file over each other.
        self._lock = threading.Lock()

    def _read(self) -> dict:
        got = read_json(self.path)
        return got.value if got.status == OK and isinstance(got.value, dict) else {}

    def record(self, old: str, new: str, now: float) -> None:
        with self._lock:
            data = {k: v for k, v in self._read().items()
                    if now - float(v.get("at", 0)) <= MAX_AGE}
            data.pop(new, None)   # renamed back: the old entry no longer holds
            data[old] = {"new": new, "at": now}
            try:
                write_json_atomic(self.path, data)
            except Exception as exc:
                _LOGGER.debug("renames: save failed: %s", exc)

    def lookup(self, entity_id: str, now: float) -> Optional[tuple[str, float]]:
        data, found = self._read(), None
        for _ in range(_MAX_HOPS):
            row = data.get(entity_id)
            if not row or now - float(row.get("at", 0)) > MAX_AGE:
                break
            entity_id = str(row.get("new", ""))
            found = (entity_id, float(row["at"]))
        return found


def describe(entity_id: str, store: RenameStore, now: float) -> Optional[str]:
    found = store.lookup(entity_id, now)
    if found is None:
        return None
    new, at = found
    return f"renamed to {new} on {_local(datetime.fromtimestamp(at, timezone.utc)):%-d %b}"


def async_listen(hass, store: RenameStore,
                 write: Optional[Callable[..., object]] = None) -> Callable:
    """Record each entity id change. Returns the unsubscribe."""
    try:
        from homeassistant.core import callback
        from homeassistant.helpers.entity_registry import EVENT_ENTITY_REGISTRY_UPDATED
    except ImportError:          # tests without Home Assistant
        EVENT_ENTITY_REGISTRY_UPDATED = "entity_registry_updated"

        def callback(fn):
            return fn

    def _write(old: str, new: str, now: float) -> None:
        if write is not None:
            write(old, new, now)
        else:
            hass.async_add_executor_job(store.record, old, new, now)

    @callback   # on the event loop: async_add_executor_job is loop-only
    def _on_update(event) -> None:
        data = event.data
        old = data.get("old_entity_id")
        if data.get("action") == "update" and old and data.get("entity_id"):
            _write(old, data["entity_id"], time.time())
    return hass.bus.async_listen(EVENT_ENTITY_REGISTRY_UPDATED, _on_update)
