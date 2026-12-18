"""Update approvals (9.15.0).

Watches Marketplace and HACS integration updates and tells administrators
about new ones in one phone message per batch, each summarised from its
release notes. Install now installs them as the administrator who tapped;
when an install Nova ran needs a restart, a second message asks before any
restart. Nothing installs or restarts without a tap. The Activity log gets
no names.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

_LOGGER = logging.getLogger(__name__)

PREFIX = "NOVA_UPDATE_"
TITLE = "Nova: updates"
START_WAIT = 300.0
QUIET_WAIT = 60.0
BUTTON_TTL = 24 * 3600.0
KEEP = 90 * 86400.0
SUMMARY_NAMES = 5
PLATFORMS = ("marketplace", "hacs")


@dataclass(frozen=True)
class Candidate:
    entity_id: str
    name: str
    installed: str
    latest: str
    unique_id: str
    platform: str
    release_url: Optional[str]

    @property
    def key(self) -> str:
        return f"{self.entity_id}|{self.latest}"


def find_candidates(hass, *, states=None, entities=None, devices=None) -> list[Candidate]:
    """Integration updates waiting in the Marketplace or HACS."""
    if states is None:
        states = hass.states.async_all("update")
    if entities is None or devices is None:
        from homeassistant.helpers import device_registry as dr, entity_registry as er
        entities = entities if entities is not None else er.async_get(hass)
        devices = devices if devices is not None else dr.async_get(hass)
    found = []
    for st in states:
        if st.state != "on":
            continue
        entry = entities.async_get(st.entity_id)
        if entry is None or entry.platform not in PLATFORMS or not entry.device_id:
            continue
        device = devices.async_get(entry.device_id)
        if device is None or device.model != "integration":
            continue
        attrs = st.attributes
        found.append(Candidate(
            entity_id=st.entity_id,
            name=str(attrs.get("friendly_name") or attrs.get("title") or st.entity_id),
            installed=str(attrs.get("installed_version") or ""),
            latest=str(attrs.get("latest_version") or ""),
            unique_id=str(entry.unique_id), platform=entry.platform,
            release_url=attrs.get("release_url")))
    return sorted(found, key=lambda c: c.entity_id)
