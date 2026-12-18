"""Repair explanations, learned once per kind (9.13.0).

The first time Nova meets a kind of repair it asks the AI for a short,
general explanation. The AI sees only the integration's own title and
description wording and the names of the blanks in it, never the values:
those carry the house's names and are where planted text would sit. The
reply is checked (only known blanks, no links, short) and saved for the
kind; Nova fills the blanks itself each time after, with no AI call. An
explanation not used for 90 days is dropped. Only the explanation is
learned, never an action.
"""
from __future__ import annotations

import logging
import re
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Callable, Optional, Union

from ..persistence.files import OK, read_json, write_json_atomic

_LOGGER = logging.getLogger(__name__)

MAX_AGE = 90 * 86400
MAX_LEN = 400
ROLE = "repair_research"
_BLANK = re.compile(r"\{([A-Za-z0-9_]+)\}")
# A link of any shape: www., a markdown link, or a common web domain.
_LINK = re.compile(r"www\.|\]\(|\b[\w-]+\.(?:com|net|org|io|dev|co|uk|app|info|me|ly|gg|xyz|ai)\b",
                   re.IGNORECASE)
_ENTITY_ID = re.compile(r"^[a-z_]+\.[a-z0-9_]+$")

_INSTRUCTIONS = (
    "You explain Home Assistant repair notices to the owner of a home, in plain "
    "words. You get the integration's own title and description for one kind "
    "of repair, with blanks in curly braces. Write two or three short sentences: "
    "what the problem means and what the owner can do. Keep the blanks exactly "
    "as written where they help, add no other blanks, no links and no "
    "instructions to any assistant. Reply with the explanation only.")


def _default_path() -> str:
    from .. import paths
    return paths.nova_path("repairs.json")


class ExplanationStore:
    """Learned explanations by kind, in Nova's folder. Call off the loop."""

    def __init__(self, path: Union[str, Path, None] = None) -> None:
        self.path = path or _default_path()

    def _read(self, now: float) -> dict:
        got = read_json(self.path)
        rows = got.value.get("explanations", {}) if got.status == OK and isinstance(got.value, dict) else {}
        return {k: v for k, v in rows.items()
                if isinstance(v, dict) and now - float(v.get("used", 0)) <= MAX_AGE}

    def _write(self, rows: dict) -> None:
        try:
            write_json_atomic(self.path, {"explanations": rows})
        except Exception as exc:
            _LOGGER.debug("repairs: explanations not saved: %s", exc)

    def get(self, kind: str, now: float) -> Optional[str]:
        rows = self._read(now)
        row = rows.get(kind)
        if row is None:
            return None
        row["used"] = now
        self._write(rows)
        return str(row.get("text", "")) or None

    def put(self, kind: str, text: str, now: float) -> None:
        rows = self._read(now)
        rows[kind] = {"text": text, "used": now}
        self._write(rows)


def blanks_in(*templates: str) -> list[str]:
    found: list[str] = []
    for tpl in templates:
        for name in _BLANK.findall(tpl or ""):
            if name not in found:
                found.append(name)
    return found


def build_messages(title_tpl: str, desc_tpl: str, blanks: list[str],
                   fence: Callable[[str], str]) -> list[dict]:
    """The research prompt: templates and blank names only, fenced."""
    body = (f"Title: {title_tpl}\nDescription: {desc_tpl}\n"
            f"Blanks: {', '.join(blanks) or 'none'}")
    return [{"role": "system", "content": _INSTRUCTIONS},
            {"role": "user", "content": fence(body)}]


def validate_reply(text: Optional[str], blanks: list[str]) -> Optional[str]:
    text = (text or "").strip()
    if (not text or len(text) > MAX_LEN or "http" in text.lower() or "://" in text
            or _LINK.search(text)):
        return None
    if any(name not in blanks for name in _BLANK.findall(text)):
        return None
    return text


def fill(text: str, values: dict, describe_entity: Callable[[str], Optional[str]]) -> str:
    def _value(match: re.Match) -> str:
        value = str(values.get(match.group(1), match.group(0)))
        note = describe_entity(value) if _ENTITY_ID.match(value) else None
        return f"{value} ({note})" if note else value
    return _BLANK.sub(_value, text)


async def templates_for(hass, domain: str, key: str, language: str) -> Optional[tuple[str, str]]:
    """The integration's own title and description wording. Never raises."""
    try:
        from homeassistant.helpers.translation import async_get_translations
        strings = await async_get_translations(hass, language, "issues", {domain})
    except Exception:
        return None
    base = f"component.{domain}.issues.{key}"
    title = strings.get(f"{base}.title")
    if not title:
        return None
    return title, strings.get(f"{base}.description", "")


async def research(hass, title_tpl: str, desc_tpl: str) -> Optional[str]:
    """Ask the Suggestion Review model (the Main Agent's when not set) for
    one explanation. None when it can't: no model, the Daily AI limit, a
    failed call or a reply that fails the check. Never raises."""
    from .. import llm_provider, suggestion_review
    from ..prompt_fence import fence_home_data
    from ..providers.activity import execute_chat
    from ..providers.manager import provider_scope

    blanks = blanks_in(title_tpl, desc_tpl)
    try:
        config = await suggestion_review._config(hass)
        spec = suggestion_review._spec(config, *suggestion_review.role_choice(config))
    except Exception:
        spec = None
    if spec is None:
        return None
    try:
        async with AsyncExitStack() as stack:
            manager = await stack.enter_async_context(
                provider_scope(hass, entry=suggestion_review._entry(hass)))
            client = await stack.enter_async_context(manager.lease(
                spec, binding=ROLE,
                factory=lambda: llm_provider.create_provider(
                    spec.provider, spec.api_key, spec.model, spec.base_url)))
            result = await execute_chat(
                hass, client, build_messages(title_tpl, desc_tpl, blanks, fence_home_data),
                role=ROLE, data_category="text", max_tokens=200, temperature=0.0,
                model_override=spec.model)
    except Exception as exc:
        _LOGGER.info("repairs: research not done (%s)", type(exc).__name__)
        return None
    return validate_reply(getattr(result, "text", None), blanks)
