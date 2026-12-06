"""Where the infrastructure audit speaks when the area has no speaker of its
own: the whole house speakers the user chose in the panel."""
import sys
import types


def test_the_announcement_speakers_saved_by_the_panel_are_used(load, fake_hass, monkeypatch):
    """The panel saves them as JSON text; reading that letter by letter found
    no speaker and fell back to the broadcast group only."""
    ev = types.ModuleType("homeassistant.helpers.event")
    ev.async_track_time_interval = lambda *a, **k: (lambda: None)
    ev.async_track_state_change_event = lambda *a, **k: (lambda: None)
    ev.async_call_later = lambda *a, **k: (lambda: None)
    monkeypatch.setitem(sys.modules, "homeassistant.helpers.event", ev)
    errors = types.ModuleType("homeassistant.exceptions")
    errors.HomeAssistantError = type("HomeAssistantError", (Exception,), {})
    monkeypatch.setitem(sys.modules, "homeassistant.exceptions", errors)
    pa = load("proactive_audio")
    fake_hass.states.set("media_player.hall", "idle")
    runtime = types.SimpleNamespace(
        runtime_config={"announcement_speakers": '["media_player.hall"]'})
    assert pa._resolve_broadcast_speakers(fake_hass, runtime) == ["media_player.hall"]
