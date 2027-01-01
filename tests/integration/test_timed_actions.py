"""A device action at a set time, through a real Chat turn on real Home
Assistant: its timer, its user accounts and its permission check are what is
being relied on. The plug is a bare state with a recorder for a service."""
from datetime import timedelta

import pytest
from homeassistant.core import callback

from .ha_test_common import async_fire_time_changed
from .test_chat_turn import _converse, _isolate_conversations_db, _setup_nova, _speech

PLUG = "switch.desk_plug"


@pytest.fixture
async def home(hass, tmp_path, monkeypatch, freezer):
    from custom_components.nova import timed_actions
    from custom_components.nova.agent_runtime.capabilities import control

    async def no_wait(_seconds):
        return None
    monkeypatch.setattr(control, "_VERIFY_SLEEP", no_wait)
    monkeypatch.setattr(timed_actions, "_db_path", lambda: str(tmp_path / "reminders.db"))
    _isolate_conversations_db(monkeypatch, tmp_path)
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2027-01-01 18:00:00+00:00")
    hass.states.async_set(PLUG, "on", {"friendly_name": "Desk Plug"})
    for service, state in (("turn_on", "on"), ("turn_off", "off")):
        @callback
        def _switch(call, state=state):
            hass.states.async_set(call.data["entity_id"], state, {"friendly_name": "Desk Plug"},
                                  context=call.context)
        hass.services.async_register("switch", service, _switch)
    return await _setup_nova(hass)


async def _later(hass, freezer, minutes):
    freezer.tick(timedelta(minutes=minutes))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def _say(hass, agent_id, text, user):
    said = _speech(await _converse(hass, agent_id, text, f"nova_chat_{user.id}", user_id=user.id))
    await hass.async_block_till_done()
    return said


async def test_the_plug_goes_off_at_its_time_and_names_who_asked(
        hass, home, freezer, hass_admin_user):
    said = await _say(hass, home, "turn off the desk plug in 10 minutes", hass_admin_user)
    assert "18:10" in said
    await _later(hass, freezer, 9)
    assert hass.states.get(PLUG).state == "on"
    await _later(hass, freezer, 2)
    assert hass.states.get(PLUG).state == "off"
    assert hass.states.get(PLUG).context.user_id == hass_admin_user.id


async def test_it_is_still_done_after_nova_was_stopped_and_started(
        hass, home, freezer, hass_admin_user):
    await _say(hass, home, "turn off the desk plug in 10 minutes", hass_admin_user)
    (entry,) = hass.config_entries.async_entries("nova")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await _later(hass, freezer, 11)
    assert hass.states.get(PLUG).state == "on"          # nothing runs while it is stopped
    assert await hass.config_entries.async_setup(entry.entry_id)
    await _later(hass, freezer, 0.1)
    assert hass.states.get(PLUG).state == "off"
    assert hass.states.get(PLUG).context.user_id == hass_admin_user.id


async def test_on_for_a_while_goes_back_by_itself(hass, home, freezer, hass_admin_user):
    hass.states.async_set(PLUG, "off", {"friendly_name": "Desk Plug"})
    await _say(hass, home, "turn on the desk plug for 30 minutes", hass_admin_user)
    assert hass.states.get(PLUG).state == "on"
    await _later(hass, freezer, 31)
    assert hass.states.get(PLUG).state == "off"


async def test_an_account_that_may_not_control_it_cannot_time_it(
        hass, home, freezer, hass_read_only_user):
    hass_read_only_user.mock_policy({"entities": {"entity_ids": {"light.mine": True}}})
    said = await _say(hass, home, "turn off the desk plug in 10 minutes", hass_read_only_user)
    assert "not allowed" in said
    await _later(hass, freezer, 11)
    assert hass.states.get(PLUG).state == "on"
