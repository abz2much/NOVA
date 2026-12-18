"""Home Assistant's own trace tools reach Nova for signed-in admins only.

Home Assistant 2026.12 added trace__list_traces and trace__get_trace to its
admin-only "homeassistant" LLM API. Nova adds just those two to a turn's
Assist tools when the person is an admin; anyone else, and older cores, get
the Assist tools as before.
"""
import importlib.util
from types import SimpleNamespace

from homeassistant.core import Context
from homeassistant.setup import async_setup_component

TRACE_TOOLS = {"trace__list_traces", "trace__get_trace"}
HAS_TRACE_TOOLS = importlib.util.find_spec("homeassistant.components.trace.llm") is not None


async def _tool_names(hass, user_id):
    for domain in ("homeassistant", "intent", "llm", "trace"):
        assert await async_setup_component(hass, domain, {})
    from custom_components.nova.conversation import NovaAgent
    turn = SimpleNamespace(context=Context(user_id=user_id), text="why", language="en",
                           device_id=None)
    api = await NovaAgent._get_hass_api(SimpleNamespace(hass=hass), turn)
    return {tool.name for tool in api.tools}


async def test_admin_gets_only_the_two_trace_tools_extra(hass, hass_admin_user,
                                                         hass_read_only_user):
    admin = await _tool_names(hass, hass_admin_user.id)
    plain = await _tool_names(hass, hass_read_only_user.id)
    assert admin - plain == (TRACE_TOOLS if HAS_TRACE_TOOLS else set())


async def test_non_admin_and_voice_get_no_trace_tools(hass, hass_read_only_user):
    assert not TRACE_TOOLS & await _tool_names(hass, hass_read_only_user.id)
    assert not TRACE_TOOLS & await _tool_names(hass, None)


async def test_admin_can_list_an_automation_s_runs(hass, hass_admin_user):
    if not HAS_TRACE_TOOLS:
        return
    from homeassistant.helpers import llm
    from custom_components.nova.agent_runtime.ha_tools import _ha_tools_to_openai_format
    assert await async_setup_component(hass, "automation", {"automation": {
        "id": "t1", "alias": "Test", "triggers": {"trigger": "event", "event_type": "go"},
        "actions": []}})
    hass.bus.async_fire("go")
    await hass.async_block_till_done()
    for domain in ("homeassistant", "intent", "llm", "trace"):
        assert await async_setup_component(hass, domain, {})
    from custom_components.nova.conversation import NovaAgent
    turn = SimpleNamespace(context=Context(user_id=hass_admin_user.id), text="why",
                           language="en", device_id=None)
    api = await NovaAgent._get_hass_api(SimpleNamespace(hass=hass), turn)
    schema = next(e["function"]["parameters"]
                  for e in _ha_tools_to_openai_format(api.tools, api.custom_serializer)
                  if e["function"]["name"] == "trace__list_traces")
    assert "entity_id" in schema["properties"]
    result = await api.async_call_tool(llm.ToolInput(
        tool_name="trace__list_traces", tool_args={"entity_id": "automation.test"}))
    assert len(result.data["traces"]) == 1


async def test_why_the_trace_tools_are_missing_is_logged(hass, hass_read_only_user, caplog):
    import logging
    with caplog.at_level(logging.DEBUG, logger="custom_components.nova.conversation"):
        await _tool_names(hass, hass_read_only_user.id)
    assert any(r.getMessage().startswith("Nova: HA trace tools unavailable")
               for r in caplog.records)
