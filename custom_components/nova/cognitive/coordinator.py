"""The cognitive coordinator: the one place a proactive decision is made and
the only cognitive module allowed effects.

For one flagged event it:
  1. collects an immutable EventSnapshot once;
  2. runs the pure local evaluators in their explicit priority order and
     arbitrates between them (critical safety first);
  3. replays a learned verdict from the reasoning cache when one is fresh;
  4. asks the provider only where v7.119.0 did (no rule applied, no fresh
     cache entry, the connectivity breaker allows it) — never twice for one
     decision beyond the existing transient-error backoff;
  5. validates the reply; an unreadable, incomplete or invalid reply is a
     provider failure and the Local Mind decides, exactly as for an
     unreachable provider;
  6. learns only validated provider verdicts (cache_policy);
  7. returns the decision, and when the caller passes a `trace` dict, says
     in it how the decision was reached: "origin" (rule, cache, provider,
     local_mind or fallback) and "rule" (the reason code). The Observer
     keeps both in its Decision Record entry (8.47.0). Delivery (the output gate, routing, speech,
     notifications, policy) stays with the observer, which calls the
     existing output gate for every announcement.

After an unusable reply the provider is marked failed with the breaker and
the event's signature is held for a short, bounded time in the loaded
runtime (NovaRuntime.provider_holds), so a repeat of the same event goes
straight to the fallback without asking the provider or using breaker
capacity. Only a validated decision records provider success. The hold
stores no decision, is never persisted and dies with the runtime.
Cancellation always propagates.
"""
from __future__ import annotations

import logging
import re
from typing import Any, Callable, NamedTuple, Optional

from ..providers.errors import ProviderError, ProviderErrorKind, error_text
from . import cache_policy, presentation
from .arbitration import arbitrate
from .evaluators import (
    decision_from_cached,
    evaluate_basic_fallback,
    evaluate_local_rules,
    parse_summary,
)
from .models import (
    ORIGIN_LOCAL_MIND,
    R_LOCAL_MIND,
    Decision,
    EventSnapshot,
    ProviderFailure,
)
from .provider import parse_reply

_LOGGER = logging.getLogger(__name__.rpartition(".cognitive")[0] + ".reasoning_loop")

def _provider_holds(hass):
    """This loaded runtime's provider holds (cognitive/holds.py), through
    the runtime boundary; None when no Nova entry is loaded (then nothing
    is held). Never a module-level store and never hass.data."""
    try:
        from ..runtime import domain_runtime
        runtime = domain_runtime(hass)
    except Exception:
        return None
    return runtime.provider_holds if runtime is not None else None


class Hooks(NamedTuple):
    """The reasoning_loop seams the coordinator calls, resolved at call time
    so the module's long-standing monkeypatch points keep working."""

    local: Callable[..., Optional[dict]]
    rich_mode: Callable[[Any], bool]
    build_system_prompt: Callable[..., str]
    system_appendix: str


# ── Local rules ─────────────────────────────────────────────────────────────

def local_decision(snapshot: EventSnapshot, honorific: str) -> Optional[Decision]:
    """The winning local rule for this snapshot, voiced, or None."""
    winner = arbitrate(evaluate_local_rules(snapshot))
    if winner is None:
        return None
    return presentation.voiced(winner, honorific)


# ── Effects: history lookup, Local Mind, cache ─────────────────────────────

def _traced(trace: Optional[dict]) -> dict:
    """The trace keyword, only when the caller asked for one, so the
    long-standing seams keep their call shape."""
    return {"trace": trace} if trace is not None else {}


def _note(trace: Optional[dict], origin: str, rule: str) -> None:
    """Say in the caller's trace how the decision was reached."""
    if trace is not None:
        trace["origin"] = origin
        trace["rule"] = rule


async def replay_cached(hass, cached: dict, snapshot: EventSnapshot, honorific: str,
                        trace: Optional[dict] = None) -> dict:
    """A decision from a learned cache entry. The verdict comes from the
    cache; the voice from the Local Mind's composer, with a quick history
    lookup so replayed decisions carry novelty context."""
    from datetime import datetime
    hour = datetime.now().hour
    grade = "unknown"
    if cached.get("speak"):
        from .. import local_mind
        try:
            prof = await hass.async_add_executor_job(
                local_mind.history_profile, snapshot.entity_id, snapshot.to_state, hour)
            grade = prof.get("grade", "unknown")
        except Exception:
            pass
    d = decision_from_cached(snapshot, cached, grade=grade, hour=hour)
    _note(trace, d.origin, d.reason_code)
    return presentation.voiced(d, honorific).as_dict()


async def _local_mind(hass, snapshot: EventSnapshot, honorific: str,
                      trace: Optional[dict] = None) -> dict:
    _note(trace, ORIGIN_LOCAL_MIND, R_LOCAL_MIND)
    try:
        from .. import local_mind
        return await local_mind.assess(
            hass, honorific=honorific, entity_id=snapshot.entity_id, domain=snapshot.domain,
            device_class=snapshot.device_class, category=snapshot.category,
            from_state=snapshot.from_state, to_state=snapshot.to_state,
            friendly_name=snapshot.friendly_name, urgency=snapshot.urgency,
            anyone_home=snapshot.anyone_home,
            recent_announcements=list(snapshot.recent_announcements))
    except Exception as exc:
        _LOGGER.debug("Local Mind error (%s) — basic fallback", exc)
        d = evaluate_basic_fallback(snapshot)
        _note(trace, d.origin, d.reason_code)
        return presentation.voiced(d, honorific).as_dict()


async def _provider_failure_fallback(hass, sig: str, snapshot: EventSnapshot,
                                     honorific: str, trace: Optional[dict] = None) -> dict:
    """What a failed provider leaves: a stale but validated learned verdict
    when one exists, else the Local Mind."""
    from .. import reasoning_cache
    stale = reasoning_cache.get(sig, ignore_age=True)
    if stale is not None:
        reasoning_cache.note_hit(sig)
        return await replay_cached(hass, stale, snapshot, honorific, **_traced(trace))
    return await _local_mind(hass, snapshot, honorific, **_traced(trace))


def _learn(sig: str, decision: Decision, classifier_urgency: str) -> None:
    """The only reasoning-cache write in the cognitive path."""
    if not cache_policy.may_cache(decision):
        return
    from .. import reasoning_cache
    speak, urgency = cache_policy.cache_entry(decision, classifier_urgency)
    reasoning_cache.remember(sig, speak, urgency)


# A provider failure worth a short back-off and retry. A normalized
# ProviderError is judged by its kind (set from the HTTP status first);
# a connection failure is not retried. Anything else falls back to the
# old text match, with status numbers matched whole so "1500" is not "500".
# (Immutable literals only: this module keeps no module-level state.)
_TRANSIENT_KINDS = (
    ProviderErrorKind.RATE_LIMITED,
    ProviderErrorKind.TIMEOUT,
    ProviderErrorKind.PROVIDER_UNAVAILABLE,
)
_TRANSIENT_STATUS = r"(?<!\d)(?:503|429|500)(?!\d)"


def record_failure_for(exc: BaseException, tier: str) -> None:
    """Count a failed call against the tier's breaker, unless Nova's own
    daily AI limit refused it: the provider is fine (9.12.0)."""
    if isinstance(exc, ProviderError) and exc.kind == ProviderErrorKind.DAILY_LIMIT:
        return
    from .. import connectivity as _connectivity
    _connectivity.record_failure(tier)


def _is_transient(exc: BaseException) -> bool:
    if isinstance(exc, ProviderError):
        return exc.kind in _TRANSIENT_KINDS
    err_str = error_text(exc)
    return (bool(re.search(_TRANSIENT_STATUS, err_str))
            or "UNAVAILABLE" in err_str or "RESOURCE_EXHAUSTED" in err_str
            or "timeout" in err_str.lower())


# ── The decision ────────────────────────────────────────────────────────────

async def decide(hass, provider, *, hooks: Hooks, honorific: str, event_summary: str,
                 home_state_summary: str, classifier_urgency: str,
                 classifier_category: str, recent_announcements: list,
                 presence_context: str = "", anyone_home: bool = False,
                 entity_id: str = "", device_class: str = "", from_state: str = "",
                 to_state: str = "", friendly_name: str = "",
                 trace: Optional[dict] = None) -> dict:
    # A presence transition touching the literal "home" state is decided by
    # exact state comparison, never by provider judgment (see reasoning_loop).
    is_home_boundary_transition = classifier_category == "presence" and (
        (to_state == "home" and from_state != "home")
        or (from_state == "home" and to_state != "home"))

    # Rich Reasoning: medium/high events go to the provider first; low stays
    # local, the breaker still guards the call, and any failure falls back.
    rich = (hooks.rich_mode(hass) and classifier_urgency in ("medium", "high")
            and not is_home_boundary_transition)

    if not rich:
        local = hooks.local(
            event_summary, classifier_urgency, classifier_category, honorific,
            recent_announcements, anyone_home, from_state=from_state, to_state=to_state,
            entity_id=entity_id, friendly_name=friendly_name, device_class=device_class,
            **_traced(trace))
        if local is not None:
            _LOGGER.info("Reasoning local: %s",
                         local.get("message", local.get("reason", ""))[:80])
            return local

    from .. import connectivity, reasoning_cache

    # An event with no usable entity id has its missing fields read from the
    # summary text. A field that was given is never replaced.
    domain = entity_id.split(".", 1)[0] if "." in entity_id else ""
    if not domain:
        name_hint, entity_hint, domain, before_hint, after_hint = parse_summary(event_summary)
        entity_id = entity_id or entity_hint
        friendly_name = friendly_name or name_hint
        from_state = from_state or before_hint
        to_state = to_state or after_hint

    sig = reasoning_cache.signature(
        domain, device_class, classifier_category, from_state, to_state,
        anyone_home, classifier_urgency)

    snapshot = EventSnapshot.build(
        entity_id=entity_id, domain=domain, device_class=device_class,
        friendly_name=friendly_name, from_state=from_state, to_state=to_state,
        event_summary=event_summary, category=classifier_category,
        urgency=classifier_urgency, anyone_home=anyone_home,
        recent_announcements=recent_announcements)

    cached = reasoning_cache.get(sig)
    if cached is not None and not rich:
        reasoning_cache.note_hit(sig)
        dec = await replay_cached(hass, cached, snapshot, honorific, **_traced(trace))
        _LOGGER.info("Reasoning cache hit [%s]: speak=%s", sig, dec.get("speak"))
        return dec

    # The provider just returned an unusable reply for this same event:
    # don't ask it again yet, decide as for any provider failure. Checked
    # before the breaker so a held event never consumes a request or the
    # half-open probe.
    holds = _provider_holds(hass)
    if holds is not None and holds.held(sig):
        reasoning_cache.note_hit(sig)
        _LOGGER.info("Reasoning: recent unusable reply — fallback for [%s]", sig)
        return await _provider_failure_fallback(hass, sig, snapshot, honorific, **_traced(trace))

    # No fresh cache → we'd call the provider. Respect the breaker.
    if not connectivity.allow_request("reasoning"):
        reasoning_cache.note_hit(sig)
        _LOGGER.info("Reasoning: breaker OPEN — Local Mind for [%s]", sig)
        return await _local_mind(hass, snapshot, honorific, **_traced(trace))

    reasoning_cache.note_cloud_call()
    system = hooks.build_system_prompt(
        hass, honorific=honorific, task_context="observer") + "\n\n" + hooks.system_appendix
    # The reply is JSON, but its "message" is spoken or pushed: only that value
    # follows Nova's language (empty for English, so English prompts are unchanged).
    from .. import output_language
    system += output_language.field_directive(hass, "message")
    recent_block = ""
    if recent_announcements:
        recent_block = "\n\nRecent announcements (avoid repeating):\n" + "\n".join(
            f"- {a}" for a in recent_announcements[-5:])
    presence_block = f"\n\nPresence: {presence_context}" if presence_context else ""
    from ..prompt_fence import fence_home_data
    # The event text, device names and recent announcements can carry words
    # someone else wrote (a camera description, a calendar title), so they are
    # fenced. Nova's own classifier fields and the question stay outside.
    flagged = fence_home_data(
        f"FLAGGED EVENT:\n{event_summary}\n\n"
        f"Home state summary:\n{home_state_summary}"
        f"{presence_block}"
        f"{recent_block}")
    user_msg = (
        f"Classifier suggested urgency: {classifier_urgency}\n"
        f"Category: {classifier_category}\n\n"
        f"{flagged}\n\n"
        "Decide: speak or stay silent? Respond with JSON only."
    )
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": user_msg}]

    try:
        # The activity boundary runs the blocking SDK call in the executor.
        # Transient 503/429/500/timeout errors back off and retry, as before.
        from ..providers.activity import execute_chat
        response = None
        last_err = None
        for attempt in range(3):
            try:
                response = await execute_chat(
                    hass, provider, messages, role="reasoning", data_category="text",
                    temperature=0.4, max_tokens=200)
                break
            except Exception as exc:
                last_err = exc
                if not _is_transient(exc) or attempt == 2:
                    raise
                import asyncio
                backoff = 2 ** attempt  # 1s, 2s
                _LOGGER.info(
                    "Reasoning loop transient error (attempt %d), backing off %ds: %s",
                    attempt + 1, backoff, str(exc)[:120])
                await asyncio.sleep(backoff)
        if response is None:
            raise last_err or RuntimeError("no response after retries")
    except Exception as exc:
        _LOGGER.warning("Reasoning loop failed: %s", exc)
        record_failure_for(exc, "reasoning")
        return await _provider_failure_fallback(hass, sig, snapshot, honorific, **_traced(trace))

    # Provider health follows the validated outcome, not the transport: a
    # reply that isn't a valid decision counts against the breaker.
    outcome = parse_reply(getattr(response, "text", None),
                          classifier_urgency=classifier_urgency)
    if isinstance(outcome, ProviderFailure):
        # A reply Nova can't read is a provider failure, never a decision.
        connectivity.record_failure("reasoning")
        _LOGGER.warning(
            "Reasoning: provider reply not usable (%s: %s, %d chars) — fallback",
            outcome.kind, outcome.detail, outcome.reply_length)
        if holds is not None:
            holds.hold(sig)
        out = await _provider_failure_fallback(hass, sig, snapshot, honorific, **_traced(trace))
        out = dict(out)
        out.setdefault("provider_failure", outcome.kind)
        return out

    connectivity.record_success("reasoning")
    _note(trace, outcome.origin, outcome.reason_code)
    _learn(sig, outcome, classifier_urgency)
    return outcome.as_dict()
