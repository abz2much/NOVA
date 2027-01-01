"""Home Assistant is told who asked (13.0.0): every command Nova sends for a
person carries that request's own context, so history names them and their
permissions apply. What Nova does by itself names nobody.

Real Home Assistant, because its permission check is the thing being relied
on. Locks here are bare states with a recorder for a service, never a device.
"""
import asyncio
import json

import pytest
from homeassistant.core import Context, callback
from homeassistant.setup import async_setup_component

from .test_chat_turn import _converse, _isolate_conversations_db, _setup_nova, _speech


@pytest.fixture(autouse=True)
def _settings_loaded(hass, tmp_path, monkeypatch):
    from custom_components.nova import _prewarm_persisted_state, nova_config
    nova_config.configure(hass)
    nova_config.load()
    _prewarm_persisted_state()
    _isolate_conversations_db(monkeypatch, tmp_path)

    async def no_wait(_seconds):
        return None
    from custom_components.nova.agent_runtime.capabilities import control
    monkeypatch.setattr(control, "_VERIFY_SLEEP", no_wait)


@pytest.fixture
def sent(hass):
    """(domain.service, context) of each call, in order, all to recorders."""
    calls = []

    @callback
    def _record(call):
        calls.append((f"{call.domain}.{call.service}", call.context))
    for name in ("switch.turn_on", "switch.turn_off", "light.turn_on", "light.turn_off",
                 "climate.set_temperature", "media_player.volume_set", "scene.turn_on",
                 "lock.lock"):
        hass.services.async_register(*name.split("."), _record)
    for entity_id, state in (("switch.lamp", "off"), ("light.lamp", "on"),
                             ("climate.hall", "heat"), ("media_player.den", "idle"),
                             ("scene.calm", "unknown"), ("lock.shed", "unlocked")):
        hass.states.async_set(entity_id, state)
    return calls


async def _control(hass, monkeypatch):
    from custom_components.nova.agent_runtime.capabilities import control
    await control._exec_control_device(hass, {"entity_id": "switch.lamp", "action": "turn_on"})


async def _scene(hass, monkeypatch):
    from custom_components.nova.agent_runtime.capabilities import control
    await control._exec_run_scene_script(hass, {"entity_id": "scene.calm"})


async def _bulk(hass, monkeypatch):
    from custom_components.nova.agent_runtime.capabilities import control
    await control._exec_bulk_control(hass, {"domain": "light", "action": "turn_off",
                                            "whole_home": True})


async def _plan(hass, monkeypatch):
    from custom_components.nova.agent_runtime.capabilities import control
    await control._exec_execute_plan(hass, {"goal": "g", "steps": [
        {"domain": "light", "service": "turn_off", "entity_id": "light.lamp"}]})


async def _retry(hass, monkeypatch):
    from custom_components.nova.agent_runtime.capabilities import control
    await control._verify_control(hass, "switch.lamp", "turn_on", "switch", "turn_on",
                                  {"entity_id": "switch.lamp"})


def _local(action, entity_id, args):
    async def run(hass, monkeypatch):
        from custom_components.nova import local_engine
        assert await local_engine._execute_action(hass, action, entity_id, args)
    return run


async def _local_scene(hass, monkeypatch):
    from custom_components.nova import local_engine
    monkeypatch.setattr(local_engine, "_needs_confirmation_domain", lambda *a, **k: False)
    assert await local_engine._start_scene(hass, "scene.calm", "scene", "scene", None) is None


async def _goodnight_lights(hass, monkeypatch):
    from custom_components.nova import local_engine
    assert await local_engine._goodnight_lights(hass, "r1")


async def _goodnight_locks(hass, monkeypatch):
    from custom_components.nova import local_engine
    sent, _notes = await local_engine._goodnight_locks(hass, "r1", None)
    assert sent == ["lock.shed"]


def _phrase_entry(service, entity_id):
    return {"name": "my phrase", "action": {"service": service, "data": {},
                                            "target": {"entity_id": entity_id}}}


async def _phrase(hass, monkeypatch):
    from custom_components.nova import voice_phrase_runner
    await voice_phrase_runner.run_entry(
        hass, _phrase_entry("light.turn_off", "light.lamp"), device_id=None, user_id=None,
        honorific="", may_ask=False)


_OFFER = {"domain": "light", "service": "turn_off", "entity_ids": ["light.lamp"]}


async def _offer(hass, monkeypatch):
    from custom_components.nova import core_delivery
    assert await core_delivery._execute_action_data(hass, _OFFER, source="proactive_accepted")


async def _movie(hass, monkeypatch):
    from custom_components.nova import audio_routing, mode_scene
    monkeypatch.setattr(mode_scene, "_movie_area", lambda *a: "den")
    monkeypatch.setattr(audio_routing, "entity_area", lambda *a: "den")
    await mode_scene.apply_mode_entry(hass, "movie")


PLACES = {
    "control a device": _control, "scene": _scene, "group": _bulk, "plan": _plan,
    "second try": _retry,
    "local temperature": _local("set_temp", "climate.hall", {"temperature": 20}),
    "local volume": _local("volume_set", "media_player.den", {"volume_level": 30}),
    "local switch": _local("turn_on", "switch.lamp", {}),
    "local scene": _local_scene, "goodnight lights": _goodnight_lights,
    "goodnight locks": _goodnight_locks,
    "voice phrase": _phrase, "accepted offer": _offer, "movie mode": _movie,
}


@pytest.mark.parametrize("place", PLACES)
async def test_a_command_carries_the_request_it_came_from(
        hass, sent, monkeypatch, hass_admin_user, place):
    from custom_components.nova import asked_by
    asked = Context(user_id=hass_admin_user.id)
    with asked_by.request(asked):
        await PLACES[place](hass, monkeypatch)
        await hass.async_block_till_done()
    assert sent and all(context is asked for _service, context in sent)


async def test_what_nova_does_by_itself_names_nobody(hass, sent, hass_admin_user):
    """Even when it was set off while someone's request was being handled."""
    from custom_components.nova import asked_by, core_delivery
    with asked_by.request(Context(user_id=hass_admin_user.id)):
        assert await core_delivery._execute_action_data(
            hass, _OFFER, source="proactive_autonomous")
    assert [context.user_id for _service, context in sent] == [None]


async def test_two_people_at_once_are_never_mixed_up(hass):
    """Whole path: two Chat turns overlap, and each light change is its own
    person's."""
    entity_id = await _setup_nova(hass)
    seen = {}
    both_in = asyncio.Barrier(2)

    async def turn_on(call):
        await asyncio.wait_for(both_in.wait(), 10)
        seen[call.data["entity_id"]] = call.context.user_id
        hass.states.async_set(call.data["entity_id"], "on")
    hass.services.async_register("light", "turn_on", turn_on)
    users = {}
    for name in ("kitchen", "office"):
        hass.states.async_set(f"light.{name}", "off", {"friendly_name": f"{name} light"})
        users[name] = (await hass.auth.async_create_user(name)).id
    await asyncio.gather(*(
        _converse(hass, entity_id, f"turn on the {name} light", f"nova_chat_{uid}", user_id=uid)
        for name, uid in users.items()))
    await hass.async_block_till_done()
    assert seen == {f"light.{name}": uid for name, uid in users.items()}


# ── A person Home Assistant keeps from a device ─────────────────────────────

@pytest.fixture
async def restricted(hass, hass_read_only_user):
    """The request of a user who may control only input_boolean.mine."""
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "input_boolean", {"input_boolean": {
        "mine": {"initial": True}, "theirs": {"initial": True}}})
    hass_read_only_user.mock_policy({"entities": {"entity_ids": {"input_boolean.mine": True}}})
    return Context(user_id=hass_read_only_user.id)


async def test_a_device_you_may_not_control_stays_as_it_is(hass, restricted):
    from custom_components.nova import asked_by
    from custom_components.nova.agent_runtime.capabilities import control
    with asked_by.request(restricted):
        reply = json.loads(await control._exec_control_device(
            hass, {"entity_id": "input_boolean.theirs", "action": "turn_off"}))
    assert hass.states.get("input_boolean.theirs").state == "on"
    assert "error" in reply and not reply.get("success")


async def test_a_group_command_says_what_you_may_not_control(hass, restricted):
    from custom_components.nova import asked_by
    from custom_components.nova.agent_runtime.capabilities import control
    with asked_by.request(restricted):
        reply = json.loads(await control._exec_bulk_control(
            hass, {"domain": "input_boolean", "action": "turn_off"}))
        await hass.async_block_till_done()
    assert hass.states.get("input_boolean.mine").state == "off"
    assert hass.states.get("input_boolean.theirs").state == "on"
    assert reply["count"] == 1
    assert [f["entity_id"] for f in reply["failed"]] == ["input_boolean.theirs"]
    assert "not allowed" in reply["failed"][0]["error"]


async def test_a_phrase_that_does_not_wait_still_says_no(hass, restricted):
    """An automation is started without waiting, so Home Assistant's refusal
    would only reach the log and Nova would have said "Done"."""
    from custom_components.nova import asked_by, voice_phrase_runner
    assert await async_setup_component(hass, "automation", {"automation": {
        "id": "a1", "alias": "theirs", "triggers": [],
        "actions": [{"event": "theirs_ran"}]}})
    ran = []
    hass.bus.async_listen("theirs_ran", callback(lambda event: ran.append(event)))
    with asked_by.request(restricted):
        outcome = await voice_phrase_runner.run_entry(
            hass, _phrase_entry("automation.trigger", "automation.theirs"),
            device_id=None, user_id=restricted.user_id, honorific="", may_ask=False)
        await hass.async_block_till_done()
    assert ran == []
    assert outcome.status == "failed" and not outcome.result.success
    assert "not allowed" in outcome.result.text


@pytest.mark.parametrize("said, sent, refused", [
    ("turn off the office light", [], ["office"]),
    ("turn off all the lights", ["light.hall"], ["office"]),
    ("lock all the doors", [], ["shed"]),
    ("goodnight", ["light.hall"], ["office", "shed"]),
])
async def test_a_built_in_command_says_what_you_may_not_control(
        hass, hass_read_only_user, said, sent, refused):
    """Commands Nova answers without the AI: never "Done" for a refusal."""
    from custom_components.nova import asked_by, local_engine
    fired = []
    hass.bus.async_listen("fake_sent", callback(lambda e: fired.append(e.data["to"])))

    def does(entity_id):
        return [{"event": "fake_sent", "event_data": {"to": entity_id}}]
    assert await async_setup_component(hass, "template", {"template": [
        {"light": [{"name": name, "state": "{{ true }}", "turn_on": [],
                    "turn_off": does(f"light.{name}")} for name in ("hall", "office")]},
        {"lock": [{"name": "shed", "state": "{{ 'unlocked' }}", "unlock": [],
                   "lock": does("lock.shed")}]}]})
    await hass.async_block_till_done()
    hass_read_only_user.mock_policy({"entities": {"entity_ids": {"light.hall": True}}})
    with asked_by.request(Context(user_id=hass_read_only_user.id)):
        result = await local_engine.try_local(hass, said)
        await hass.async_block_till_done()
    assert set(fired) == set(sent)
    assert f"not allowed to control {' or '.join(refused)} in Home Assistant" in result.text
    assert "connectivity" not in result.text
    assert ("Done" in result.text) == (said == "turn off all the lights")


async def test_a_refused_reload_phrase_is_not_done(hass, restricted):
    """Home Assistant keeps this for admins, and only its answer says so."""
    from custom_components.nova import asked_by, voice_phrase_runner
    assert await async_setup_component(hass, "automation", {})
    with asked_by.request(restricted):
        outcome = await voice_phrase_runner.run_entry(
            hass, _phrase_entry("automation.reload", None), device_id=None,
            user_id=restricted.user_id, honorific="", may_ask=False)
    assert outcome.status == "failed" and not outcome.result.success


async def test_anyone_may_start_a_script_by_phrase(hass, restricted):
    """As in Home Assistant, which checks the steps, not the script."""
    from custom_components.nova import asked_by, voice_phrase_runner
    assert await async_setup_component(hass, "script", {"script": {
        "theirs": {"sequence": [{"event": "theirs_ran"}]}}})
    ran = []
    hass.bus.async_listen("theirs_ran", callback(lambda event: ran.append(event)))
    with asked_by.request(restricted):
        outcome = await voice_phrase_runner.run_entry(
            hass, _phrase_entry("script.turn_on", "script.theirs"), device_id=None,
            user_id=restricted.user_id, honorific="", may_ask=False)
        await hass.async_block_till_done()
    assert len(ran) == 1 and outcome.result.success


@pytest.fixture
async def light_group(hass):
    """light.both holds light.hall and light.office. The switched-off ones."""
    off = []
    hass.bus.async_listen("fake_off", callback(lambda e: off.append(e.data["light"])))
    assert await async_setup_component(hass, "light", {"light": [
        {"platform": "group", "name": "both", "entities": ["light.hall", "light.office"]}]})
    assert await async_setup_component(hass, "template", {"template": [{"light": [
        {"name": name, "state": "{{ true }}", "turn_on": [],
         "turn_off": [{"event": "fake_off", "event_data": {"light": name}}]}
        for name in ("hall", "office")]}]})
    await hass.async_block_till_done()
    return off


async def test_a_group_is_refused_when_one_of_its_lights_is(
        hass, hass_read_only_user, light_group):
    """Home Assistant checks a group's members, so Nova has to as well."""
    from custom_components.nova import asked_by, local_engine
    from custom_components.nova.agent_runtime.capabilities import control
    hass_read_only_user.mock_policy({"entities": {"entity_ids": {
        "light.both": True, "light.hall": True}}})
    with asked_by.request(Context(user_id=hass_read_only_user.id)):
        reply = json.loads(await control._exec_bulk_control(
            hass, {"domain": "light", "action": "turn_off"}))
        await hass.async_block_till_done()
        single = await local_engine.try_local(hass, "turn off the both light")
    assert set(light_group) == {"hall"} and reply["count"] == 1
    assert {f["entity_id"] for f in reply["failed"]} == {"light.both", "light.office"}
    assert "not allowed to control both in Home Assistant" in single.text


@pytest.mark.parametrize("user_id, allowed", [(None, True), ("deleted", False)])
async def test_a_request_with_no_account_works_and_a_deleted_one_does_not(
        hass, light_group, user_id, allowed):
    """A voice satellite sends no account: it must keep working."""
    from custom_components.nova import asked_by
    from custom_components.nova.agent_runtime.capabilities import control
    with asked_by.request(Context(user_id=user_id)):
        reply = json.loads(await control._exec_bulk_control(
            hass, {"domain": "light", "action": "turn_off"}))
        await hass.async_block_till_done()
    assert set(light_group) == ({"hall", "office"} if allowed else set())
    assert reply["count"] == (3 if allowed else 0)


async def test_movie_mode_dims_what_you_may_control_and_names_the_rest(
        hass, hass_read_only_user, monkeypatch):
    from custom_components.nova import asked_by, audio_routing, mode_scene
    from custom_components.nova.agent_runtime.capabilities import safety_modes
    monkeypatch.setattr(mode_scene, "_movie_area", lambda *_a: "den")
    monkeypatch.setattr(audio_routing, "entity_area", lambda *_a: "den")
    dimmed = []
    hass.services.async_register("light", "turn_on", callback(
        lambda call: dimmed.extend(call.data["entity_id"])))
    for name in ("hall", "office"):
        hass.states.async_set(f"light.{name}", "on", {"friendly_name": name})
    hass_read_only_user.mock_policy({"entities": {"entity_ids": {"light.hall": True}}})
    with asked_by.request(Context(user_id=hass_read_only_user.id)):
        reply = json.loads(await safety_modes._exec_set_mode(hass, {"mode": "movie"}))
        await hass.async_block_till_done()
    assert dimmed == ["light.hall"]
    assert reply["ok"] and reply["not_allowed"] == (
        "You are not allowed to control office in Home Assistant.")


async def test_a_long_refusal_names_three_and_counts_the_rest(hass, restricted):
    from custom_components.nova import asked_by
    lights = [f"light.n{i}" for i in range(1, 9)]
    for entity_id in lights:
        hass.states.async_set(entity_id, "on", {"friendly_name": entity_id[6:]})
    with asked_by.request(restricted):
        assert await asked_by.refusal(hass, lights) == (
            "You are not allowed to control n1, n2, n3 or 5 more in Home Assistant.")
