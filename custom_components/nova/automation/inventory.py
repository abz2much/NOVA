"""Read-only inventory of Home Assistant automations.

Nova's pattern learner needs to know that a device may already be automated.
States say which automations are loaded, and Home Assistant's public
automation functions say which entities, devices and areas each one uses.
Neither says what an automation does with them. This module never reads or
writes automation configuration.
"""
from __future__ import annotations

import time
from typing import Any, Optional

from .models import AutomationRecord

EVENT_AUTOMATION_RELOADED = "automation_reloaded"
_NOVA_ID_PREFIX = "nova_auto_"
_NOVA_NAME_PREFIX = "Nova · "


def _origin(unique_id: str, name: str) -> str:
    """"nova" for an automation Nova wrote: one an older release added
    itself, or a suggestion whose name was kept."""
    if unique_id.startswith(_NOVA_ID_PREFIX) or name.startswith(_NOVA_NAME_PREFIX):
        return "nova"
    return "existing"


def _record(hass: Any, registry: Any, state: Any) -> AutomationRecord:
    from homeassistant.components import automation
    entity_id = state.entity_id
    entry = registry.async_get(entity_id)
    unique_id = str(entry.unique_id) if entry is not None else ""
    name = str(state.attributes.get("friendly_name") or entity_id)
    return AutomationRecord(
        entity_id=entity_id,
        unique_id=unique_id,
        name=name,
        enabled=state.state == "on",
        last_triggered=state.attributes.get("last_triggered"),
        origin=_origin(unique_id, name),
        blueprint=automation.blueprint_in_automation(hass, entity_id),
        referenced_entities=tuple(sorted(automation.entities_in_automation(hass, entity_id))),
        referenced_devices=tuple(sorted(automation.devices_in_automation(hass, entity_id))),
        referenced_areas=tuple(sorted(automation.areas_in_automation(hass, entity_id))),
        created=entry.created_at.timestamp() if entry is not None else 0.0,
    )


class AutomationInventory:
    """Small in-memory snapshot refreshed only at startup or HA reload."""

    def __init__(self, hass: Any):
        self.hass = hass
        self._records: dict[str, AutomationRecord] = {}
        self.refreshed_at = 0.0
        self._unsub = None

    def refresh(self) -> list[AutomationRecord]:
        from homeassistant.helpers import entity_registry as er
        registry = er.async_get(self.hass)
        self._records = {state.entity_id: _record(self.hass, registry, state)
                         for state in self.hass.states.async_all("automation")}
        self.refreshed_at = time.time()
        return self.records()

    def start(self) -> None:
        self.refresh()
        if self._unsub is None:
            try:
                self._unsub = self.hass.bus.async_listen(
                    EVENT_AUTOMATION_RELOADED, self._on_reloaded)
            except Exception:
                self._unsub = None

    def _on_reloaded(self, _event: Any) -> None:
        self.refresh()

    def records(self) -> list[AutomationRecord]:
        return sorted(self._records.values(), key=lambda item: item.entity_id)

    def get(self, entity_id: str) -> Optional[AutomationRecord]:
        return self._records.get(entity_id)

    def public_items(self) -> list[dict[str, Any]]:
        return [record.public_dict() for record in self.records()]

    def close(self) -> None:
        if callable(self._unsub):
            try:
                self._unsub()
            except Exception:
                pass
        self._unsub = None
        self._records.clear()


def get_inventory(hass: Any) -> Optional[AutomationInventory]:
    """Nova's per-entry inventory, owned by the entry's NovaRuntime.

    None when no Nova entry is loaded or the inventory was never built; a
    loaded entry without its runtime raises NovaRuntimeUnavailable."""
    from ..runtime import domain_runtime
    runtime = domain_runtime(hass)
    inventory = runtime.automation_inventory if runtime is not None else None
    return inventory if isinstance(inventory, AutomationInventory) else None
