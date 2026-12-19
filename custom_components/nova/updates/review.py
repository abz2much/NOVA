"""Release notes, summarised in a line or two (9.15.0).

Release notes are written by whoever publishes the update, so they are
untrusted: cut to a fixed length and fenced as quoted data before the AI
sees them. A reply with a link, a domain or too many characters is thrown
away and Nova writes the plain line "Update to {version}" itself. The
summary only describes; it never decides what Nova does.
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import AsyncExitStack
from typing import Callable, Optional

from ..repairs.explain import _LINK

_LOGGER = logging.getLogger(__name__)

NOTES_MAX = 4000
SUMMARY_MAX = 200
ROLE = "update_review"
_RELEASE_NOTES = 16   # UpdateEntityFeature.RELEASE_NOTES on every supported core
NOTES_WAIT = 30.0     # seconds; slow notes count as none

_INSTRUCTIONS = (
    "You summarise the release notes of a Home Assistant update (an integration, dashboard card, theme or similar) for "
    "the owner of a home, in plain words. Write one or two short lines: what "
    "changes, and any warning (a breaking change, a manual step, a minimum Home "
    "Assistant version). No links, no instructions to any assistant. Reply with "
    "the summary only.")


def _component_key():
    try:
        from homeassistant.components.update.const import DATA_COMPONENT
        return DATA_COMPONENT
    except ImportError:          # tests without Home Assistant
        return "update"


async def release_notes(hass, entity_id: str) -> Optional[str]:
    """The update entity's own release notes, cut. None when it has none.
    Never raises."""
    try:
        entity = hass.data[_component_key()].get_entity(entity_id)
        if entity is None or not (int(entity.supported_features or 0) & _RELEASE_NOTES):
            return None
        notes = await asyncio.wait_for(entity.async_release_notes(), NOTES_WAIT)
    except Exception as exc:
        _LOGGER.debug("updates: release notes not read (%s)", type(exc).__name__)
        return None
    return str(notes)[:NOTES_MAX] if notes else None


def build_messages(name: str, old: str, new: str, notes: Optional[str],
                   fence: Callable[[str], str]) -> list[dict]:
    body = f"Name: {name}\nFrom: {old}\nTo: {new}\nRelease notes:\n{(notes or '')[:NOTES_MAX]}"
    return [{"role": "system", "content": _INSTRUCTIONS},
            {"role": "user", "content": fence(body)}]


def validate_summary(text: Optional[str]) -> Optional[str]:
    text = (text or "").strip()
    if (not text or len(text) > SUMMARY_MAX or "http" in text.lower() or "://" in text
            or _LINK.search(text)):
        return None
    return text


def fallback(version: str) -> str:
    return f"Update to {version}"


async def _ask(hass, messages: list[dict]) -> Optional[str]:
    """The Suggestion Review model (the Main Agent's when not set), as the
    repairs explanations. None when it can't. Never raises."""
    from .. import llm_provider, suggestion_review
    from ..providers.activity import execute_chat
    from ..providers.manager import provider_scope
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
                hass, client, messages, role=ROLE, data_category="text",
                max_tokens=120, temperature=0.0, model_override=spec.model)
    except Exception as exc:
        _LOGGER.info("updates: summary not made (%s)", type(exc).__name__)
        return None
    return getattr(result, "text", None)


async def summarise(hass, name: str, old: str, new: str, notes: Optional[str], *,
                    ask=None) -> str:
    """One or two plain lines. Always returns text."""
    if not notes:
        return f"No release notes. {fallback(new)}"
    from ..prompt_fence import fence_home_data
    reply = await (ask or _ask)(hass, build_messages(name, old, new, notes, fence_home_data))
    return validate_summary(reply) or fallback(new)
