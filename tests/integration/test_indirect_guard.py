"""Reading what a script, scene or automation would do (9.11.0) against a
REAL Home Assistant: one that unlocks, opens or disarms is seen, however it
is written, and a harmless one is not."""
from homeassistant.setup import async_setup_component

from custom_components.nova import indirect_guard

UNLOCK = {"action": "lock.unlock", "target": {"entity_id": "lock.front_door"}}
LIGHT = {"action": "light.turn_on", "target": {"entity_id": "light.hall"}}


async def _home(hass):
    assert await async_setup_component(hass, "script", {"script": {
        "let_in": {"sequence": [LIGHT, UNLOCK]},
        "deep": {"sequence": [{"choose": [{"conditions": [], "sequence": [UNLOCK]}]}]},
        "outer": {"sequence": [{"action": "script.let_in"}]},
        "welcome_home": {"sequence": [{"scene": "scene.welcome"}]},
        "garage": {"sequence": [{"action": "cover.open_cover",
                                 "target": {"entity_id": "cover.garage_door"}}]},
        "templated": {"sequence": [{"action": "{{ 'lock.unlock' }}",
                                    "target": {"entity_id": "lock.front_door"}}]},
        "night": {"sequence": [LIGHT, {"action": "lock.lock",
                                       "target": {"entity_id": "lock.front_door"}},
                               {"delay": {"seconds": 1}}]},
    }})
    assert await async_setup_component(hass, "scene", {"scene": [
        {"name": "Welcome", "entities": {"lock.front_door": "unlocked", "light.hall": "on"}},
        {"name": "Evening", "entities": {"lock.front_door": "locked", "light.hall": "on"}},
    ]})
    assert await async_setup_component(hass, "automation", {"automation": [
        {"id": "let_in", "alias": "Let in",
         "triggers": [{"trigger": "event", "event_type": "nova_test"}], "actions": [UNLOCK]},
        {"id": "lights", "alias": "Lights",
         "triggers": [{"trigger": "event", "event_type": "nova_test"}], "actions": [LIGHT]},
    ]})
    await hass.async_block_till_done()


async def test_what_lowers_a_guard_is_seen(hass):
    await _home(hass)
    for name in ("let_in", "deep", "outer", "welcome_home", "garage", "templated"):
        assert indirect_guard.lowers_guard(hass, "script", "turn_on", f"script.{name}"), name
        assert indirect_guard.lowers_guard(hass, "script", name, ""), name
    assert indirect_guard.lowers_guard(hass, "scene", "turn_on", "scene.welcome")
    assert indirect_guard.lowers_guard(hass, "automation", "trigger", "automation.let_in")


async def test_what_is_harmless_is_not(hass):
    await _home(hass)
    assert not indirect_guard.lowers_guard(hass, "script", "turn_on", "script.night")
    assert not indirect_guard.lowers_guard(hass, "script", "night", "")
    assert not indirect_guard.lowers_guard(hass, "scene", "turn_on", "scene.evening")
    assert not indirect_guard.lowers_guard(hass, "automation", "trigger", "automation.lights")
    assert not indirect_guard.lowers_guard(hass, "script", "turn_off", "script.let_in")


async def test_a_script_that_does_not_exist_fails_closed(hass):
    await _home(hass)
    assert indirect_guard.lowers_guard(hass, "script", "turn_on", "script.nowhere")
