"""The security watch's data shapes: a finding, a check, one run's report
and what a check is given to judge by."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Optional

SEVERITIES = ("high", "medium", "low")
SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}
FAMILIES = ("ha", "radio", "network")


@dataclass(frozen=True)
class Finding:
    check: str
    key: str
    severity: str
    title: str
    detail: str = ""
    fix: str = ""
    standing: bool = True        # a condition (re-alerts daily), not an event
    device_key: str = ""         # an unknown device the household can trust

    @property
    def fid(self) -> str:
        return f"{self.check}:{self.key}"


@dataclass(frozen=True)
class Ctx:
    settings: dict
    now: float
    away: Optional[bool]         # None: nobody is tracked, so not known
    night: bool
    known: dict                  # what the inventory already holds, by kind


@dataclass(frozen=True)
class Check:
    id: str
    family: str
    needs: frozenset
    fn: Callable[[dict, Ctx], list]


@dataclass
class Report:
    run_at: float
    findings: list = field(default_factory=list)
    not_checked: list = field(default_factory=list)   # (check id, reason)
    counts: dict = field(default_factory=dict)
    quiet: bool = False                               # a first run: learned, no alerts
    snoozed: list = field(default_factory=list)       # (finding, snoozed until)

    def as_dict(self) -> dict[str, Any]:
        return {
            "run_at": self.run_at,
            "quiet": self.quiet,
            "counts": dict(self.counts),
            "findings": [
                {"fid": f.fid, "check": f.check, "severity": f.severity,
                 "title": f.title, "detail": f.detail, "fix": f.fix,
                 "standing": f.standing, "device_key": f.device_key}
                for f in self.findings],
            "not_checked": [{"check": c, "reason": r} for c, r in self.not_checked],
        }
