"""Tests for the explicit sleep-state override (v7.86.0): Auto/Awake/Asleep,
set directly or via the nightly "Heading to bed?" prompt. This exists because
sleep_detection.is_sleeping() is house-wide occupancy — one person going to
bed otherwise marks the whole house "asleep" even while someone else is up.
The override lets a deliberate answer beat that inference, and expires on its
own at the next quiet-hours end so it can't linger into the following day.
"""
from datetime import datetime, timedelta, timezone

import pytest


@pytest.fixture
def jcfg(load, tmp_path, monkeypatch):
    import sys
    from pathlib import Path
    # A couple of other test files (test_service_health.py,
    # test_recognition_frigate.py) swap sys.modules["jc.nova_config"] for a
    # throwaway fake and never restore it, so a cached entry left behind by an
    # earlier-collected test could be that fake rather than the real module.
    # Force a genuine reload of the real module for this fixture regardless
    # of collection order.
    sys.modules.pop("jc.nova_config", None)
    j = load("nova_config")
    monkeypatch.setattr(j, "CONFIG_PATH", Path(tmp_path / "config.json"))
    monkeypatch.setattr(j, "_cache", {})
    monkeypatch.setattr(j, "_loaded", False)
    return j


@pytest.fixture
def sd(load, jcfg):
    import sys
    # Force a fresh reload too: if some earlier-collected test already
    # triggered cognitive_core's lazy `from . import sleep_detection`, that
    # cached module's own `nova_config` name is bound to whatever instance
    # was live back then — not the freshly-reloaded, tmp_path-scoped one
    # `jcfg` just set up. Reloading here re-binds it correctly.
    sys.modules.pop("jc.sleep_detection", None)
    return load("sleep_detection")


def _freeze(monkeypatch, sd, now: datetime):
    """Pin dt_util.now()/utcnow() to the same aware instant, so override
    expiry math is deterministic regardless of the real wall clock."""
    monkeypatch.setattr(sd.dt_util, "now", lambda tz=None: now)
    monkeypatch.setattr(sd.dt_util, "utcnow", lambda: now)


def test_no_override_by_default(sd, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 21, 0, tzinfo=timezone.utc))
    assert sd._read_override() == ("auto", None)


def test_set_asleep_forces_sleeping_despite_no_occupancy(sd, fake_hass, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 15, tzinfo=timezone.utc))
    sd.set_override("asleep", "07:00")
    sleeping, reason = sd.is_sleeping(fake_hass, bedroom_area_ids=[], quiet_start="22:00", quiet_end="07:00")
    assert sleeping is True
    assert reason == "set to Asleep"


def test_set_awake_beats_bedroom_occupancy(sd, fake_hass, monkeypatch):
    """The exact false-positive this override exists for: someone is in a
    bedroom-flagged area during quiet hours, but a resident has explicitly
    said Awake — the house must NOT read as asleep."""
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 15, tzinfo=timezone.utc))
    fake_hass.states.set("binary_sensor.bedroom_occupancy", "on",
                          device_class="occupancy")
    monkeypatch.setattr(sd, "is_any_bedroom_occupied",
                         lambda hass, areas: (True, "bedroom"))
    sd.set_override("awake", "07:00")
    sleeping, reason = sd.is_sleeping(
        fake_hass, bedroom_area_ids=["bedroom"], quiet_start="22:00", quiet_end="07:00")
    assert sleeping is False
    assert reason == "set to Awake"


def test_override_expires_at_quiet_end_and_falls_back_to_auto(sd, fake_hass, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 15, tzinfo=timezone.utc))
    sd.set_override("asleep", "07:00")
    assert sd._read_override()[0] == "asleep"

    # Past the stored expiry (next day's 07:00) — override must be spent.
    _freeze(monkeypatch, sd, datetime(2026, 9, 14, 7, 30, tzinfo=timezone.utc))
    assert sd._read_override() == ("auto", None)
    sleeping, reason = sd.is_sleeping(
        fake_hass, bedroom_area_ids=[], quiet_start="22:00", quiet_end="07:00")
    assert sleeping is False
    assert reason == "awake"


def test_current_override_reflects_expiry(sd, monkeypatch):
    """The panel dropdown reads current_override(), not the raw stored key —
    it must flip back to 'auto' the moment expiry passes, not stay stuck on
    'asleep' forever (the bug this function was added to fix)."""
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 15, tzinfo=timezone.utc))
    sd.set_override("asleep", "07:00")
    assert sd.current_override() == "asleep"

    _freeze(monkeypatch, sd, datetime(2026, 9, 14, 7, 30, tzinfo=timezone.utc))
    assert sd.current_override() == "auto"


def test_set_auto_clears_override_immediately(sd, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 15, tzinfo=timezone.utc))
    sd.set_override("asleep", "07:00")
    sd.set_override("auto")
    assert sd._read_override() == ("auto", None)


def test_invalid_override_value_rejected(sd):
    with pytest.raises(ValueError):
        sd.set_override("napping")


# ── nightly prompt eligibility ───────────────────────────────────────────────

def test_prompt_not_eligible_before_prompt_time(sd, fake_hass, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 22, 30, tzinfo=timezone.utc))
    assert sd._prompt_eligible(fake_hass, {"sleep_prompt_time": "23:00"}) is False


def test_prompt_not_eligible_when_tv_on(sd, fake_hass, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 30, tzinfo=timezone.utc))
    fake_hass.states.set("media_player.lounge_tv", "playing")
    cfg = {"sleep_prompt_time": "23:00", "movie_media_player": "media_player.lounge_tv"}
    assert sd._prompt_eligible(fake_hass, cfg) is False


def test_prompt_eligible_past_time_with_tv_off(sd, fake_hass, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 30, tzinfo=timezone.utc))
    fake_hass.states.set("media_player.lounge_tv", "off")
    cfg = {"sleep_prompt_time": "23:00", "movie_media_player": "media_player.lounge_tv"}
    assert sd._prompt_eligible(fake_hass, cfg) is True


_ALARM = "alarm_control_panel.home_security"


@pytest.mark.parametrize("people, alarm, eligible", [
    ({"person.alex": "not_home"}, "disarmed", False),
    ({"person.alex": "Work"}, "disarmed", False),
    ({"person.alex": "home", "person.sam": "not_home"}, "disarmed", True),
    # A person with no tracker always reads unknown, so the alarm decides.
    ({"person.alex": "Work", "person.child": "unknown"}, "armed_away", False),
    ({"person.alex": "Work", "person.child": "unknown"}, "disarmed", True),
])
def test_prompt_is_not_sent_to_an_empty_house(
        sd, fake_hass, monkeypatch, people, alarm, eligible):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 30, tzinfo=timezone.utc))
    for eid, state in people.items():
        fake_hass.states.set(eid, state)
    fake_hass.states.set(_ALARM, alarm)
    cfg = {"sleep_prompt_time": "23:00", "security_alarm_entity": _ALARM}
    assert sd._prompt_eligible(fake_hass, cfg) is eligible


def test_coming_home_later_still_gets_tonights_prompt(sd, fake_hass, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 30, tzinfo=timezone.utc))
    monkeypatch.setattr(sd, "_PROMPTED_DATE", None)
    sent = []

    async def _fake_send(hass, quiet_end, config):
        sent.append(quiet_end)

    monkeypatch.setattr(sd, "_send_sleep_prompt", _fake_send)

    import asyncio
    fake_hass.states.set("person.alex", "not_home")
    asyncio.run(sd.maybe_prompt_sleep(fake_hass, {"sleep_prompt_time": "23:00"}))
    assert sent == []

    fake_hass.states.set("person.alex", "home")
    asyncio.run(sd.maybe_prompt_sleep(fake_hass, {"sleep_prompt_time": "23:00"}))
    assert sent == ["07:00"]


def test_prompt_not_eligible_when_already_overridden(sd, fake_hass, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 30, tzinfo=timezone.utc))
    sd.set_override("awake", "07:00")
    assert sd._prompt_eligible(fake_hass, {"sleep_prompt_time": "23:00"}) is False


def test_prompt_not_eligible_when_disabled(sd, fake_hass, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 30, tzinfo=timezone.utc))
    cfg = {"sleep_prompt_time": "23:00", "sleep_prompt_enabled": False}
    assert sd._prompt_eligible(fake_hass, cfg) is False


def test_maybe_prompt_marks_today_so_it_only_fires_once(sd, fake_hass, monkeypatch):
    now = datetime(2026, 9, 13, 23, 30, tzinfo=timezone.utc)
    _freeze(monkeypatch, sd, now)
    monkeypatch.setattr(sd, "_PROMPTED_DATE", None)
    sent = []

    async def _fake_send(hass, quiet_end, config):
        sent.append((quiet_end, config))

    monkeypatch.setattr(sd, "_send_sleep_prompt", _fake_send)

    import asyncio
    cfg = {"sleep_prompt_time": "23:00", "observer_quiet_end": "07:00"}
    asyncio.run(sd.maybe_prompt_sleep(fake_hass, cfg))
    assert sent == [("07:00", cfg)]
    assert sd._PROMPTED_DATE == now.date().isoformat()

    # Same tick again later tonight — must not re-send.
    asyncio.run(sd.maybe_prompt_sleep(fake_hass, cfg))
    assert sent == [("07:00", cfg)]


async def test_prompt_answer_saves_off_the_event_loop(sd, fake_hass, monkeypatch):
    # The notification answer arrives in an event loop callback, so the
    # config save must run in the executor, not in the callback itself.
    import types
    monkeypatch.setattr(sd.uuid, "uuid4", lambda: types.SimpleNamespace(hex="abcd1234ffff"))

    async def _sent(*a, **k):
        return True

    import sys
    notify = types.ModuleType("notify_targets")
    notify.async_send_configured_notifications = _sent
    monkeypatch.setitem(sys.modules, sd.__name__.rpartition(".")[0] + ".notify_targets", notify)
    ev = types.ModuleType("homeassistant.helpers.event")
    ev.async_call_later = lambda *a, **k: (lambda: None)
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.event", ev)
    handlers = []
    monkeypatch.setattr(fake_hass.bus, "async_listen",
                        lambda event, handler: handlers.append(handler) or (lambda: None))
    jobs = []
    monkeypatch.setattr(fake_hass, "async_add_executor_job",
                        lambda func, *args, **kw: jobs.append((func, args, kw)))
    direct = []
    monkeypatch.setattr(sd.nova_config, "set_many", lambda *a: direct.append(a))
    monkeypatch.setattr(sd.nova_config, "set", lambda *a: direct.append(a))

    await sd._send_sleep_prompt(fake_hass, "07:00", {})
    assert handlers
    handlers[0](types.SimpleNamespace(data={"action": "NOVA_SLEEP_YES_abcd1234"}))
    assert direct == []                       # nothing saved inside the callback
    assert len(jobs) == 1
    func, args, kw = jobs[0]
    assert func.__name__ == "set_override" and args[0] == "asleep"


def test_set_override_saves_once(sd, monkeypatch):
    _freeze(monkeypatch, sd, datetime(2026, 9, 13, 23, 15, tzinfo=timezone.utc))
    saves = []
    real = sd.nova_config.save
    monkeypatch.setattr(sd.nova_config, "save", lambda: saves.append(1) or real())
    sd.set_override("asleep", "07:00")
    assert len(saves) == 1
    assert sd._read_override()[0] == "asleep"
