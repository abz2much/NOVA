"""Home Assistant's Assist tools reach the model with their real inputs.

Home Assistant describes tool inputs with probatio schemas and no longer ships
voluptuous_openapi, so converting with that library gave every tool an empty
schema: HassTurnOn arrived with no name, area or domain to fill in.
"""
from homeassistant.core import Context
from homeassistant.helpers import llm
from homeassistant.setup import async_setup_component


async def test_assist_tools_keep_their_inputs(hass, hass_admin_user):
    for domain in ("homeassistant", "intent", "llm", "light"):
        assert await async_setup_component(hass, domain, {})
    from custom_components.nova.agent_runtime.ha_tools import _ha_tools_to_openai_format
    ctx = llm.LLMContext(platform="nova", context=Context(user_id=hass_admin_user.id),
                         language="en", assistant="conversation", device_id=None)
    api = await llm.async_get_api(hass, "assist", ctx)
    turn_on = next(e["function"]["parameters"]
                   for e in _ha_tools_to_openai_format(api.tools, api.custom_serializer)
                   if e["function"]["name"].endswith("HassTurnOn"))
    assert {"name", "area", "domain"} <= set(turn_on["properties"])
