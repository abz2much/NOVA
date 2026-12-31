"""Attribute observed state changes to the automation run that caused them.

Home Assistant fires ``automation_triggered`` with the run's context before
the action script runs, and the actions' service calls carry that context.
A bounded, time-limited in-memory map from context id to the automation lets
the state logger tag each change it records, so automation-caused changes
never train pattern learning. Nothing here is persisted.
"""
from __future__ import annotations

import time
from collections import OrderedDict, deque
from typing import TYPE_CHECKING, Any, Callable, Optional

from .models import SourceAttribution

# A change this soon after an automation run that acted on the same entity or
# another entity of its device is that run's doing (9.4.0): a device or cloud
# integration reports it back with a context of its own.
RECENT_RUN_S = 90.0
# What an automation's actions change.
_CHANGED_BY_AUTOMATIONS = frozenset({
    "alarm_control_panel", "climate", "cover", "fan", "humidifier", "input_boolean",
    "input_number", "input_select", "light", "lock", "media_player", "number",
    "select", "siren", "switch", "vacuum", "valve", "water_heater"})

if TYPE_CHECKING:
    from .inventory import AutomationInventory


def _safe_attr(obj: Any, name: str, default: Any = None) -> Any:
    try:
        return getattr(obj, name, default)
    except Exception:
        return default


def _ids(value: Any) -> list[str]:
    """A target's ids, given as one or as a list."""
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value] if isinstance(value, (list, tuple, set)) else []


class AutomationContextTracker:
    """Correlate HA automation contexts with the state changes they cause.

    ``automation_triggered`` is emitted before the action script runs and uses
    the same context passed into its service calls.  A fixed-size TTL map makes
    attribution a constant-time lookup on the state-change hot path.
    """

    def __init__(self, inventory: Optional[AutomationInventory] = None, *,
                 ttl: float = 21600.0, max_entries: int = 4096):
        self.inventory = inventory
        self.ttl = max(60.0, float(ttl))
        self.max_entries = max(64, int(max_entries))
        self._contexts: OrderedDict[str, tuple[float, SourceAttribution]] = OrderedDict()
        # Recent actions: (stamp, attribution, target entities, target devices).
        self._recent: deque = deque(maxlen=256)
        # entity_id -> device id; set at setup from the entity registry.
        self.device_of: Callable[[str], Optional[str]] = lambda _entity_id: None

    @staticmethod
    def _context_id(context: Any, field_name: str = "id") -> str:
        value = _safe_attr(context, field_name, "") if context is not None else ""
        return str(value or "")

    def record_trigger(self, event: Any, now: Optional[float] = None) -> None:
        entity_id = str(getattr(event, "data", {}).get("entity_id") or "")
        context_id = self._context_id(getattr(event, "context", None))
        if not entity_id or not context_id:
            return
        record = self.inventory.get(entity_id) if self.inventory else None
        kind = "nova_automation" if record and record.origin == "nova" else "automation"
        stamp = time.monotonic() if now is None else float(now)
        self._contexts[context_id] = (
            stamp, SourceAttribution(kind, entity_id, 1.0))
        self._contexts.move_to_end(context_id)
        self._prune(stamp)

    def _device(self, entity_id: str) -> Optional[str]:
        try:
            return self.device_of(entity_id)
        except Exception:
            return None

    def record_call(self, event: Any, now: Optional[float] = None) -> None:
        """Keep the entities and devices an automation's run acts on, from the
        actions it sends (``call_service``). Areas and labels it targets are
        covered once the run is seen changing something there."""
        context = getattr(event, "context", None)
        run = (self._contexts.get(self._context_id(context))
               or self._contexts.get(self._context_id(context, "parent_id")))
        if run is None:
            return
        target = event.data.get("service_data") or {}
        entities = frozenset(e for e in _ids(target.get("entity_id"))
                             if e.split(".", 1)[0] in _CHANGED_BY_AUTOMATIONS)
        devices = frozenset(d for d in (self._device(e) for e in entities) if d)
        devices |= frozenset(_ids(target.get("device_id")))
        if entities or devices:
            stamp = time.monotonic() if now is None else float(now)
            self._recent.append((stamp, SourceAttribution(run[1].kind, run[1].entity_id, 0.8),
                                 entities, devices))

    def _remember_change(self, state: Any, source: SourceAttribution, stamp: float) -> None:
        """A run was seen changing this entity, so its device may report back
        too. This covers automations that target an area."""
        entity_id = str(_safe_attr(state, "entity_id", "") or "")
        device = self._device(entity_id)
        if device:
            self._recent.append((stamp, SourceAttribution(source.kind, source.entity_id, 0.8),
                                 frozenset({entity_id}), frozenset({device})))

    def _recent_run_for(self, entity_id: str, now: float) -> Optional[SourceAttribution]:
        if not entity_id or not self._recent:
            return None
        device = self._device(entity_id)
        for stamp, source, entities, devices in reversed(self._recent):
            if now - stamp > RECENT_RUN_S:
                break
            if stamp <= now and (entity_id in entities or (device and device in devices)):
                return source
        return None

    def resolve_state(self, state: Any, now: Optional[float] = None) -> SourceAttribution:
        context = _safe_attr(state, "context")
        if context is None:
            return SourceAttribution()
        # A user_id is direct evidence of a user-initiated state/service action.
        if _safe_attr(context, "user_id"):
            return SourceAttribution("user", "", 1.0)
        stamp = time.monotonic() if now is None else float(now)
        self._prune(stamp)
        for context_id in (self._context_id(context),
                           self._context_id(context, "parent_id")):
            found = self._contexts.get(context_id)
            if found is not None:
                self._remember_change(state, found[1], stamp)
                return found[1]
        # Reported back by the device moments after a run acted on it, or on
        # another entity of the same device.
        recent = self._recent_run_for(str(_safe_attr(state, "entity_id", "") or ""), stamp)
        if recent is not None:
            return recent
        # HA supplied a context but it was not one of the automation runs Nova
        # observed. It may be an integration or physical-device event; do not
        # claim a more precise source than the evidence supports.
        return SourceAttribution("device_or_integration", "", 0.5)

    def _prune(self, now: float) -> None:
        cutoff = now - self.ttl
        while self._contexts:
            _key, (stamp, _source) = next(iter(self._contexts.items()))
            if stamp >= cutoff and len(self._contexts) <= self.max_entries:
                break
            self._contexts.popitem(last=False)

    def close(self) -> None:
        self._contexts.clear()
        self._recent.clear()
        self.inventory = None
