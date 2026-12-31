"""The repairs watcher's rules: a repair's kind, and what each repair offers.

Nova never runs a repair's fix (12.0.0). It explains the repair and opens
Home Assistant's Repairs page, where the fix is.
"""
from __future__ import annotations

from typing import Optional


def kind_of(domain: str, translation_key: Optional[str], issue_id: str,
            language: str) -> str:
    return f"{domain}|{translation_key or issue_id}|{language}"


def offers(is_fixable: bool) -> tuple[str, ...]:
    """Ignore only for a repair with no fix (as Home Assistant's Repairs
    page), Open Repairs always."""
    return ("open",) if is_fixable else ("ignore", "open")
