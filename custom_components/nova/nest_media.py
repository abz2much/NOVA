"""Nest's recorded events and their pictures.

Everything goes through what Home Assistant offers other integrations: the
Nest media source lists the events and names each one's media address, and
the picture is read from that address with a signed path, as the media
browser does. Nothing here reaches into the Nest integration's own objects.
"""
from __future__ import annotations

import io
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import aiohttp
from homeassistant.helpers import aiohttp_client, network

_LOGGER = logging.getLogger(__name__)

EVENT_FRESH_SECONDS = 120   # an older event's picture no longer shows "now"
MIN_IMAGE_SIZE = 2000       # smaller is a placeholder
_ROOT = "media-source://nest"
_TIMEOUT_S = 20             # a clip's thumbnail is made while we wait
_SIGNED_FOR = timedelta(minutes=1)


async def _children(hass: Any, content_id: str) -> list:
    from homeassistant.components import media_source
    item = await media_source.async_browse_media(hass, content_id)
    return list(item.children or [])


async def async_devices(hass: Any) -> list[str]:
    """The media ids of the Nest devices that record events."""
    try:
        return [child.media_content_id for child in await _children(hass, _ROOT)]
    except Exception as err:  # noqa: BLE001 - no Nest, or no media source
        _LOGGER.debug("Nova: no Nest media to browse: %s", err)
        return []


async def async_events(hass: Any, device: str) -> list[tuple[str, str]]:
    """(media id, title) of each event the device recorded, newest first."""
    return [(child.media_content_id, child.title) for child in await _children(hass, device)]


def _gif_to_jpeg(body: bytes) -> bytes:
    """The first frame of a clip's animated thumbnail."""
    from PIL import Image
    out = io.BytesIO()
    Image.open(io.BytesIO(body)).convert("RGB").save(out, format="JPEG", quality=90)
    return out.getvalue()


async def async_picture(hass: Any, content_id: str) -> Optional[bytes]:
    """One event's picture as a JPEG, or None. A camera that records clips
    has only the clip's thumbnail."""
    from homeassistant.components import media_source
    from homeassistant.components.http.auth import async_sign_path
    try:
        media = await media_source.async_resolve_media(hass, content_id, None)
        path = media.url
        if not media.mime_type.startswith("image/"):
            path = (await media_source.async_browse_media(hass, content_id)).thumbnail
        url = (network.get_url(hass, allow_internal=True, prefer_external=False)
               + async_sign_path(hass, path, _SIGNED_FOR, use_content_user=True))
        session = aiohttp_client.async_get_clientsession(hass)
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=_TIMEOUT_S)) as resp:
            body = await resp.read() if resp.status == 200 else b""
        if len(body) <= MIN_IMAGE_SIZE:
            return None
        if body.startswith(b"GIF8"):
            return await hass.async_add_executor_job(_gif_to_jpeg, body)
        return body if body.startswith(b"\xff\xd8") else None
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Nova: no Nest picture for %s: %s", content_id, err)
        return None


async def async_event_image(hass: Any, event: Optional[dict]) -> Optional[bytes]:
    """The picture of a camera's cached Nest event, while it is fresh."""
    if not event or event.get("source") != "nest":
        return None
    device_id, event_id = event.get("device_id"), event.get("event_id")
    if not (device_id and event_id):
        return None
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if (now - event["ts"]).total_seconds() >= EVENT_FRESH_SECONDS:
        return None
    return await async_picture(hass, f"{_ROOT}/{device_id}/{event_id}")
