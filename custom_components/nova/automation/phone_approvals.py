"""Approve suggestions from the phone (9.3.0).

A new suggestion's phone notification carries three buttons: Approve,
Always and Reject. Approve and Always install it through the panel's own
path (trials, decision record and the way-in guard all still apply); Always
also remembers that later versions of the same suggestion may install
without asking. Reject is the panel's Dismiss. After an install the
notification is replaced by one with an Undo button, good for a day.

A button's action is ``NOVA_SUGGEST_<KIND>_<token>_<id>``. The token is
this install's own, so a button sent by another install or another Nova
feature is never acted on, and only an administrator's tap counts. Every
change happens on the event loop; database reads and writes go through
``io`` (Home Assistant's executor in production).
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any, Awaitable, Callable, Optional

_LOGGER = logging.getLogger(__name__)

PREFIX = "NOVA_SUGGEST_"
KINDS = ("APPROVE", "ALWAYS", "REJECT", "UNDO")
UNDO_WINDOW_S = 24 * 3600.0
TAG = "nova_suggestion_"
# Needs you in the panel (panel_register.PANEL_URL_PATH, nav.js "needs-you").
NEEDS_YOU = "/nova/needs-you"


def token_for(secret: str) -> str:
    """Eight hex characters that mark this install's buttons."""
    return hashlib.sha256(f"nova-suggest|{secret}".encode("utf-8")).hexdigest()[:8]


def _button(kind: str, title: str, token: str, sid: int) -> dict:
    return {"action": f"{PREFIX}{kind}_{token}_{sid}", "title": title}


def suggestion_buttons(token: str, sid: int) -> list[dict]:
    return [_button("APPROVE", "Approve", token, sid),
            _button("ALWAYS", "Always", token, sid),
            _button("REJECT", "Reject", token, sid)]


def undo_buttons(token: str, sid: int) -> list[dict]:
    return [_button("UNDO", "Undo", token, sid)]


def parse(action: Any) -> Optional[tuple[str, str, int]]:
    """(kind, token, suggestion id) for one of these buttons, else None."""
    if not isinstance(action, str) or not action.startswith(PREFIX):
        return None
    kind, _, rest = action[len(PREFIX):].partition("_")
    token, _, sid = rest.partition("_")
    if kind not in KINDS or not token or not sid.isdigit():
        return None
    return kind, token, int(sid)


class PhoneApprovals:
    """Acts on one button tap at a time.

    ``store`` reads and changes suggestions (get, set_always, installed,
    undo); ``act(sid, "approve"|"dismiss")`` is the panel's suggestion
    action; ``remove(automation_id)`` takes an automation Nova made back out;
    ``send(payload)`` pushes a notify payload to the administrators' phones;
    ``swap(old_id, yaml)`` puts a newer version in place of an automation.
    """

    def __init__(self, *, token: str, store, act: Callable[..., Awaitable[dict]],
                 remove: Callable[[str], Awaitable[dict]],
                 send: Callable[[dict], Awaitable[Any]],
                 is_admin: Callable[[Optional[str]], Awaitable[bool]],
                 io: Optional[Callable[..., Awaitable[Any]]] = None,
                 now: Optional[Callable[[], float]] = None,
                 swap: Optional[Callable[[str, str], Awaitable[dict]]] = None):
        import time
        self.token = token
        self._store = store
        self._act = act
        self._remove = remove
        self._send = send
        self._is_admin = is_admin
        self._io_fn = io
        self._now = now or time.time
        self._swap = swap

    async def _io(self, fn, *args):
        if self._io_fn is None:
            return fn(*args)
        return await self._io_fn(fn, *args)

    async def _reply(self, sid: int, message: str, buttons: Optional[list] = None) -> list:
        """Push one message; returns the phones it reached."""
        data: dict = {"tag": f"{TAG}{sid}", "url": NEEDS_YOU, "clickAction": NEEDS_YOU}
        if buttons:
            data["actions"] = buttons
        try:
            return list(await self._send({"title": "Nova suggestion", "message": message,
                                          "data": data}) or [])
        except Exception as exc:
            _LOGGER.warning("phone approvals: reply not sent: %s", exc)
            return []

    async def handle_action(self, action: Any, user_id: Optional[str]) -> bool:
        """One tap. True when it was this install's button from an admin."""
        parsed = parse(action)
        if parsed is None:
            return False
        kind, token, sid = parsed
        if token != self.token:
            _LOGGER.info("phone approvals: button from another install ignored")
            return False
        if not await self._is_admin(user_id):
            _LOGGER.info("phone approvals: %s tap from a non-admin ignored", kind.lower())
            return False
        if kind == "UNDO":
            await self._undo(sid)
            return True
        row = await self._io(self._store.get, sid)
        if not row or row.get("status") != "pending":
            await self._reply(sid, "That suggestion was already handled.")
            return True
        if kind == "REJECT":
            await self._act(sid, "dismiss")
            await self._reply(sid, "Rejected. Nova won't suggest it again.")
            return True
        await self._approve(sid, always=kind == "ALWAYS")
        return True

    async def _approve(self, sid: int, *, always: bool) -> None:
        try:
            done = await self._act(sid, "approve")
        except Exception as exc:
            _LOGGER.warning("phone approvals: approve #%s failed: %s", sid, exc)
            done = {"ok": False, "reason": "something went wrong"}
        if done.get("installed"):
            if always:
                await self._io(self._store.set_always, sid)
            alias = str(done.get("alias") or "the automation")
            await self._reply(sid, f"Installed {alias}. Tap Undo within 24 hours "
                                   "to remove it.", undo_buttons(self.token, sid))
            return
        reason = done.get("reason") or done.get("error") or "nothing to install"
        if not done.get("ok"):
            # Another tap (a double tap, or a second admin) may have handled it
            # meanwhile: its own message stands, Undo included.
            row = await self._io(self._store.get, sid)
            if not row or row.get("status") != "pending":
                return
        if done.get("ok"):
            await self._reply(sid, f"Approved, but nothing was installed: {reason}.")
        else:
            await self._reply(sid, f"Couldn't install it: {reason}. "
                                   "It is still waiting in the panel.")

    async def _undo(self, sid: int) -> None:
        installed = await self._io(self._store.installed, sid)
        if not installed:
            await self._reply(sid, "There is nothing to undo.")
            return
        automation_id, installed_at = installed
        if self._now() - float(installed_at) > UNDO_WINDOW_S:
            await self._reply(sid, "Undo has expired. Remove the automation "
                                   "from the panel instead.")
            return
        previous = await self._io(self._store.previous_version, sid)
        if previous and self._swap is not None:
            # Undo of an Always update: the earlier version goes back, and
            # Always stops so the update is not made again.
            back = await self._swap(automation_id, previous)
            if not back.get("swapped"):
                await self._reply(sid, f"Couldn't undo it: {back.get('reason')}.")
                return
            await self._io(self._store.unswapped, sid, back["automation_id"], self._now())
            await self._reply(sid, "Undone: the previous version is back, and "
                                   "Always is off for this one.")
            return
        result = await self._remove(automation_id)
        if not result.get("removed"):
            await self._reply(sid, f"Couldn't remove it: {result.get('reason')}.")
            return
        await self._io(self._store.undo, sid)
        await self._reply(sid, "Undone: the automation was removed.")

    async def run_updates(self) -> None:
        """Swap in the newer version of each Always suggestion, one message
        with Undo for each (they are rare: a habit moved within its hour)."""
        if self._swap is None:
            return
        for row in await self._io(self._store.always_updates):
            sid = int(row["id"])
            installed = await self._io(self._store.installed, sid)
            if not installed:
                continue
            old_id = installed[0]
            done = await self._swap(old_id, row["always_update"])
            if not done.get("swapped"):
                _LOGGER.warning("phone approvals: Always update of #%s not made: %s",
                                sid, done.get("reason"))
                continue
            await self._io(self._store.swapped, sid, done["automation_id"],
                           row["always_update"], old_id, row.get("automation_yaml"),
                           self._now())
            alias = str(done.get("alias") or "an automation")
            await self._reply(sid, f"Nova updated {alias} to match your habit. "
                                   "Tap Undo within 24 hours to go back.",
                              undo_buttons(self.token, sid))

    async def send_new(self) -> None:
        """One message for the suggestions not yet sent: the most confident
        with buttons, and how many more wait in the panel."""
        rows = await self._io(self._store.unphoned)
        if not rows:
            return
        best = rows[0]
        sid = int(best["id"])
        message = f"New suggestion: {best.get('description')}."
        if len(rows) > 1:
            message += f" And {len(rows) - 1} more in the Nova panel."
        if not await self._reply(sid, message, suggestion_buttons(self.token, sid)):
            return          # no phone took it: try again after the next pass
        await self._io(self._store.mark_phoned, [int(r["id"]) for r in rows])


class DbStore:
    """The suggestions and trials the handler reads and changes. Blocking:
    call through the executor."""

    def __init__(self, db_path: Optional[str] = None):
        from .suggestions import SuggestionStore
        self._db = db_path
        self._suggestions = SuggestionStore(db_path)

    def get(self, sid: int) -> Optional[dict]:
        return self._suggestions.get(sid)

    def set_always(self, sid: int) -> bool:
        return self._suggestions.set_always(sid, True)

    def installed(self, sid: int) -> Optional[tuple[str, float]]:
        """(automation id, installed at) while the suggestion is installed."""
        from . import trials
        row = self._suggestions.get(sid)
        if not row or row.get("status") != "installed":
            return None
        trial = trials.for_suggestion(sid, db_path=self._db)
        if not trial:
            return None
        return str(trial["automation_id"]), float(trial["installed_at"])

    def undo(self, sid: int) -> None:
        """The automation was removed: the suggestion counts as dismissed,
        Always is forgotten and so is its trial."""
        from . import trials
        self._suggestions.set_always(sid, False)
        self._suggestions.dismiss(sid)
        trials.forget(sid, db_path=self._db)

    def unphoned(self) -> list[dict]:
        return self._suggestions.unphoned()

    def mark_phoned(self, sids) -> None:
        self._suggestions.mark_phoned(sids)

    def always_updates(self) -> list[dict]:
        from .models import loads_json
        return [dict(r, always_update=loads_json(r.get("details"), {})["always_update"])
                for r in self._suggestions.always_updates()]

    def previous_version(self, sid: int) -> Optional[str]:
        from .models import loads_json
        row = self._suggestions.get(sid)
        return loads_json(row.get("details"), {}).get("always_previous") if row else None

    def _retrial(self, sid: int, automation_id: str, installed_at: float) -> None:
        from . import trials
        trials.forget(sid, db_path=self._db)
        trials.create(sid, automation_id, installed_at=installed_at, db_path=self._db)

    def swapped(self, sid: int, new_id: str, new_yaml: str, old_id: str,
                old_yaml: Optional[str], installed_at: float) -> None:
        """An Always update went in: the suggestion now holds the newer
        version and keeps the one it replaced for Undo."""
        def change(details: dict) -> dict:
            details.pop("always_update", None)
            details["always_previous"] = old_yaml
            return details
        self._suggestions.set_yaml(sid, new_yaml)
        self._suggestions.edit_details(sid, change)
        self._retrial(sid, new_id, installed_at)

    def unswapped(self, sid: int, restored_id: str, installed_at: float) -> None:
        """Undo of an Always update: the earlier version is back, Always off."""
        previous = self.previous_version(sid)
        def change(details: dict) -> dict:
            for key in ("always_previous", "always_update", "always"):
                details.pop(key, None)
            return details
        if previous:
            self._suggestions.set_yaml(sid, previous)
        self._suggestions.edit_details(sid, change)
        self._retrial(sid, restored_id, installed_at)


# ── Wiring into Home Assistant ──────────────────────────────────────────────

SETTING = "suggestions_to_phone"


def _phones_for(hass, user_id: str) -> list[str]:
    from ..voice_confirm import phone_services_for_user
    return phone_services_for_user(hass, user_id)


async def send_to_admins(hass, payload: dict) -> list[str]:
    """Push to the phones of active, non-system administrators only."""
    sent: list[str] = []
    for user in await hass.auth.async_get_users():
        if not (user.is_admin and user.is_active and not user.system_generated):
            continue
        for service in _phones_for(hass, user.id):
            if service in sent:
                continue
            try:
                await hass.services.async_call("notify", service, dict(payload))
                sent.append(service)
            except Exception as exc:
                _LOGGER.warning("phone approvals: %s not reached: %s", service, exc)
    return sent


async def _is_admin(hass, user_id: Optional[str]) -> bool:
    if not user_id:
        return False
    try:
        user = await hass.auth.async_get_user(user_id)
    except Exception:
        return False
    return bool(user and user.is_admin and user.is_active)


def _entry_secret(hass) -> str:
    try:
        entries = hass.config_entries.async_entries("nova")
        return entries[0].entry_id if entries else ""
    except Exception:
        return ""


def build(hass) -> PhoneApprovals:
    """The handler with Home Assistant's own parts."""
    from ..ws_automation import async_suggestion_action
    from .installation import remove_automation, swap_automation

    async def act(sid, action):
        return await async_suggestion_action(hass, sid, action)

    async def send(payload):
        return await send_to_admins(hass, payload)

    async def is_admin(user_id):
        return await _is_admin(hass, user_id)

    return PhoneApprovals(
        token=token_for(_entry_secret(hass)), store=DbStore(), act=act,
        remove=lambda automation_id: remove_automation(hass, automation_id),
        swap=lambda old_id, yaml_text: swap_automation(hass, old_id, yaml_text),
        send=send, is_admin=is_admin, io=hass.async_add_executor_job)


def async_listen(hass) -> Callable:
    """Listen for button taps from setup on, so a tap right after a restart
    still counts. Returns the unsubscribe."""
    from homeassistant.core import callback

    @callback
    def _on_action(event) -> None:
        action = event.data.get("action")
        if not isinstance(action, str) or not action.startswith(PREFIX):
            return
        user_id = getattr(getattr(event, "context", None), "user_id", None)
        hass.async_create_task(build(hass).handle_action(action, user_id))
    return hass.bus.async_listen("mobile_app_notification_action", _on_action)


def _enabled(hass) -> bool:
    from .. import nova_config
    return bool(nova_config.get(SETTING, True))


def _quiet(hass) -> bool:
    from ..delivery import in_quiet_hours
    return bool(in_quiet_hours(hass))


async def async_after_analysis(hass) -> None:
    """After a scheduled analysis pass: Always updates, then one message for
    the new suggestions. Nothing while switched off or in quiet hours; what
    waits goes after the next pass."""
    try:
        if not _enabled(hass) or _quiet(hass):
            return
        handler = build(hass)
        await handler.run_updates()
        await handler.send_new()
    except Exception as exc:
        _LOGGER.warning("phone approvals: pass failed: %s", exc)
