"""The doorbell wait: whether a visitor is still at the door.

A press starts a wait for that camera. Nova may speak only when a person is
seen on the same camera between WAIT_S and GIVE_UP_S after the press, and only
once. A new press restarts the wait. Without a sighting in that window, the
wait ends with nothing said: no evidence, no words.

Pure: the caller passes the time and decides the rest (the door, who is home,
the switch). Reads no clock and no Home Assistant state.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

WAIT_S = 60.0
GIVE_UP_S = 180.0


@dataclass(frozen=True)
class Visit:
    camera: str
    pressed_at: datetime
    name: str


class DoorbellWait:
    def __init__(self) -> None:
        self._visits: dict[str, Visit] = {}

    def press(self, camera: str, now: datetime, name: str = "") -> None:
        """Start, or restart, the wait. A press without a name keeps a name
        already seen for this visit."""
        old = self._visits.get(camera)
        if not name and old is not None:
            name = old.name
        self._visits[camera] = Visit(camera, now, name)

    def name_seen(self, camera: str, name: str) -> None:
        """The camera named the person during the wait."""
        visit = self._visits.get(camera)
        if visit is not None and name:
            self._visits[camera] = Visit(camera, visit.pressed_at, name)

    def sighting(self, camera: str, now: datetime) -> Optional[Visit]:
        """A person was seen. Returns the visit, once, inside the window."""
        visit = self._visits.get(camera)
        if visit is None:
            return None
        age = (now - visit.pressed_at).total_seconds()
        if age < WAIT_S:
            return None
        del self._visits[camera]
        return visit if age <= GIVE_UP_S else None

    def cancel(self, camera: str) -> None:
        self._visits.pop(camera, None)
