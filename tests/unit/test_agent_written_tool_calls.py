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
    "Done (3 lights off)",
    "Yes (the front door is locked)",
    "Locked (since 22:00)",
    "Paris (France)",
    "Noted {see the log}",
    '{"name": "Living room lamp", "state": "on"}',
])
def test_ordinary_text_is_not_a_call(load, text):
    calls = load("agent_runtime.text_calls")
    assert calls.written_call(text) is None and not calls.looks_like_call(text)


@pytest.mark.parametrize("text", [
    "search_entities(query={[1]: 2})",
    "search_entities(query={1, 2})",
    "search_entities(limit=1e999)",
    'search_entities(**{"query": "office light"})',
    'search_entities{"query": NaN}',
])
def test_a_call_with_arguments_that_are_not_json_is_unreadable(load, text):
    calls = load("agent_runtime.text_calls")
    assert calls.written_call(text) is None and calls.looks_like_call(text)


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
    """The model gets one more go, then a short failure reply."""
    script = [{"text": text, "tool_calls": []}, {"text": text, "tool_calls": []}]
    result, client, _hass = await _run(agent, monkeypatch, script)
    assert "{" not in result and len(client.calls) == 2


async def test_a_second_go_after_an_unreadable_call_is_used(agent, monkeypatch):
    script = [{"text": 'unlock_everything{"all": true}', "tool_calls": []},
              {"text": "The office light is on.", "tool_calls": []}]
    result, _client, _hass = await _run(agent, monkeypatch, script)
    assert result == "The office light is on."


def test_a_call_is_run_only_when_the_request_offered_tools(load):
    """After repeated malformed calls Nova asks once with no tools, to settle
    for a plain answer; a call written then is not run."""
    from fakes import FakeHass
    loop = load("agent_runtime.loop")
    models = load("providers.models")
    reply = models.ChatResponse(text='search_entities{"query": "office light"}')
    tools = [{"function": {"name": "search_entities"}}]
    ran, _ = loop._written_call(reply, tools)
    assert [c.name for c in ran.tool_calls] == ["search_entities"]
    same, unreadable = loop._written_call(reply, None)
    assert same is None and unreadable
