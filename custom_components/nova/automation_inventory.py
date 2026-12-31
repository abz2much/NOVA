"""Compatibility module: the automation inventory now lives in
``automation/inventory.py`` and execution-context attribution in
``automation/attribution.py``. Every name here is the package object itself, and assigning one here
assigns it in the package (see ``automation/_compat.py``)."""
from __future__ import annotations

from .automation import (
    _compat,
    inventory as _inventory,
    attribution as _attribution,
    models as _models,
)
from .automation.attribution import AutomationContextTracker
from .automation.inventory import EVENT_AUTOMATION_RELOADED, AutomationInventory, get_inventory
from .automation.models import AutomationRecord, SourceAttribution

__all__ = [
    "AutomationContextTracker",
    "AutomationInventory",
    "AutomationRecord",
    "EVENT_AUTOMATION_RELOADED",
    "SourceAttribution",
    "get_inventory",
]

_compat.install(__name__, (_inventory, _attribution, _models,))
