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
ALLOW_LIST: dict[str, AllowEntry] = {}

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
