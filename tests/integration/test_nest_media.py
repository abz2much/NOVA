"""Nest pictures through the REAL Nest media source and its web addresses.
Only Google's device is made up."""
import io
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from custom_components.nova import nest_media

from .conftest import MockConfigEntry

NAME = "enterprises/example/devices/doorbell"


def _picture(kind):
    from PIL import Image
    out = io.BytesIO()
    Image.effect_noise((320, 240), 90).save(out, format=kind)
    return out.getvalue()


class _Events:
    """Google's event store for one device."""

    def __init__(self, clip):
        self.clip = clip
        self.jpeg, self.gif = _picture("JPEG"), _picture("GIF")

    async def _sessions(self):
        return [SimpleNamespace(event_token="tok", timestamp=dt_util.utcnow(),
                                event_type="sdm.devices.events.CameraPerson.Person",
                                event_types=["sdm.devices.events.CameraPerson.Person"])]

    async_clip_preview_sessions = async_image_sessions = _sessions

    async def get_media_from_token(self, token):
        if self.clip:
            return SimpleNamespace(contents=b"\0\0\0\x18ftypmp42" + b"x" * 5000,
                                   content_type="video/mp4")
        return SimpleNamespace(contents=self.jpeg, content_type="image/jpeg",
                               event_image_type=SimpleNamespace(content_type="image/jpeg"))

    async def get_clip_thumbnail_from_token(self, token):
        return SimpleNamespace(contents=self.gif, content_type="image/gif")


@pytest.fixture
async def doorbell(hass, hass_client_no_auth, request):
    """(Home Assistant device id, the event store) of a loaded Nest camera."""
    assert await async_setup_component(hass, "media_source", {})
    assert await async_setup_component(hass, "nest", {})
    trait = ("sdm.devices.traits.CameraClipPreview" if request.param
             else "sdm.devices.traits.CameraEventImage")
    events = _Events(request.param)
    entry = MockConfigEntry(domain="nest", state=ConfigEntryState.LOADED)
    entry.add_to_hass(hass)
    device = SimpleNamespace(name=NAME, traits={trait: object()}, event_media_manager=events,
                             type="sdm.devices.types.DOORBELL", parent_relations={})
    entry.runtime_data = SimpleNamespace(
        device_manager=SimpleNamespace(devices={NAME: device}))
    made = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("nest", NAME)}, name="Doorbell")
    client = await hass_client_no_auth()
    with patch("homeassistant.helpers.network.get_url",
               return_value=str(client.make_url("")).rstrip("/")):
        yield made.id, events
    entry.mock_state(hass, ConfigEntryState.NOT_LOADED)


@pytest.mark.parametrize("doorbell", [False, True], indirect=True, ids=["picture", "clip"])
async def test_an_events_picture_is_listed_and_read(hass, doorbell):
    device_id, events = doorbell
    [device] = await nest_media.async_devices(hass)
    [(content_id, title)] = await nest_media.async_events(hass, device)
    assert content_id == f"media-source://nest/{device_id}/tok"
    assert title.startswith("Person")

    picture = await nest_media.async_event_image(hass, {
        "source": "nest", "device_id": device_id, "event_id": "tok",
        "ts": dt_util.utcnow().replace(tzinfo=None)})
    assert picture.startswith(b"\xff\xd8")
    assert events.clip or picture == events.jpeg


async def test_without_nest_there_is_nothing(hass):
    assert await async_setup_component(hass, "media_source", {})
    assert await nest_media.async_devices(hass) == []
