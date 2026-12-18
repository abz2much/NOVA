"""The repairs watcher's rules: a repair's kind, what each repair offers,
and which fixes may ever be approved.

Approve is only ever offered for a fix on the allow-list: a fix checked
against its source code, naming the exact flow class it was checked against.
Home Assistant's plain confirm fix is never on it (submitting one only
deletes the repair), and neither is a fix that restarts Home Assistant.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class AllowEntry:
    flow_module: str
    flow_class: str
    options: tuple[str, ...]


# Keyed "domain|translation_key". Each entry joins only with the owner's yes.
# 9.13.0 (owner approved): Spook's tidy-up and reference fixes, checked
# against Spook v6.0.0 repairs.py:3922-3953. Each one looks again before it
# removes anything. Not listed: fixes that delete a helper, a blueprint,
# integration code or statistics, and icon files (no Remove to approve).
_SPOOK = "custom_components.spook.repairs"
ALLOW_LIST: dict[str, AllowEntry] = {
    f"spook|{key}": AllowEntry(_SPOOK, cls, ("remove", "ignore"))
    for key, cls in (
        ("empty_areas", "EmptyAreaFixFlow"),
        ("empty_floors", "EmptyFloorFixFlow"),
        ("unused_labels", "UnusedLabelFixFlow"),
        ("lovelace_duplicate_resources", "DuplicateResourceFixFlow"),
        ("person_unknown_device_trackers", "PersonUnknownDeviceTrackerFixFlow"),
        ("group_unknown_members", "GroupUnknownMembersFixFlow"),
        ("min_max_unknown_sources", "MinMaxUnknownSourcesFixFlow"),
        ("unknown_area_sensors_temperature", "AreaUnknownSensorsFixFlow"),
        ("unknown_area_sensors_humidity", "AreaUnknownSensorsFixFlow"),
        ("unknown_area_sensors_both", "AreaUnknownSensorsFixFlow"),
        ("energy_unknown_references", "EnergyUnknownReferencesFixFlow"),
        ("energy_unknown_solar_forecasts", "EnergyUnknownSolarForecastsFixFlow"),
    )
}

NEVER: frozenset[tuple[str, str]] = frozenset({("spook", "restart_required")})
_NEVER_CLASSES = frozenset({"ConfirmRepairFlow", "RestartRequiredFixFlow"})


def kind_of(domain: str, translation_key: Optional[str], issue_id: str,
            language: str) -> str:
    return f"{domain}|{translation_key or issue_id}|{language}"


def allow_entry(domain: str, translation_key: Optional[str],
                allow: Optional[dict] = None) -> Optional[AllowEntry]:
    if not translation_key or (domain, translation_key) in NEVER:
        return None
    entry = (ALLOW_LIST if allow is None else allow).get(f"{domain}|{translation_key}")
    if entry is None or entry.flow_class in _NEVER_CLASSES:
        return None
    return entry


def offers(is_fixable: bool, entry: Optional[AllowEntry],
           own_dialog: bool = False) -> tuple[str, ...]:
    """Approve only for an allow-listed fix, Ignore only for a repair with
    no fix (as Home Assistant's Repairs page), Open Repairs always."""
    if own_dialog:
        return ("open",)
    if is_fixable:
        return ("approve", "open") if entry is not None else ("open",)
    return ("ignore", "open")
