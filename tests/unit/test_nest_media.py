"""nest_media.py: Nest's recorded events and their pictures, read through
Home Assistant's own media source and media address (11.0.0)."""
import io
import sys
import types
from datetime import datetime, timedelta, timezone

import pytest

EVENT = "media-source://nest/dev-1/ev-9"
MEDIA_URL = "/api/nest/event_media/dev-1/ev-9"
JPEG = b"\xff\xd8" + b"x" * 3000


def _gif():
    Image = pytest.importorskip("PIL.Image")
    pytest.importorskip("PIL.GifImagePlugin")
    out = io.BytesIO()
    noise = Image.effect_noise((200, 120), 90)
    noise.save(out, format="GIF")
    return out.getvalue()


def _item(content_id, title="", thumbnail=None, children=()):
    return types.SimpleNamespace(media_content_id=content_id, title=title,
                                 thumbnail=thumbnail, children=list(children))


class Rig:
    """A media source tree, and the web server its addresses answer from."""

    def __init__(self):
        self.tree, self.resolved, self.asked = {}, {}, []
        self.status, self.body, self.exc = 200, JPEG, None

    async def browse(self, hass, content_id):
        if content_id not in self.tree:
            raise ValueError("unknown")
        return self.tree[content_id]

    async def resolve(self, hass, content_id, player):
        assert player is None
        return self.resolved[content_id]

    def get(self, url, timeout=None):
        self.asked.append(url)
        rig = self

        class _Ctx:
            async def __aenter__(self):
                if rig.exc:
                    raise rig.exc

                async def read():
                    return rig.body
                return types.SimpleNamespace(status=rig.status, read=read)

            async def __aexit__(self, *exc):
                return False
        return _Ctx()


@pytest.fixture
def rig(monkeypatch):
    r = Rig()
    r.resolved[EVENT] = types.SimpleNamespace(url=MEDIA_URL, mime_type="image/jpeg")
    r.tree[EVENT] = _item(EVENT, "Person", MEDIA_URL + "/thumbnail")
    aiohttp = types.ModuleType("aiohttp")
    aiohttp.ClientTimeout = lambda **kw: kw
    monkeypatch.setitem(sys.modules, "aiohttp", aiohttp)
    ms = types.ModuleType("homeassistant.components.media_source")
    ms.async_browse_media, ms.async_resolve_media = r.browse, r.resolve
    monkeypatch.setitem(sys.modules, ms.__name__, ms)
    monkeypatch.setattr(sys.modules["homeassistant.components"], "media_source", ms,
                        raising=False)
    auth = types.ModuleType("homeassistant.components.http.auth")

    def sign(hass, path, expiration, *, use_content_user=False):
        assert use_content_user and expiration <= timedelta(minutes=5)
        return path + "?authSig=s"
    auth.async_sign_path = sign
    monkeypatch.setitem(sys.modules, "homeassistant.components.http",
                        types.ModuleType("homeassistant.components.http"))
    monkeypatch.setitem(sys.modules, auth.__name__, auth)
    monkeypatch.setattr(sys.modules["homeassistant.helpers.aiohttp_client"],
                        "async_get_clientsession", lambda hass: r)
    monkeypatch.setattr(sys.modules["homeassistant.helpers.network"], "get_url",
                        lambda hass, **kw: "http://nova.local:8123")
    return r


@pytest.fixture
def nest(rig, load, monkeypatch):
    monkeypatch.delitem(sys.modules, "jc.nest_media", raising=False)
    return load("nest_media")


def _event(age=0, **over):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return {"source": "nest", "device_id": "dev-1", "event_id": "ev-9",
            "ts": now - timedelta(seconds=age), **over}


async def test_a_picture_event_is_read_at_full_size(nest, rig, fake_hass):
    assert await nest.async_event_image(fake_hass, _event()) == JPEG
    assert rig.asked == ["http://nova.local:8123" + MEDIA_URL + "?authSig=s"]


async def test_a_clip_gives_its_thumbnail_as_a_jpeg(nest, rig, fake_hass):
    """The vision model is told every picture is a JPEG; a clip's thumbnail
    is an animated GIF."""
    rig.resolved[EVENT].mime_type = "video/mp4"
    rig.body = _gif()
    assert (await nest.async_event_image(fake_hass, _event())).startswith(b"\xff\xd8")
    assert rig.asked == ["http://nova.local:8123" + MEDIA_URL + "/thumbnail?authSig=s"]


@pytest.mark.parametrize("event", [
    _event(age=120), _event(event_id=""), _event(device_id=None), _event(source="frigate"),
    None, {}])
async def test_only_a_fresh_whole_nest_event_is_asked_for(nest, rig, fake_hass, event):
    assert await nest.async_event_image(fake_hass, event) is None
    assert rig.asked == []


@pytest.mark.parametrize("over", [
    {"status": 404}, {"exc": OSError("down")}, {"body": b"\xff\xd8" + b"x" * 1000}, {"body": b""},
    {"body": b"\x00\x00\x00\x18ftypmp42" + b"x" * 3000}, {"resolved": {}}])
async def test_no_usable_picture_is_none(nest, rig, fake_hass, over):
    vars(rig).update(over)
    assert await nest.async_event_image(fake_hass, _event()) is None


async def test_recorded_events_are_listed_by_device(nest, rig, fake_hass):
    dev = "media-source://nest/dev-1"
    rig.tree["media-source://nest"] = _item("media-source://nest", children=[
        _item(dev), _item("media-source://nest/broken")])
    rig.tree[dev] = _item(dev, children=[rig.tree[EVENT]])
    assert await nest.async_devices(fake_hass) == [dev, "media-source://nest/broken"]
    assert await nest.async_events(fake_hass, dev) == [(EVENT, "Person")]


async def test_without_the_media_source_there_are_no_devices(nest, fake_hass):
    assert await nest.async_devices(fake_hass) == []
