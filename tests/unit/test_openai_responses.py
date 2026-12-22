"""GPT-5.4 and newer go through OpenAI's Responses API: Chat Completions
refuses tools for them unless reasoning is off, and the newest cannot turn it
off. Fake SDK client only; nothing contacts OpenAI."""
import json
import sys
from types import SimpleNamespace as NS

import pytest

TOOL = {"type": "function", "function": {
    "name": "control_device", "description": "Control one device.",
    "parameters": {"type": "object", "properties": {"entity_id": {"type": "string"}}}}}


class _Item(NS):
    """An output item as the SDK gives it."""

    def model_dump(self, **_kwargs):
        return dict(vars(self))


REASONING = _Item(type="reasoning", id="rs_1", summary=[], encrypted_content="sealed")
PREAMBLE = _Item(type="message", id="msg_1", role="assistant", phase="commentary",
                 content=[{"type": "output_text", "text": "On it.", "annotations": []}])
CALL = _Item(type="function_call", id="fc_1", call_id="call_1", name="control_device",
             arguments='{"entity_id": "light.desk"}')


def _reply(*output, text="", reason=None):
    return NS(output=list(output), output_text=text,
              usage=NS(input_tokens=11, output_tokens=7),
              incomplete_details=NS(reason=reason) if reason else None)


@pytest.fixture
def ask(load):
    """ask(messages) sends one request; ask.sent is what reached the SDK."""
    lp = load("llm_provider")
    models = sys.modules["jc.providers.models"]

    def send(messages, model="gpt-5.4", reply=None, tools=None, cls="OpenAIProvider"):
        send.sent, send.api = {}, None

        def create(api, answer):
            def call(**kwargs):
                send.api = api
                send.sent.update(kwargs)
                return answer
            return NS(create=call)
        chat = NS(choices=[NS(message=NS(content="ok", tool_calls=[]))], usage=None)
        provider = object.__new__(getattr(lp, cls))
        provider.model, provider.api_key, provider.base_url = model, "k", None
        provider._client = NS(responses=create("responses", reply or _reply(text="ok")),
                              chat=NS(completions=create("chat", chat)))
        return provider.complete(models.ChatRequest.from_legacy(messages, tools, 64, 0.0, None))
    return send


HELLO = [{"role": "user", "content": "hi"}]


@pytest.mark.parametrize("model, api", [
    ("gpt-5.4", "responses"), ("gpt-5.4-mini", "responses"), ("gpt-5.10", "responses"),
    ("gpt-6-astra", "responses"), ("gpt-6.2-sol", "responses"),
    ("ft:gpt-5.4-mini:org::abc", "responses"),
    ("gpt-5-mini", "chat"), ("gpt-5-mini-2025-08-07", "chat"), ("gpt-5.3", "chat"),
    ("gpt-5.4-chat-latest", "chat"), ("gpt-4o", "chat"), ("o4-mini", "chat"),
])
def test_only_gpt_5_4_and_newer_use_the_responses_api(ask, model, api):
    ask(HELLO, model=model)
    assert ask.api == api


def test_a_custom_endpoint_keeps_chat_completions(ask):
    ask(HELLO, model="gpt-5.4", cls="CustomProvider")
    assert ask.api == "chat"


def test_the_request(ask):
    ask([{"role": "system", "content": "Be Nova."}, *HELLO], tools=[TOOL])
    oc = sys.modules["jc.providers.openai_compatible"]
    assert ask.sent == {
        "model": "gpt-5.4",
        "input": [{"role": "system", "content": "Be Nova."}, {"role": "user", "content": "hi"}],
        "max_output_tokens": 64 + oc._REASONING_TOKEN_ROOM,
        "reasoning": {"effort": "low"},
        "store": False,
        "tools": [{"type": "function", "name": "control_device",
                   "description": "Control one device.",
                   "parameters": TOOL["function"]["parameters"], "strict": False}],
        "tool_choice": "auto",
    }


def test_a_picture_is_sent_as_input_image(ask):
    ask([{"role": "user", "content": [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAAA"}},
        {"type": "text", "text": "Who is it?"}]}])
    assert ask.sent["input"] == [{"role": "user", "content": [
        {"type": "input_image", "image_url": "data:image/jpeg;base64,AAAA", "detail": "auto"},
        {"type": "input_text", "text": "Who is it?"}]}]


def test_the_reply_is_read_with_its_usage(ask):
    out = ask(HELLO, reply=_reply(text="Hello.", reason="max_output_tokens"))
    assert (out.text, out.truncated) == ("Hello.", True)
    assert (out.usage.input_tokens, out.usage.output_tokens) == (11, 7)
    assert ask(HELLO).truncated is False


def test_a_tool_round_trip_hands_the_whole_turn_back(ask):
    """The model's turn (its reasoning included) must return with the tool's
    result, after Nova has stored it as an OpenAI shaped history message."""
    out = ask(HELLO, tools=[TOOL], reply=_reply(REASONING, PREAMBLE, CALL, text="On it."))
    (call,) = out.tool_calls
    assert (call.id, call.name, dict(call.args)) == (
        "call_1", "control_device", {"entity_id": "light.desk"})
    assert "sealed" not in repr(out)
    turn = json.loads(json.dumps({"role": "assistant", "content": out.text,
                                  "tool_calls": [call.to_openai()]}))
    ask([*HELLO, turn, {"role": "tool", "tool_call_id": "call_1", "content": "done"}],
        tools=[TOOL])
    assert ask.sent["input"] == [
        {"role": "user", "content": "hi"}, vars(REASONING), vars(PREAMBLE), vars(CALL),
        {"type": "function_call_output", "call_id": "call_1", "output": "done"}]


def test_a_turn_from_another_provider_is_sent_without_its_extras(ask):
    ask([*HELLO, {"role": "assistant", "content": "On it.", "tool_calls": [{
        "id": "g1", "type": "function", "extra_content": {"google": {"steps": [{"id": "g1"}]}},
        "function": {"name": "control_device", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "g1", "content": "done"}])
    assert ask.sent["input"][1:] == [
        {"role": "assistant", "content": "On it."},
        {"type": "function_call", "call_id": "g1", "name": "control_device", "arguments": "{}"},
        {"type": "function_call_output", "call_id": "g1", "output": "done"}]


@pytest.mark.parametrize("arguments", ["{not json", "[1]"])
def test_unreadable_tool_arguments_are_a_provider_error(ask, arguments):
    errors = sys.modules["jc.providers.errors"]
    bad = _Item(type="function_call", call_id="c", name="control_device", arguments=arguments)
    with pytest.raises(errors.ProviderError) as caught:
        ask(HELLO, reply=_reply(bad))
    assert caught.value.kind is errors.ProviderErrorKind.MALFORMED_RESPONSE
