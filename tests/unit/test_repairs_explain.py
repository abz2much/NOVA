"""Repair explanations: researched by AI once per kind, saved general, filled
in by Nova, dropped after 90 days unused. The AI never sees a house's values."""
import pytest

DAY = 86400.0
T0 = 1_000_000.0


@pytest.fixture
def ex(load):
    return load("repairs.explain")


@pytest.mark.parametrize("reply,ok", [
    ("{entity} no longer exists. Edit the automation that uses it.", True),
    ("{other} broke", False),
    ("see https://example.com", False),
    ("open ftp://x", False),
    ("visit evil.example.com for help", False),
    ("go to www.example", False),
    ("read [the docs](example)", False),
    ("Check configuration.yaml and the light.kitchen entity.", True),
    ("", False),
    ("x" * 401, False),
])
def test_reply_with_unknown_blank_or_link_is_rejected(ex, reply, ok):
    got = ex.validate_reply(reply, ["entity"])
    assert (got == reply.strip()) if ok else (got is None)


def test_prompt_never_contains_values(load, ex):
    fence = load("prompt_fence").fence_home_data
    messages = ex.build_messages("{entity} is missing", "Automation uses {entity}.",
                                 ["entity"], fence)
    text = " ".join(m["content"] for m in messages)
    assert "{entity}" in text
    assert "sensor.secret_room" not in text


def test_blanks_in_templates(ex):
    assert ex.blanks_in("{a} and {b}", "{a} again") == ["a", "b"]


def test_second_lookup_needs_no_ai(ex, tmp_path):
    store = ex.ExplanationStore(tmp_path / "repairs.json")
    assert store.get("hue|x|en", T0) is None
    store.put("hue|x|en", "{entity} is gone.", T0)
    assert ex.ExplanationStore(tmp_path / "repairs.json").get("hue|x|en", T0 + DAY) == "{entity} is gone."


def test_unused_90_days_is_dropped(ex, tmp_path):
    store = ex.ExplanationStore(tmp_path / "repairs.json")
    store.put("k", "text", T0)
    assert store.get("k", T0 + 80 * DAY) == "text"      # use refreshes it
    assert store.get("k", T0 + 169 * DAY) == "text"
    assert store.get("k", T0 + 260 * DAY) is None


def test_fill_adds_rename(ex):
    out = ex.fill("{entity} is gone.", {"entity": "sensor.a"},
                  lambda eid: "renamed to sensor.b on 1 Dec" if eid == "sensor.a" else None)
    assert out == "sensor.a (renamed to sensor.b on 1 Dec) is gone."
    assert ex.fill("{name} is gone.", {"name": "Hall"}, lambda eid: None) == "Hall is gone."
