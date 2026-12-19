"""Update approvals (9.15.0).

Watches Marketplace and HACS updates (integrations, dashboard cards,
themes and the rest) and tells administrators
about new ones in one phone message per batch, each summarised from its
release notes. Install now installs them as the administrator who tapped;
when an install Nova ran needs a restart, a second message asks before any
restart. Nothing installs or restarts without a tap. The Activity log gets
no names.
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import secrets
from dataclasses import dataclass
from typing import Any, Callable, Optional

from . import review
from ..persistence.files import OK, read_json, write_json_atomic

_LOGGER = logging.getLogger(__name__)

PREFIX = "NOVA_UPDATE_"
TITLE = "Nova: updates"
START_WAIT = 300.0
QUIET_WAIT = 60.0
BUTTON_TTL = 24 * 3600.0
RETRY_WAIT = 3600.0
INSTALL_WAIT = 600.0   # Nova stops waiting; Home Assistant carries on
KEEP = 90 * 86400.0
SUMMARY_NAMES = 5
PLATFORMS = ("marketplace", "hacs")
_SPECIFIC_VERSION = 2   # UpdateEntityFeature.SPECIFIC_VERSION on every supported core
NEEDS_YOU_URI = "/nova/needs-you"
STALE = "Those updates were already handled."
NO_RESTART = "Nothing waits for a restart."


@dataclass(frozen=True)
class Candidate:
    entity_id: str
    name: str
    installed: str
    latest: str
    unique_id: str
    platform: str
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
            unique_id=str(entry.unique_id), platform=entry.platform,
            release_url=_safe_url(attrs.get("release_url"))))
    return sorted(found, key=lambda c: c.entity_id)


def installed_by_nova(path) -> set[str]:
    """The restart repairs ("domain|issue_id") that Nova's own installs
    caused, for the repairs watcher to leave alone. Call off the loop."""
    got = read_json(path)
    state = got.value if got.status == OK and isinstance(got.value, dict) else {}
    installed = state.get("installed")
    return set(installed) if isinstance(installed, dict) else set()


def _default_token(hass) -> str:
    """Eight hex of this install's own: a button another install sent is
    never acted on."""
    try:
        entries = hass.config_entries.async_entries("nova")
        secret = entries[0].entry_id if entries else ""
    except Exception:
        secret = ""
    return hashlib.sha256(f"nova-updates|{secret}".encode("utf-8")).hexdigest()[:8]


def _row(c: Candidate, summary: str) -> dict:
    return {"entity_id": c.entity_id, "name": c.name, "installed": c.installed,
            "latest": c.latest, "summary": summary, "release_url": c.release_url, "key": c.key,
            "unique_id": c.unique_id, "platform": c.platform}


class UpdateWatch:
    def __init__(self, hass, *, deliver=None, send=None, is_admin=None, find=None, notes=None,
                 summarise=None, services=None, registry=None, get_state=None, repo_url=None,
                 state_path=None, token=None, log=None, run_in_executor: Any = "hass") -> None:
        self.hass = hass
        self._deliver = deliver
        self._send_fn = send
        self._is_admin = is_admin
        self._find = find or find_candidates
        self._notes = notes or review.release_notes
        self._summarise = summarise or review.summarise
        self._services = services
        self._registry = registry
        self._get_state = get_state
        self._repo_url = repo_url
        self._state_path = state_path
        self._token = token
        self._log = log
        self._executor = run_in_executor
        self._started: Optional[float] = None
        self._last_change = 0.0
        self._dirty = True
        self._retry_after = 0.0
        self._running = False
        self._no_phones = False
        self._enabled = False         # the setting, as the last tick read it
        # Runs and taps read and write one state file: one at a time.
        self._lock = asyncio.Lock()
        self.rows: list[dict] = []
        self._installed: dict = {}    # restart repairs Nova's installs caused

    # ── parts ──────────────────────────────────────────────────────────
    async def _io(self, fn, *args):
        if self._executor == "hass":
            return await self.hass.async_add_executor_job(fn, *args)
        return fn(*args)

    def token(self) -> str:
        if self._token is None:
            self._token = _default_token(self.hass)
        return self._token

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
            nova_log("UPDATES", text)
        except Exception:
            pass

    def _reg(self):
        if self._registry is not None:
            return self._registry
        from homeassistant.helpers import issue_registry as ir
        return ir.async_get(self.hass)

    def _svc(self):
        return self._services if self._services is not None else self.hass.services

    def _state_of(self, entity_id: str):
        if self._get_state is not None:
            return self._get_state(entity_id)
        return self.hass.states.get(entity_id)

    async def _repo(self) -> str:
        """Nova's repository, from its manifest (HA caches it: no file read)."""
        if self._repo_url is None:
            try:
                from homeassistant.loader import async_get_integration
                self._repo_url = (await async_get_integration(self.hass, "nova")).documentation or ""
            except Exception:
                self._repo_url = ""
        return self._repo_url

    def _path(self):
        if self._state_path is not None:
            return self._state_path
        from .. import paths
        return paths.nova_path("update_approvals_state.json")

    def installed_keys(self) -> set[str]:
        """For the repairs watcher (through the runtime). Call off the loop."""
        return installed_by_nova(self._path())

    def _read_state(self) -> dict:
        got = read_json(self._path())
        state = got.value if got.status == OK and isinstance(got.value, dict) else {}
        return {k: dict(state.get(k) or {}) for k in ("told", "waiting", "refs", "installed")}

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
            async with self._lock:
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
        # A restart repair Nova caused is kept until it is gone, at most 90 days.
        state["installed"] = {k: v for k, v in state["installed"].items()
                              if self._open(k) and now - float(v.get("at", 0)) <= KEEP}
        self._installed = state["installed"]
        # A still-offered update stays told; a gone one is forgotten 90 days on.
        state["told"] = {k: (now if k in waiting else t) for k, t in state["told"].items()
                         if k in waiting or now - t <= KEEP}
        state["refs"] = {r: v for r, v in state["refs"].items() if now - v["sent"] <= BUTTON_TTL}
        new = [r for r in self.rows if r["key"] not in state["told"]]
        if new:
            self._no_phones = False
            if await self._tell(new, state, now):
                for r in new:
                    state["told"][r["key"]] = now
            elif not self._no_phones:   # delivery failed: try again in an hour
                self._retry_after = now + RETRY_WAIT
        await self._io(self._write_state, state)
        return self.rows

    def _buttons(self, state: dict, kind: str, keys: list[str], now: float,
                 yes: tuple[str, str], no: tuple[str, str]) -> list[dict]:
        ref = secrets.token_hex(4)
        state["refs"][ref] = {"kind": kind, "keys": keys, "sent": now}
        return [{"action": f"{PREFIX}{yes[0]}_{self.token()}_{ref}", "title": yes[1]},
                {"action": f"{PREFIX}{no[0]}_{self.token()}_{ref}", "title": no[1]},
                {"action": "URI", "title": "Open Needs you", "uri": NEEDS_YOU_URI}]

    def _payload(self, new: list[dict], state: dict, now: float) -> dict:
        if len(new) == 1:
            r = new[0]
            message = f"{r['name']} {r['installed']} → {r['latest']}: {r['summary']}"
        else:
            names = ", ".join(f"{r['name']} {r['latest']}" for r in new[:SUMMARY_NAMES])
            more = f" and {len(new) - SUMMARY_NAMES} more" if len(new) > SUMMARY_NAMES else ""
            message = f"{len(new)} updates: {names}{more}."
        acts = self._buttons(state, "install", [r["key"] for r in new], now,
                             ("INSTALL", "Install now"), ("LATER", "Later"))
        return {"title": TITLE, "message": message, "data": {"actions": acts}}

    async def _push(self, payload: dict, source_key: str, log_message: str) -> bool:
        from ..delivery import PUSH_ALWAYS, DeliveryRequest
        req = DeliveryRequest(source="updates", message=payload["message"], title=TITLE,
                              push=PUSH_ALWAYS, phone_only=True,
                              dedup_key=f"updates:{source_key}", log_message=log_message)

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

    async def _tell(self, new: list[dict], state: dict, now: float) -> bool:
        payload = self._payload(new, state, now)
        digest = hashlib.sha256("|".join(sorted(r["key"] for r in new)).encode("utf-8")).hexdigest()[:12]
        return await self._push(payload, digest, f"{len(new)} update(s)")

    # ── acting ─────────────────────────────────────────────────────────
    @staticmethod
    def _is_nova(row: dict, repo: str) -> bool:
        repo = repo.lower().rstrip("/")
        url = str(row.get("release_url") or "").lower().rstrip("/")
        # A commit-tracked repository links the repository itself.
        return bool(repo) and (url == repo or url.startswith(repo + "/"))

    def _still_offered(self, row: dict) -> bool:
        st = self._state_of(row["entity_id"])
        return bool(st is not None and st.state == "on"
                    and str(st.attributes.get("latest_version") or "") == row["latest"])

    def _restart_issues(self, row: dict) -> list[str]:
        """The store's open restart repairs for this repository."""
        uid = row.get("unique_id")
        if not uid:
            return []
        prefix = f"restart_required_{uid}_"
        return [f"{i.domain}|{i.issue_id}" for i in list(self._reg().issues.values())
                if i.domain in PLATFORMS and i.issue_id.startswith(prefix)
                and getattr(i, "active", True)]

    def _restart_issue(self, row: dict, before: list[str]) -> Optional[str]:
        """The restart repair this install made: a new one first, else one
        naming the version (live: restart_required_{id}_tags/v{version}).
        An older repair from a hand install is left to the repairs watcher."""
        found = self._restart_issues(row)
        new = [k for k in found if k not in before]
        named = [k for k in found if k.endswith(row["latest"])]
        pick = new or named
        return pick[0] if pick else None

    async def _install_one(self, row: dict, user_id: Optional[str]) -> str:
        """"installed", "running" (still going after INSTALL_WAIT: not
        cancelled, a half install is worse) or the failure's first line."""
        try:
            from homeassistant.core import Context
        except ImportError:      # tests without Home Assistant
            from types import SimpleNamespace as Context
        data = {"entity_id": row["entity_id"]}
        st = self._state_of(row["entity_id"])
        if st is not None and int(st.attributes.get("supported_features") or 0) & _SPECIFIC_VERSION:
            data["version"] = row["latest"]      # the version shown, never a newer one
        task = asyncio.ensure_future(self._svc().async_call(
            "update", "install", data, blocking=True, context=Context(user_id=user_id)))
        # A slow install that fails after Nova stopped waiting: its error is
        # in Home Assistant's own log, not left unread here.
        task.add_done_callback(lambda t: t.cancelled() or t.exception())
        try:
            await asyncio.wait_for(asyncio.shield(task), INSTALL_WAIT)
        except asyncio.TimeoutError:
            return "running"
        except Exception as exc:
            from ..safe_errors import safe_error_message
            line = safe_error_message(exc, where="update approvals install", log=True,
                                      keep_ha_text=True)
            return (line.splitlines() or [""])[0][:150]
        return "installed" if not self._still_offered(row) else "not installed"

    async def _install(self, keys: list[str], user_id: Optional[str], state: dict, now: float) -> dict:
        done: dict = {"installed": [], "failed": [], "running": [], "changed": []}
        rows = []
        for key in keys:
            row = state["waiting"].get(key)
            if row is None:
                done["changed"].append(key.split("|")[0])
                continue
            rows.append(row)
        # Nova's own last: its files change on disk as it installs.
        repo = await self._repo()
        rows.sort(key=lambda r: self._is_nova(r, repo))
        for row in rows:
            # Each install can take a while: the store may offer a newer
            # version by the time this one's turn comes.
            if not self._still_offered(row):
                done["changed"].append(row["name"])
                state["waiting"].pop(row["key"], None)
                continue
            before = self._restart_issues(row)
            result = await self._install_one(row, user_id)
            if result == "running":
                done["running"].append(row["name"])
            elif result == "installed":
                done["installed"].append(row["name"])
                state["waiting"].pop(row["key"], None)
                issue = self._restart_issue(row, before)
                if issue:
                    state["installed"][issue] = {"name": row["name"], "at": now}
                    # Saved at once: the repairs watcher may look before the batch ends.
                    await self._io(self._write_state, state)
            else:
                done["failed"].append(f"{row['name']} ({result})")
        self.rows = list(state["waiting"].values())
        self._installed = state["installed"]
        self._note(f"{len(done['installed'])} update(s) installed, {len(done['failed'])} failed")
        return done

    def _open(self, key: str) -> bool:
        domain, _, issue_id = key.partition("|")
        issue = self._reg().async_get_issue(domain, issue_id)
        return bool(issue is not None and getattr(issue, "active", True))

    def pending_restart(self) -> list[str]:
        """Names of the updates Nova installed that wait for a restart."""
        return [v["name"] for k, v in self._installed.items() if self._open(k)]

    async def _ask_restart(self, state: dict, now: float) -> None:
        names = self.pending_restart()
        if not names:
            return
        acts = self._buttons(state, "restart", [], now, ("RESTART", "Restart now"), ("WAIT", "Later"))
        await self._push({"title": TITLE, "data": {"actions": acts},
                          "message": f"Restart Home Assistant to finish {', '.join(names)}?"},
                         f"restart:{int(now)}", "Restart needed after updates")

    async def _load_installed(self) -> None:
        async with self._lock:
            state = await self._io(self._read_state)
            self._installed = state["installed"]
            if not self.rows and self._enabled:   # before the first run: the saved list
                self.rows = [r for r in state["waiting"].values() if self._still_offered(r)]

    async def panel(self) -> dict:
        """What Needs you shows: waiting updates and a waiting restart."""
        await self._load_installed()
        return {"updates": list(self.rows), "restart": self.pending_restart()}

    async def restart(self, user_id: Optional[str], announce=None) -> str:
        """Restart Home Assistant as this administrator, only while an
        install Nova ran waits for it. Home Assistant checks the
        configuration first and refuses when it is broken."""
        if not await self._admin(user_id):
            return "refused"
        await self._load_installed()
        if not self.pending_restart():
            return "stale"
        try:
            from homeassistant.core import Context
        except ImportError:      # tests without Home Assistant
            from types import SimpleNamespace as Context
        if announce is not None:
            await announce()
        try:
            await self._svc().async_call("homeassistant", "restart", {}, blocking=True,
                                         context=Context(user_id=user_id))
        except Exception as exc:
            from ..safe_errors import safe_error_message
            line = safe_error_message(exc, where="update approvals restart", log=True,
                                      keep_ha_text=True)
            return "failed: " + (line.splitlines() or [""])[0][:150]
        return "restarting"

    @staticmethod
    def _install_text(done: dict) -> str:
        parts = []
        for key, label in (("installed", "Installed"), ("failed", "Failed"),
                           ("running", "Still installing, see Needs you"),
                           ("changed", "Changed, see Needs you")):
            if done[key]:
                parts.append(f"{label}: {', '.join(done[key])}.")
        return " ".join(parts) or STALE

    async def install(self, keys: list[str], user_id: Optional[str], now: float) -> dict:
        """Install these waiting updates as this administrator."""
        if not await self._admin(user_id):
            return {"refused": True}
        async with self._lock:
            state = await self._io(self._read_state)
            done = await self._install(keys, user_id, state, now)
            if done["installed"]:
                await self._ask_restart(state, now)
            await self._io(self._write_state, state)
        return done

    async def handle_action(self, action: Any, user_id: Optional[str], now: float) -> bool:
        if not isinstance(action, str) or not action.startswith(PREFIX):
            return False
        kind, _, rest = action[len(PREFIX):].partition("_")
        token, _, ref = rest.partition("_")
        if kind not in ("INSTALL", "LATER", "RESTART", "WAIT") or token != self.token():
            return False
        if not await self._admin(user_id):
            return False
        say = (lambda text: self._send({"title": TITLE, "message": text}))
        async with self._lock:
            state = await self._io(self._read_state)
            self._installed = state["installed"]
            sent = state["refs"].pop(ref, None)
            done = None
            wanted = "restart" if kind in ("RESTART", "WAIT") else "install"
            if (not sent or now - float(sent.get("sent", 0)) > BUTTON_TTL
                    or sent.get("kind") != wanted):
                text = STALE
            elif kind == "LATER":
                text = "Left in Needs you."
            elif kind == "WAIT":
                text = "The restart waits in Needs you."
            elif kind == "INSTALL":
                done = await self._install(list(sent.get("keys") or []), user_id, state, now)
                text = self._install_text(done)
            else:
                text = None
            await self._io(self._write_state, state)
            if text is not None:
                await say(text)
            if done and done["installed"]:
                await self._ask_restart(state, now)
                await self._io(self._write_state, state)
        if text is None:     # Restart now: the reply goes before Home Assistant stops
            # Home Assistant checks its configuration and may still refuse.
            outcome = await self.restart(
                user_id, announce=lambda: say("Restarting Home Assistant if its configuration check passes."))
            if outcome == "stale":
                await say(NO_RESTART)
            elif outcome.startswith("failed: "):
                await say(f"Home Assistant did not restart: {outcome[len('failed: '):]}")
        return True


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
    """Phone taps and update entity changes, from setup on. Returns the
    unsubscribe. ``runtime_of`` is for tests."""
    import time
    try:
        from homeassistant.core import callback
    except ImportError:          # tests without Home Assistant
        def callback(fn):
            return fn
    runtime_of = runtime_of or _runtime

    @callback
    def _on_action(event) -> None:
        action = event.data.get("action")
        if not isinstance(action, str) or not action.startswith(PREFIX):
            return
        watch = ensure_watch(hass, runtime_of(hass))
        if watch is not None:
            user_id = getattr(getattr(event, "context", None), "user_id", None)
            hass.async_create_task(watch.handle_action(action, user_id, time.time()))

    @callback
    def _on_change(event) -> None:
        if not str(event.data.get("entity_id", "")).startswith("update."):
            return
        watch = ensure_watch(hass, runtime_of(hass))
        if watch is not None:
            watch.note_change(time.time())

    unsubs = [hass.bus.async_listen("mobile_app_notification_action", _on_action),
              hass.bus.async_listen("state_changed", _on_change)]

    def _unsub() -> None:
        for unsub in unsubs:
            unsub()
    return _unsub


async def scheduled_run(hass, runtime, settings: dict, now: float) -> Optional[list]:
    watch = ensure_watch(hass, runtime)
    if watch is None:
        return None
    return await watch.run_once(settings, now)
