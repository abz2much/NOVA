"""OpenAI Responses wire format, for GPT-5.4 and newer.

Chat Completions refuses tools for these models unless reasoning is off, and
the newest cannot turn it off. Nothing is stored at OpenAI (``store`` is
false), so a turn that called tools must be handed back whole, its encrypted
reasoning included. It rides on the turn's first tool call as
``extra_content = {"openai": {"output": [...]}}`` and is replayed from there.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from .errors import ProviderError, ProviderErrorKind
from .models import ChatMessage, ChatRequest, ChatResponse, ImagePart, TextPart, ToolCall, Usage
from .openai_wire import openai_raw, parse_tool_arguments
from .reasoning import visible_text


def _content(message: ChatMessage) -> str | list[dict]:
    if isinstance(message.content, str):
        return message.content
    parts: list[dict] = []
    for part in message.content:
        if isinstance(part, TextPart):
            parts.append({"type": "input_text", "text": part.text})
        elif isinstance(part, ImagePart):
            parts.append({"type": "input_image", "image_url": part.url,
                          "detail": part.detail or "auto"})
    return parts


def _recorded_output(calls: tuple[ToolCall, ...]) -> Optional[list[dict]]:
    """The output items recorded on this turn, when they still describe
    exactly these calls. None for another provider's turn."""
    own = (calls[0].extra_content or {}).get("openai") if calls else None
    output = own.get("output") if isinstance(own, dict) else None
    if not isinstance(output, list):
        return None
    recorded = [item.get("call_id") for item in output if item.get("type") == "function_call"]
    return output if recorded == [c.id for c in calls] else None


def _input_items(message: ChatMessage) -> list[dict]:
    if message.role == "tool":
        return [{"type": "function_call_output", "call_id": message.tool_call_id or "",
                 "output": _content(message)}]
    recorded = _recorded_output(message.tool_calls)
    if recorded is not None:
        return recorded
    content = _content(message)
    items: list[dict] = []
    if content or not message.tool_calls:
        items.append({"role": message.role, "content": content})
    items.extend({"type": "function_call", "call_id": c.id, "name": c.name,
                  "arguments": json.dumps(dict(c.args))} for c in message.tool_calls)
    return items


def build_responses_kwargs(request: ChatRequest, model: str, *, max_output_tokens: int,
                           effort: str) -> dict[str, Any]:
    """The responses.create keyword arguments for a request."""
    kwargs: dict[str, Any] = {
        "model": model,
        "input": [item for m in request.messages for item in _input_items(m)],
        "max_output_tokens": max_output_tokens,
        "reasoning": {"effort": effort},
        "store": False,
    }
    if request.tools:
        kwargs["tools"] = [
            {"type": "function", "name": t.name, "description": t.description,
             "parameters": dict(t.parameters), "strict": False} for t in request.tools]
        kwargs["tool_choice"] = "auto"
    return kwargs


def parse_response(resp: Any, *, provider: str, model: str) -> ChatResponse:
    """Normalize a Responses reply. Reasoning is never read, only carried."""
    output = getattr(resp, "output", None)
    if not isinstance(output, list):
        raise ProviderError(ProviderErrorKind.MALFORMED_RESPONSE, provider)
    calls = [item for item in output if getattr(item, "type", None) == "function_call"]
    extra = {"openai": {"output": [item.model_dump(mode="json", exclude_none=True)
                                   for item in output]}} if calls else None
    tool_calls = tuple(
        ToolCall(id=str(item.call_id or ""), name=str(item.name or ""),
                 args=parse_tool_arguments(item.arguments, provider),
                 extra_content=extra if i == 0 else None)
        for i, item in enumerate(calls))
    text = visible_text(getattr(resp, "output_text", None))
    usage = getattr(resp, "usage", None)
    return ChatResponse(
        text=text,
        tool_calls=tool_calls,
        usage=Usage(input_tokens=getattr(usage, "input_tokens", None),
                    output_tokens=getattr(usage, "output_tokens", None)),
        provider=provider,
        model=model,
        raw=openai_raw(text, tool_calls),
        truncated=getattr(getattr(resp, "incomplete_details", None), "reason", None)
        == "max_output_tokens",
    )
