"""Update approvals: release notes are untrusted text. They are cut and
fenced before the AI sees them, and a summary with a link, a domain or too
many words is replaced by a plain line Nova writes itself."""
import types

import pytest


@pytest.fixture
def r(load):
    return load("updates.review")


def test_summary_with_a_link_falls_back(r):
    assert r.validate_summary("Fixes login. See example.com") is None
    assert r.validate_summary("Fixes login. https://x") is None
    assert r.validate_summary("Fixes login [here](x)") is None


def test_summary_over_the_limit_falls_back(r):
    assert r.validate_summary("a" * 201) is None
    assert r.validate_summary("") is None
    assert r.validate_summary(" Fixes the login loop. Needs HA 2026.11. ") == \
        "Fixes the login loop. Needs HA 2026.11."


def test_notes_are_fenced_and_cut(r):
    msgs = r.build_messages("Demo Lights", "1.0", "1.1", "x" * 9000, lambda s: f"<<{s}>>")
    assert msgs[0]["role"] == "system" and msgs[1]["role"] == "user"
    body = msgs[1]["content"]
    assert body.startswith("<<") and body.endswith(">>")
    assert "x" * 4000 in body and "x" * 4001 not in body


async def test_no_notes_means_no_ai_call(r):
    calls = []

    async def ask(hass, messages):
        calls.append(messages)
        return "anything"
    text = await r.summarise(None, "Demo Lights", "1.0", "1.1", None, ask=ask)
    assert text == "No release notes. Update to 1.1" and calls == []


async def test_a_bad_ai_reply_gives_the_plain_line(r):
    async def ask(hass, messages):
        return "Install now: example.com"
    assert await r.summarise(None, "Demo Lights", "1.0", "1.1", "notes", ask=ask) == "Update to 1.1"


async def test_no_ai_reply_gives_the_plain_line(r):
    async def ask(hass, messages):
        return None
    assert await r.summarise(None, "Demo Lights", "1.0", "1.1", "notes", ask=ask) == "Update to 1.1"


async def test_a_good_ai_reply_is_the_summary(r):
    async def ask(hass, messages):
        return "Fixes the login loop. Breaking: the old option is gone."
    assert await r.summarise(None, "Demo Lights", "1.0", "1.1", "notes", ask=ask) == \
        "Fixes the login loop. Breaking: the old option is gone."


class Entity:
    def __init__(self, features, notes="## 1.1\nFixes."):
        self.supported_features = features
        self._notes = notes

    async def async_release_notes(self):
        return self._notes


def fake_hass(r, entity):
    comp = types.SimpleNamespace(get_entity=lambda eid: entity)
    return types.SimpleNamespace(data={r._component_key(): comp})


async def test_release_notes_none_when_the_entity_has_no_notes_feature(r):
    assert await r.release_notes(fake_hass(r, Entity(1)), "update.demo_lights") is None


async def test_release_notes_are_read_and_cut(r):
    got = await r.release_notes(fake_hass(r, Entity(1 | 16, "y" * 5000)), "update.demo_lights")
    assert got == "y" * 4000


async def test_release_notes_never_raise(r):
    class Broken(Entity):
        async def async_release_notes(self):
            raise RuntimeError("down")
    assert await r.release_notes(fake_hass(r, Broken(16)), "update.demo_lights") is None
    assert await r.release_notes(types.SimpleNamespace(data={}), "update.demo_lights") is None


async def test_release_notes_that_take_too_long_are_none(r, monkeypatch):
    import asyncio
    monkeypatch.setattr(r, "NOTES_WAIT", 0.01)

    class Slow(Entity):
        async def async_release_notes(self):
            await asyncio.sleep(5)
            return "late"
    assert await r.release_notes(fake_hass(r, Slow(16)), "update.demo_lights") is None
