"""Tool calls a model wrote as text.

Some local models, now and then, print a tool call as their reply instead of
making it: ``search_web{"query": "..."}``, ``<tool_call>{...}</tool_call>``,
a bare ``{"name": ..., "arguments": ...}`` object or ``search_web(query="...")``.
Read as a reply, that raw text would be spoken. Only a reply that is wholly
one call is read here; a call inside a sentence is left as text.
"""
from __future__ import annotations

import ast
import json
import re
from typing import Any, Optional

_FENCE = re.compile(r"^```[a-zA-Z]*\s*(.*?)\s*```$", re.S)
_TAGGED = re.compile(r"^<tool_call>\s*(.*?)\s*(?:</tool_call>)?$", re.S)
_NAMED = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\s*(\(.*\)|\{.*\})$", re.S)
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# What makes brackets after a word arguments rather than prose: a key and a
# colon inside braces, or key=value (or **) inside parentheses.
_KEYED_BRACES = re.compile(r"^\{\s*[\"']?[A-Za-z_][A-Za-z0-9_]*[\"']?\s*:")
_KEYWORD_ARGS = re.compile(r"^(?:\*\*|[A-Za-z_][A-Za-z0-9_]*\s*=(?!=))")


def _unwrap(text: str) -> str:
    text = str(text or "").strip()
    for pattern in (_FENCE, _TAGGED):
        found = pattern.match(text)
        if found:
            text = found.group(1).strip()
    return text


def _as_object(value: Any) -> Optional[dict]:
    """Arguments as a JSON object; a JSON string holding one counts. Values
    JSON cannot carry (a set, NaN, infinity) make them unreadable."""
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    if not isinstance(value, dict):
        return None
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError):
        return None
    return value


def _json(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return None


def _bare_object(text: str) -> Optional[tuple[str, Optional[dict]]]:
    """{"name": ..., "arguments" or "parameters": {...}}. The arguments are
    None when they cannot be read."""
    body = _json(text)
    if not isinstance(body, dict) or not _IDENTIFIER.match(str(body.get("name", ""))):
        return None
    key = "arguments" if "arguments" in body else "parameters" if "parameters" in body else None
    if key is None:
        return None
    return body["name"], _as_object(body[key])


def _keywords(name: str, inner: str) -> Optional[dict]:
    """name(key="value", n=2): keyword arguments with literal values only."""
    try:
        call = ast.parse(f"{name}({inner})", mode="eval").body
        if (not isinstance(call, ast.Call) or call.args
                or any(kw.arg is None for kw in call.keywords)):
            return None
        return _as_object({kw.arg: ast.literal_eval(kw.value) for kw in call.keywords})
    except Exception:  # noqa: BLE001 - any odd text is simply not readable
        return None


def _named(text: str) -> Optional[tuple[str, Optional[dict]]]:
    """name{...}, name({...}) or name(key=value). The arguments are None when
    the reply has that shape but they cannot be read."""
    found = _NAMED.match(text)
    if not found:
        return None
    name, body = found.group(1), found.group(2)
    if body.startswith("("):
        inner = body[1:-1].strip()
        if not inner:
            return name, {}
        if inner.startswith("{"):
            body = inner
        elif _KEYWORD_ARGS.match(inner):
            return name, _keywords(name, inner)
        else:
            return None
    args = _as_object(body)
    if args is None and not _KEYED_BRACES.match(body):
        return None
    return name, args


def written_call(text: str) -> Optional[tuple[str, dict]]:
    """(tool name, arguments) when the whole reply is one readable call."""
    body = _unwrap(text)
    found = _bare_object(body) or _named(body)
    if found is None or found[1] is None:
        return None
    return found[0], found[1]


def looks_like_call(text: str) -> bool:
    """True when the whole reply is shaped like a call, readable or not."""
    body = _unwrap(text)
    return _bare_object(body) is not None or _named(body) is not None
