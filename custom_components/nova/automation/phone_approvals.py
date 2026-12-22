"""New suggestions on the phone.

A new suggestion's phone notification carries two buttons: Open, which goes
to Needs you in the panel, and Reject, which is the panel's Dismiss. Buttons
sent before 10.0.0 (Approve, Always, Undo) only say that Nova no longer
changes automations itself.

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
# REJECT is sent today; the others are on notifications from before 10.0.0.
KINDS = ("APPROVE", "ALWAYS", "REJECT", "UNDO")
TAG = "nova_suggestion_"
# Needs you in the panel (panel_register.PANEL_URL_PATH, nav.js "needs-you").
NEEDS_YOU = "/nova/needs-you"


def token_for(secret: str) -> str:
    """Eight hex characters that mark this install's buttons."""
    return hashlib.sha256(f"nova-suggest|{secret}".encode("utf-8")).hexdigest()[:8]


def _button(kind: str, title: str, token: str, sid: int) -> dict:
    return {"action": f"{PREFIX}{kind}_{token}_{sid}", "title": title}


def suggestion_buttons(token: str, sid: int) -> list[dict]:
    return [{"action": "URI", "title": "Open", "uri": NEEDS_YOU},
            _button("REJECT", "Reject", token, sid)]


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

    ``store`` reads suggestions; ``act(sid, "dismiss")`` is the panel's
    suggestion action; ``send(payload)`` pushes a notify payload to the
    administrators' phones.
    """

    def __init__(self, *, token: str, store, act: Callable[..., Awaitable[dict]],
                 send: Callable[[dict], Awaitable[Any]],
                 is_admin: Callable[[Optional[str]], Awaitable[bool]],
                 io: Optional[Callable[..., Awaitable[Any]]] = None):
        self.token = token
        self._store = store
        self._act = act
        self._send = send
        self._is_admin = is_admin
        self._io_fn = io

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
        if kind != "REJECT":
            await self._reply(sid, "Nova no longer changes automations itself. "
                                   "Open Needs you to add it.")
            return True
        row = await self._io(self._store.get, sid)
        if not row or row.get("status") != "pending":
            await self._reply(sid, "That suggestion was already handled.")
            return True
        await self._act(sid, "dismiss")
        await self._reply(sid, "Rejected. Nova won't suggest it again.")
        return True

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
    """The suggestions the handler reads and changes. Blocking:
    call through the executor."""

    def __init__(self, db_path: Optional[str] = None):
        from .suggestions import SuggestionStore
        self._suggestions = SuggestionStore(db_path)

    def get(self, sid: int) -> Optional[dict]:
        return self._suggestions.get(sid)

    def unphoned(self) -> list[dict]:
        return self._suggestions.unphoned()

    def mark_phoned(self, sids) -> None:
        self._suggestions.mark_phoned(sids)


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

    async def act(sid, action):
        return await async_suggestion_action(hass, sid, action)

    async def send(payload):
        return await send_to_admins(hass, payload)

    async def is_admin(user_id):
        return await _is_admin(hass, user_id)

    return PhoneApprovals(
        token=token_for(_entry_secret(hass)), store=DbStore(), act=act,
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
    """After a scheduled analysis pass: one message for the new
    suggestions. Nothing while switched off or in quiet hours; what
    waits goes after the next pass."""
    try:
        if not _enabled(hass) or _quiet(hass):
            return
        await build(hass).send_new()
    except Exception as exc:
        _LOGGER.warning("phone approvals: pass failed: %s", exc)
