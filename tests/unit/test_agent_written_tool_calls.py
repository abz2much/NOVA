"""A local model sometimes writes a tool call as text instead of calling the
tool. When the whole reply is one call to a tool on offer, Nova runs it as a
real call (the same grant, policy and confirmation checks); a reply shaped
like a call that cannot be run is never spoken."""
import pytest

from test_agent_run_agent_ambiguity_dispatch import _run, agent  # noqa: F401

_QUERY = {"query": "office light"}


@pytest.mark.parametrize("text", [
    'search_entities{"query": "office light"}',
    'search_entities({"query": "office light"})',
    'search_entities(query="office light")',
    '{"name": "search_entities", "arguments": {"query": "office light"}}',
    '{"name": "search_entities", "parameters": "{\\"query\\": \\"office light\\"}"}',
    '<tool_call>{"name": "search_entities", "arguments": {"query": "office light"}}</tool_call>',
    '```json\n{"name": "search_entities", "arguments": {"query": "office light"}}\n```',
])
def test_a_whole_reply_written_as_a_call_is_read(load, text):
    calls = load("agent_runtime.text_calls")
    assert calls.written_call(text) == ("search_entities", _QUERY)


@pytest.mark.parametrize("text", [
    "The office light is on.",
    "I searched for {office light} and found it.",
    'Here it is: search_entities{"query": "office light"}',
    '{"temperature": 21}',
    "",
])
def test_ordinary_text_is_not_a_call(load, text):
    assert load("agent_runtime.text_calls").written_call(text) is None


async def test_a_call_written_as_text_runs_and_is_not_spoken(agent, monkeypatch):
    script = [
        {"text": 'search_entities{"query": "office light"}', "tool_calls": []},
        {"text": "I found the office lights.", "tool_calls": []},
    ]
    result, client, _hass = await _run(agent, monkeypatch, script)
    assert result == "I found the office lights."
    tool_turn = client.calls[1]["messages"]
    assert any(m.get("role") == "tool" for m in tool_turn)


@pytest.mark.parametrize("text", [
    'unlock_everything{"all": true}',
    'search_entities{query: <|"|>office<|"|>}',
])
async def test_a_call_that_cannot_run_is_never_spoken(agent, monkeypatch, text):
    result, client, _hass = await _run(agent, monkeypatch, [{"text": text, "tool_calls": []}])
    assert "{" not in result and len(client.calls) == 1
