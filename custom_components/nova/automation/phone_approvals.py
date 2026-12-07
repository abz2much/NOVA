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
    ``send(payload)`` pushes a notify payload to the administrators' phones.
    """

    def __init__(self, *, token: str, store, act: Callable[..., Awaitable[dict]],
                 remove: Callable[[str], Awaitable[dict]],
                 send: Callable[[dict], Awaitable[Any]],
                 is_admin: Callable[[Optional[str]], Awaitable[bool]],
                 io: Optional[Callable[..., Awaitable[Any]]] = None,
                 now: Optional[Callable[[], float]] = None):
        import time
        self.token = token
        self._store = store
        self._act = act
        self._remove = remove
        self._send = send
        self._is_admin = is_admin
        self._io_fn = io
        self._now = now or time.time

    async def _io(self, fn, *args):
        if self._io_fn is None:
            return fn(*args)
        return await self._io_fn(fn, *args)

    async def _reply(self, sid: int, message: str, buttons: Optional[list] = None) -> None:
        data: dict = {"tag": f"{TAG}{sid}"}
        if buttons:
            data["actions"] = buttons
        try:
            await self._send({"title": "Nova suggestion", "message": message, "data": data})
        except Exception as exc:
            _LOGGER.warning("phone approvals: reply not sent: %s", exc)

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
        result = await self._remove(automation_id)
        if not result.get("removed"):
            await self._reply(sid, f"Couldn't remove it: {result.get('reason')}.")
            return
        await self._io(self._store.undo, sid)
        await self._reply(sid, "Undone: the automation was removed.")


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
