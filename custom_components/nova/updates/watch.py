"""Update approvals (9.15.0).

Watches Marketplace and HACS updates (integrations, dashboard cards,
themes and the rest) and tells administrators about new ones in one phone
message per batch, each summarised from its release notes. The message
opens Home Assistant's own update page, where the administrator installs
it; Nova never installs an update or restarts Home Assistant.
"""
from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from typing import Any, Callable, Optional

from . import review
from ..persistence.files import OK, read_json, write_json_atomic

_LOGGER = logging.getLogger(__name__)

TITLE = "Nova: updates"
START_WAIT = 300.0
QUIET_WAIT = 60.0
RETRY_WAIT = 3600.0
KEEP = 90 * 86400.0
SUMMARY_NAMES = 5
PLATFORMS = ("marketplace", "hacs")
NEEDS_YOU_URI = "/nova/needs-you"


@dataclass(frozen=True)
class Candidate:
    entity_id: str
    name: str
    installed: str
    latest: str
    release_url: Optional[str]

    @property
    def key(self) -> str:
        return f"{self.entity_id}|{self.latest}"


def _safe_url(value: Any) -> Optional[str]:
    """Keep only http(s) links: third-party attributes must not inject a scheme."""
    url = str(value or "").strip()
    return url if url.lower().startswith(("https://", "http://")) else None


def find_candidates(hass, *, states=None, entities=None) -> list[Candidate]:
    """Updates of any kind waiting in the Marketplace or HACS."""
    if states is None:
        states = hass.states.async_all("update")
    if entities is None:
        from homeassistant.helpers import entity_registry as er
        entities = er.async_get(hass)
    found = []
    for st in states:
        if st.state != "on":
            continue
        entry = entities.async_get(st.entity_id)
        if entry is None or entry.platform not in PLATFORMS:
            continue
        attrs = st.attributes
        found.append(Candidate(
            entity_id=st.entity_id,
            name=str(attrs.get("friendly_name") or attrs.get("title") or st.entity_id),
            installed=str(attrs.get("installed_version") or ""),
            latest=str(attrs.get("latest_version") or ""),
            release_url=_safe_url(attrs.get("release_url"))))
    return sorted(found, key=lambda c: c.entity_id)


def _row(c: Candidate, summary: str) -> dict:
    return {"entity_id": c.entity_id, "name": c.name, "installed": c.installed,
            "latest": c.latest, "summary": summary, "release_url": c.release_url, "key": c.key}


class UpdateWatch:
    def __init__(self, hass, *, deliver=None, send=None, find=None, notes=None,
                 summarise=None, get_state=None, state_path=None,
                 run_in_executor: Any = "hass") -> None:
        self.hass = hass
        self._deliver = deliver
        self._send_fn = send
        self._find = find or find_candidates
        self._notes = notes or review.release_notes
        self._summarise = summarise or review.summarise
        self._get_state = get_state
        self._state_path = state_path
        self._executor = run_in_executor
        self._started: Optional[float] = None
        self._last_change = 0.0
        self._dirty = True
        self._retry_after = 0.0
        self._running = False
        self._no_phones = False
        self._enabled = False         # the setting, as the last tick read it
        self.rows: list[dict] = []

    # ── parts ──────────────────────────────────────────────────────────
    async def _io(self, fn, *args):
        if self._executor == "hass":
            return await self.hass.async_add_executor_job(fn, *args)
        return fn(*args)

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
                _LOGGER.warning("updates: %s not reached: %s", service, exc)
        return sent

    def _state_of(self, entity_id: str):
        if self._get_state is not None:
            return self._get_state(entity_id)
        return self.hass.states.get(entity_id)

    def _path(self):
        if self._state_path is not None:
            return self._state_path
        from .. import paths
        return paths.nova_path("update_approvals_state.json")

    def _read_state(self) -> dict:
        got = read_json(self._path())
        state = got.value if got.status == OK and isinstance(got.value, dict) else {}
        return {k: dict(state.get(k) or {}) for k in ("told", "waiting")}

    def _write_state(self, state: dict) -> None:
        try:
            write_json_atomic(self._path(), state)
        except Exception as exc:
            _LOGGER.debug("updates: state not saved: %s", exc)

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
    async def run_once(self, settings: dict, now: float) -> list[dict]:
        self._enabled = bool(settings.get("update_approvals_enabled", False))
        if not self._enabled:
            self.rows, self._dirty = [], True   # switched back on: look again at once
            return []
        # A run waiting on a summary must not be overlapped by the next tick,
        # or both tell the same update.
        if self._running or not self._due(now):
            return self.rows
        self._running = True
        try:
            return await self._run(now)
        finally:
            self._running = False

    async def _run(self, now: float) -> list[dict]:
        self._dirty, self._retry_after = False, 0.0
        found = self._find(self.hass)
        state = await self._io(self._read_state)
        waiting = {}
        for c in found:
            row = state["waiting"].get(c.key)
            if row is None:      # each version is summarised once
                notes = await self._notes(self.hass, c.entity_id)
                row = _row(c, await self._summarise(self.hass, c.name, c.installed, c.latest, notes))
            waiting[c.key] = row
        state["waiting"] = waiting
        self.rows = list(waiting.values())
        # A still-offered update stays told; a gone one is forgotten 90 days on.
        state["told"] = {k: (now if k in waiting else t) for k, t in state["told"].items()
                         if k in waiting or now - t <= KEEP}
        new = [r for r in self.rows if r["key"] not in state["told"]]
        if new:
            self._no_phones = False
            if await self._tell(new):
                for r in new:
                    state["told"][r["key"]] = now
            elif not self._no_phones:   # delivery failed: try again in an hour
                self._retry_after = now + RETRY_WAIT
        await self._io(self._write_state, state)
        return self.rows

    def _payload(self, new: list[dict]) -> dict:
        button = {"action": "URI", "title": "Open updates", "uri": "/config/updates"}
        if len(new) == 1:
            r = new[0]
            message = f"{r['name']} {r['installed']} → {r['latest']}: {r['summary']}"
            button["title"] = "Open update"
            button["uri"] += f"?more-info-entity-id={r['entity_id']}"
        else:
            names = ", ".join(f"{r['name']} {r['latest']}" for r in new[:SUMMARY_NAMES])
            more = f" and {len(new) - SUMMARY_NAMES} more" if len(new) > SUMMARY_NAMES else ""
            message = f"{len(new)} updates: {names}{more}."
        return {"title": TITLE, "message": message, "data": {"actions": [
            button,
            {"action": "URI", "title": "Open Needs you", "uri": NEEDS_YOU_URI}]}}

    async def _tell(self, new: list[dict]) -> bool:
        from ..delivery import PUSH_ALWAYS, DeliveryRequest
        payload = self._payload(new)
        digest = hashlib.sha256("|".join(sorted(r["key"] for r in new)).encode("utf-8")).hexdigest()[:12]
        req = DeliveryRequest(source="updates", message=payload["message"], title=TITLE,
                              push=PUSH_ALWAYS, phone_only=True, dedup_key=f"updates:{digest}",
                              log_message=f"{len(new)} update(s)")

        async def push(_request_id: str) -> list:
            return await self._send(payload)

        deliver = self._deliver
        if deliver is None:
            from ..delivery import async_deliver as deliver
        try:
            outcome = await deliver(self.hass, req, push=push)
        except Exception as exc:
            _LOGGER.warning("updates: delivery failed: %s", exc)
            return False
        return bool(getattr(outcome, "pushed", None))

    # ── the Needs you list ─────────────────────────────────────────────
    def _still_offered(self, row: dict) -> bool:
        st = self._state_of(row["entity_id"])
        return bool(st is not None and st.state == "on"
                    and str(st.attributes.get("latest_version") or "") == row["latest"])

    async def panel(self) -> dict:
        """The waiting updates Needs you shows."""
        if not self.rows and self._enabled:   # before the first run: the saved list
            state = await self._io(self._read_state)
            self.rows = list(state["waiting"].values())
        return {"updates": [r for r in self.rows if self._still_offered(r)]}


# ── module functions, as repairs/watch.py ──────────────────────────────
def _runtime(hass):
    try:
        from ..runtime import domain_runtime
        return domain_runtime(hass)
    except Exception:
        return None


def ensure_watch(hass, runtime) -> Optional[UpdateWatch]:
    if runtime is None:
        return None
    if getattr(runtime, "update_watch", None) is None:
        import time
        runtime.update_watch = UpdateWatch(hass)
        runtime.update_watch.started(time.time())
    return runtime.update_watch


def async_listen(hass, runtime_of=None) -> Callable:
    """Update entity changes, from setup on. Returns the unsubscribe.
    ``runtime_of`` is for tests."""
    import time
    try:
        from homeassistant.core import callback
    except ImportError:          # tests without Home Assistant
        def callback(fn):
            return fn
    runtime_of = runtime_of or _runtime

    @callback
    def _on_change(event) -> None:
        if not str(event.data.get("entity_id", "")).startswith("update."):
            return
        watch = ensure_watch(hass, runtime_of(hass))
        if watch is not None:
            watch.note_change(time.time())

    return hass.bus.async_listen("state_changed", _on_change)


async def scheduled_run(hass, runtime, settings: dict, now: float) -> Optional[list]:
    watch = ensure_watch(hass, runtime)
    if watch is None:
        return None
    return await watch.run_once(settings, now)
