"""The repairs watcher (9.13.0).

Watches Home Assistant's Repairs and tells administrators about new ones in
one phone message per run, explained in plain words. An administrator's tap
may run an allow-listed fix (kinds.py, checked by class in flows.py) or
ignore a repair that has no fix; anything else is left to the Repairs page.
A tap counts only from an administrator, within 24 hours, and only while the
repair is still exactly what was shown. The Activity log gets no names.
"""
from __future__ import annotations

import hashlib
import json
import logging
import secrets
from typing import Any, Callable, Optional

from . import explain, flows as _flows, kinds, renames as _renames
from ..persistence.files import OK, read_json, write_json_atomic

_LOGGER = logging.getLogger(__name__)

PREFIX = "NOVA_REPAIR_"
TITLE = "Nova: repairs"
START_WAIT = 300.0
QUIET_WAIT = 60.0
RETRY_WAIT = 3600.0
BUTTON_TTL = 24 * 3600.0
KEEP_REPORTED = 90 * 86400.0
SUMMARY_TITLES = 5
NEEDS_YOU_URI = "/nova/needs-you"
_OPTION_TITLES = {"remove": "Remove", "ignore": "Keep it"}
STALE = "That repair was already handled."
_OUTCOME_TEXT = {"fixed": "Done.", "ignored": "Ignored."}


def _hash(issue) -> str:
    raw = json.dumps([issue.data or {}, issue.translation_placeholders or {}],
                     sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def _general(issue) -> str:
    """A name-free label for logs: the integration and the kind only."""
    return f"{issue.domain} repair ({issue.translation_key or 'issue'})"


def _ignored(issue) -> bool:
    return getattr(issue, "dismissed_version", None) is not None


def _default_token(hass) -> str:
    """Eight hex of this install's own: a button another install sent is
    never acted on."""
    try:
        entries = hass.config_entries.async_entries("nova")
        secret = entries[0].entry_id if entries else ""
    except Exception:
        secret = ""
    return hashlib.sha256(f"nova-repairs|{secret}".encode("utf-8")).hexdigest()[:8]


class RepairsWatch:
    def __init__(self, hass, *, deliver=None, send=None, is_admin=None, registry=None,
                 research=None, templates=None, store=None, renames=None, state_path=None,
                 allow=None, flows=None, token=None, log=None, language=None,
                 skip=None, run_in_executor: Any = "hass") -> None:
        self.hass = hass
        self._deliver = deliver
        self._send_fn = send
        self._is_admin = is_admin
        self._registry = registry
        self._research = research or explain.research
        self._templates = templates or explain.templates_for
        self.store = store or explain.ExplanationStore()
        self.renames = renames or _renames.RenameStore()
        self._state_path = state_path
        self._allow = kinds.ALLOW_LIST if allow is None else allow
        self._flows = flows or _flows
        self._token = token
        self._log = log
        self._language = language
        self._skip = skip
        self._executor = run_in_executor
        self._started: Optional[float] = None
        self._last_change = 0.0
        self._dirty = True
        self._retry_after = 0.0
        self._running = False
        self.rows: list[dict] = []

    # ── parts ──────────────────────────────────────────────────────────
    async def _io(self, fn, *args):
        if self._executor == "hass":
            return await self.hass.async_add_executor_job(fn, *args)
        return fn(*args)

    def _reg(self):
        if self._registry is not None:
            return self._registry
        from homeassistant.helpers import issue_registry as ir
        return ir.async_get(self.hass)

    def token(self) -> str:
        if self._token is None:
            self._token = _default_token(self.hass)
        return self._token

    def language(self) -> str:
        return self._language or getattr(getattr(self.hass, "config", None), "language", "en") or "en"

    async def _send(self, payload: dict) -> list:
        if self._send_fn is not None:
            sent = list(await self._send_fn(payload) or [])
            self._no_phones = not sent
            return sent
        from ..voice_confirm import admin_phone_services
        services = await admin_phone_services(self.hass)
        self._no_phones = not services
        sent = []
        for service in services:
            try:
                await self.hass.services.async_call("notify", service, dict(payload))
                sent.append(service)
            except Exception as exc:
                _LOGGER.warning("repairs: %s not reached: %s", service, exc)
        return sent

    async def _admin(self, user_id: Optional[str]) -> bool:
        if self._is_admin is not None:
            return bool(await self._is_admin(user_id))
        if not user_id:
            return False
        try:
            user = await self.hass.auth.async_get_user(user_id)
        except Exception:
            return False
        return bool(user and user.is_admin and user.is_active)

    def _note(self, text: str) -> None:
        if self._log is not None:
            self._log(text)
            return
        try:
            from ..websocket import nova_log
            nova_log("REPAIRS", text)
        except Exception:
            pass

    def _path(self) -> str:
        if self._state_path is not None:
            return self._state_path
        from .. import paths
        return paths.nova_path("repairs_state.json")

    def _read_state(self) -> dict:
        got = read_json(self._path())
        state = got.value if got.status == OK and isinstance(got.value, dict) else {}
        return {"reported": dict(state.get("reported") or {}), "refs": dict(state.get("refs") or {})}

    def _write_state(self, state: dict) -> None:
        try:
            write_json_atomic(self._path(), state)
        except Exception as exc:
            _LOGGER.debug("repairs: state not saved: %s", exc)

    def _entry(self, issue) -> Optional[kinds.AllowEntry]:
        return kinds.allow_entry(issue.domain, issue.translation_key, self._allow)

    # ── timing ─────────────────────────────────────────────────────────
    def started(self, now: float) -> None:
        self._started = now

    def note_change(self, now: float) -> None:
        self._last_change, self._dirty = now, True

    def _due(self, now: float) -> bool:
        if self._started is None or now < self._started + START_WAIT:
            return False
        if now - self._last_change < QUIET_WAIT:
            return False
        return self._dirty or bool(self._retry_after and now >= self._retry_after)

    # ── one run ────────────────────────────────────────────────────────
    def _skipped(self) -> set:
        """Restart repairs Nova's own update installs caused (9.15.0): update
        approvals asks about those, so they are not told twice."""
        if self._skip is not None:
            return self._skip()
        updates = getattr(_runtime(self.hass), "update_watch", None)
        return updates.installed_keys() if updates is not None else set()

    def _active(self, skip: frozenset = frozenset()) -> list:
        return [i for i in list(self._reg().issues.values())
                if getattr(i, "active", True) and not _ignored(i) and i.domain != "nova"
                and f"{i.domain}|{i.issue_id}" not in skip]

    async def _explain(self, issue, now: float, researched: dict) -> tuple[str, str]:
        """(title, explanation) with Nova's own values filled in."""
        key = issue.translation_key or issue.issue_id
        values = dict(issue.translation_placeholders or {})
        tpl = await self._templates(self.hass, issue.domain, key, self.language())
        title_tpl, desc_tpl = tpl if tpl else (issue.issue_id, "")
        kind = kinds.kind_of(issue.domain, issue.translation_key, issue.issue_id, self.language())
        text = await self._io(self.store.get, kind, now)
        if text is None and tpl:
            if kind not in researched:
                researched[kind] = await self._research(self.hass, title_tpl, desc_tpl)
                if researched[kind]:
                    await self._io(self.store.put, kind, researched[kind], now)
            text = researched[kind]
        text = text or desc_tpl or title_tpl

        def _filled() -> tuple[str, str]:
            describe = (lambda eid: _renames.describe(eid, self.renames, now))
            return (explain.fill(title_tpl, values, lambda eid: None),
                    explain.fill(text, values, describe))
        return await self._io(_filled)

    async def _row(self, issue, now: float, researched: dict) -> dict:
        title, text = await self._explain(issue, now, researched)
        entry = self._entry(issue)
        options: list[str] = []
        if issue.is_fixable and entry is not None:
            options = await self._flows.options(self.hass, issue, entry) or []
        offers = kinds.offers(issue.is_fixable, entry if options else None)
        return {"domain": issue.domain, "issue_id": issue.issue_id, "hash": _hash(issue),
                "title": title, "explanation": text, "offers": list(offers),
                "options": options, "fixable": bool(issue.is_fixable)}

    async def run_once(self, settings: dict, now: float) -> list[dict]:
        if not settings.get("repairs_watch_enabled", False):
            self.rows, self._dirty = [], True   # switched back on: look again at once
            return []
        # A run waiting on research must not be overlapped by the next tick,
        # or both tell the same new repair.
        if self._running or not self._due(now):
            return self.rows
        self._running = True
        try:
            return await self._run(now)
        finally:
            self._running = False

    async def _run(self, now: float) -> list[dict]:
        self._dirty, self._retry_after = False, 0.0
        researched: dict = {}
        skip = await self._io(self._skipped)
        self.rows = [await self._row(i, now, researched) for i in self._active(skip)]
        state = await self._io(self._read_state)
        # A still-open repair stays told; a gone one is forgotten 90 days on.
        active = {f"{r['domain']}|{r['issue_id']}|{r['hash']}" for r in self.rows}
        state["reported"] = {k: (now if k in active else t) for k, t in state["reported"].items()
                             if k in active or now - t <= KEEP_REPORTED}
        state["refs"] = {r: v for r, v in state["refs"].items() if now - v["sent"] <= BUTTON_TTL}
        new = [r for r in self.rows
               if f"{r['domain']}|{r['issue_id']}|{r['hash']}" not in state["reported"]]
        if new:
            self._no_phones = False
            if await self._tell(new, state, now):
                for r in new:
                    state["reported"][f"{r['domain']}|{r['issue_id']}|{r['hash']}"] = now
            elif not self._no_phones:   # no admin phone: wait for the next change
                self._retry_after = now + RETRY_WAIT
        await self._io(self._write_state, state)
        return self.rows

    def _payload(self, new: list[dict], state: dict, now: float) -> dict:
        if len(new) > 1:
            names = ", ".join(r["title"] for r in new[:SUMMARY_TITLES])
            more = f" and {len(new) - SUMMARY_TITLES} more" if len(new) > SUMMARY_TITLES else ""
            return {"title": TITLE, "message": f"{len(new)} new repairs: {names}{more}.",
                    "data": {"actions": [{"action": "URI", "title": "Open Needs you",
                                          "uri": NEEDS_YOU_URI}]}}
        row = new[0]
        ref = secrets.token_hex(4)
        state["refs"][ref] = {"domain": row["domain"], "issue_id": row["issue_id"],
                              "hash": row["hash"], "sent": now}
        acts = []
        if "approve" in row["offers"]:
            acts += [{"action": f"{PREFIX}APPROVE_{self.token()}_{ref}_{o}",
                      "title": _OPTION_TITLES.get(o, o.title())} for o in row["options"][:2]]
        if "ignore" in row["offers"]:
            acts.append({"action": f"{PREFIX}IGNORE_{self.token()}_{ref}", "title": "Ignore"})
        acts.append({"action": "URI", "title": "Open Repairs", "uri": "/config/repairs"})
        return {"title": TITLE, "message": f"{row['title']}: {row['explanation']}",
                "data": {"actions": acts}}

    async def _tell(self, new: list[dict], state: dict, now: float) -> bool:
        payload = self._payload(new, state, now)
        from ..delivery import PUSH_ALWAYS, DeliveryRequest
        req = DeliveryRequest(source="repairs", message=payload["message"], title=TITLE,
                              push=PUSH_ALWAYS, phone_only=True,
                              dedup_key=f"repairs:{len(new)}:{new[0]['hash']}",
                              log_message=f"{len(new)} new Home Assistant repair(s)")

        async def push(_request_id: str) -> list:
            return await self._send(payload)

        deliver = self._deliver
        if deliver is None:
            from ..delivery import async_deliver as deliver
        try:
            outcome = await deliver(self.hass, req, push=push)
        except Exception as exc:
            _LOGGER.warning("repairs: delivery failed: %s", exc)
            return False
        return bool(getattr(outcome, "pushed", None))

    # ── acting ─────────────────────────────────────────────────────────
    def _current(self, domain: str, issue_id: str, expect_hash: Optional[str]):
        issue = self._reg().async_get_issue(domain, issue_id)
        if issue is None or _ignored(issue) or (expect_hash and _hash(issue) != expect_hash):
            return None
        return issue

    def _drop(self, domain: str, issue_id: str) -> None:
        """A handled repair leaves the panel's list now, not at the next run."""
        self.rows = [r for r in self.rows
                     if (r["domain"], r["issue_id"]) != (domain, issue_id)]

    async def approve(self, domain: str, issue_id: str, option: str, user_id: Optional[str],
                      expect_hash: Optional[str] = None) -> str:
        if not await self._admin(user_id):
            return "refused"
        issue = self._current(domain, issue_id, expect_hash)
        if issue is None:
            return "stale"
        entry = self._entry(issue)
        if not issue.is_fixable or entry is None or option not in entry.options:
            return "refused"
        outcome = await self._flows.run(self.hass, issue, entry, option)
        self._note(f"{_general(issue)}: {outcome}")
        if outcome in ("fixed", "ignored"):
            self._drop(domain, issue_id)
        return outcome

    async def ignore(self, domain: str, issue_id: str, user_id: Optional[str],
                     expect_hash: Optional[str] = None) -> str:
        if not await self._admin(user_id):
            return "refused"
        issue = self._current(domain, issue_id, expect_hash)
        if issue is None:
            return "stale"
        if issue.is_fixable:
            return "refused"
        self._reg().async_ignore(domain, issue_id, True)
        self._note(f"{_general(issue)}: ignored")
        self._drop(domain, issue_id)
        return "ignored"

    async def handle_action(self, action: Any, user_id: Optional[str], now: float) -> bool:
        if not isinstance(action, str) or not action.startswith(PREFIX):
            return False
        kind, _, rest = action[len(PREFIX):].partition("_")
        token, _, rest = rest.partition("_")
        ref, _, option = rest.partition("_")
        if kind not in ("APPROVE", "IGNORE") or token != self.token():
            return False
        if not await self._admin(user_id):
            return False
        state = await self._io(self._read_state)
        sent = state["refs"].get(ref)
        if not sent or now - float(sent.get("sent", 0)) > BUTTON_TTL:
            await self._send({"title": TITLE, "message": STALE})
            return True
        args = (sent["domain"], sent["issue_id"])
        if kind == "APPROVE":
            outcome = await self.approve(*args, option, user_id, sent["hash"])
        else:
            outcome = await self.ignore(*args, user_id, sent["hash"])
        text = STALE if outcome == "stale" else _OUTCOME_TEXT.get(
            outcome, "Not done: open Repairs to finish it.")
        await self._send({"title": TITLE, "message": text})
        return True


# ── module functions, as security/watch.py ─────────────────────────────
def _runtime(hass):
    try:
        from ..runtime import domain_runtime
        return domain_runtime(hass)
    except Exception:
        return None


def get_watch(hass) -> Optional[RepairsWatch]:
    rt = _runtime(hass)
    return getattr(rt, "repairs_watch", None) if rt else None


def ensure_watch(hass, runtime) -> Optional[RepairsWatch]:
    if runtime is None:
        return None
    if getattr(runtime, "repairs_watch", None) is None:
        import time
        runtime.repairs_watch = RepairsWatch(hass)
        runtime.repairs_watch.started(time.time())
    return runtime.repairs_watch


def async_listen(hass) -> Callable:
    """Phone taps and repairs registry changes, from setup on. Returns the
    unsubscribe."""
    import time
    try:
        from homeassistant.core import callback
        from homeassistant.helpers.issue_registry import EVENT_REPAIRS_ISSUE_REGISTRY_UPDATED
    except ImportError:          # tests without Home Assistant
        def callback(fn):
            return fn
        EVENT_REPAIRS_ISSUE_REGISTRY_UPDATED = "repairs_issue_registry_updated"

    @callback
    def _on_action(event) -> None:
        action = event.data.get("action")
        if not isinstance(action, str) or not action.startswith(PREFIX):
            return
        watch = ensure_watch(hass, _runtime(hass))
        if watch is not None:
            user_id = getattr(getattr(event, "context", None), "user_id", None)
            hass.async_create_task(watch.handle_action(action, user_id, time.time()))

    @callback
    def _on_change(_event) -> None:
        watch = ensure_watch(hass, _runtime(hass))
        if watch is not None:
            watch.note_change(time.time())

    unsubs = [hass.bus.async_listen("mobile_app_notification_action", _on_action),
              hass.bus.async_listen(EVENT_REPAIRS_ISSUE_REGISTRY_UPDATED, _on_change)]

    def _unsub() -> None:
        for unsub in unsubs:
            unsub()
    return _unsub


async def scheduled_run(hass, runtime, settings: dict, now: float) -> Optional[list]:
    watch = ensure_watch(hass, runtime)
    if watch is None:
        return None
    return await watch.run_once(settings, now)
