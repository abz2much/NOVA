"""Compatibility module: deterministic automation matching now lives in
``automation/matching.py``. Every name here is the package object itself, and assigning one here
assigns it in the package (see ``automation/_compat.py``)."""
from __future__ import annotations

from .automation import (
    _compat,
    matching as _matching,
)
from .automation.matching import action_targets, classify, classify_result

__all__ = ["action_targets", "classify", "classify_result"]

_compat.install(__name__, (_matching,))
