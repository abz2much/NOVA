"""Device actions at a set time: "turn off the lamp in 10 minutes", "turn on
the heater for an hour".

What is saved is the exact device, action and time, so no AI runs when it is
due. Every check an instant command gets is made when it is asked and again
when it is due, as the person who asked. An action with an end is put back
afterwards, unless the device is no longer as Nova left it.

One timer waits for the next due row. Rows are in nova/reminders.db with UTC
times, so they survive a restart and a clock change. An action that could not
be done is always told to the person; one that worked is only logged.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from . import asked_by, paths
from .exposure import assistant_view
from .persistence import sqlite as _store
from .timed_phrases import When

_LOGGER = logging.getLogger(__name__)

MAX_WAITING = 50
GRACE = 120.0                  # this late still counts as on time
LATE_LIMIT = 24 * 3600.0       # a late switch off or put back is still done
UNAVAILABLE_WAIT = 300.0
UNAVAILABLE_RETRY = 30.0

_SERVICES = {"light": ("turn_on", "turn_off"), "switch": ("turn_on", "turn_off"),
             "fan": ("turn_on", "turn_off"), "climate": ("set_temperature",)}
# A switch named like one of these may be a relay that opens or guards
# something. Whole words, so "outdoor" and "clock" are fine.
_GUARDED_RE = re.compile(
    r"\b(?:doors?|gates?|garage|locks?|alarms?|sirens?|security|cameras?|openers?)\b")

# The running watcher: hass, the timer's cancel, a counter of schedule calls,
# and for a device not responding, (first tried, next try) by row id.
_STATE: dict = {}


@dataclass(frozen=True)
class Action:
    entity_id: str
    name: str
    service: str                            # turn_on, turn_off or set_temperature
    data: dict = field(default_factory=dict)


@dataclass
class Saved:
    """What add() did. error: "", "refused", "denied", "full", "db" or
    "failed"; nothing is waiting when it is set."""
    error: str = ""
    due: Optional[datetime] = None          # None: done now
    end: Optional[datetime] = None
    replaced: Optional[datetime] = None
    done: list = field(default_factory=list)      # actions saved, or sent when now
    skipped: list = field(default_factory=list)   # already so, nothing to put back
    failed: list = field(default_factory=list)
    refusal: str = ""                       # names what the person may not control


class _Full(Exception):
    pass


# ── words ────────────────────────────────────────────────────────────────────

def describe(action: Action, name: str = "") -> str:
    """ "turn off Lamp", "set Hall to 20°"."""
    name = name or action.name
    if action.service == "set_temperature":
        return f"set {name} to {action.data.get('temperature'):g}°"
    if "brightness_pct" in action.data:
        return f"set {name} to {action.data['brightness_pct']}%"
    if "brightness" in action.data:
        return f"put {name} back to its earlier brightness"
    verb = action.service.replace("_", " ")
    return verb.replace(" ", " it ") if name == "it" else f"{verb} {name}"


def clock_text(moment: datetime, now: datetime, *, bare_today: bool = False) -> str:
    """ "19:10 today", "07:00 tomorrow", "07:00 on Monday"."""
    days = (moment.date() - now.date()).days
    day = {0: "" if bare_today else " today", 1: " tomorrow", -1: " yesterday"}.get(
        days, f" on {moment:%A}")
    return f"{moment:%H:%M}{day}"


NO_TIME = {
    "vague": ("I need a set time for that{addr}, such as \"in 10 minutes\" or \"at 7pm\". "
              "I haven't changed anything."),
    "am_pm": "Is that in the morning or the evening{addr}? I haven't set anything.",
    "too_far": "I can only set things up to 7 days ahead{addr}. I haven't changed anything.",
}
ERRORS = {
    "refused": ("I can't do that one on a timer{addr}. I only time lights, plugs, fans and "
                "heating. I haven't changed anything."),
    "full": (f"I can only keep {MAX_WAITING} timed actions waiting{{addr}}, so I haven't "
             "added this."),
    "db": "I couldn't save that{addr}, so I haven't changed anything.",
    "failed": "I tried to {what}{addr}, but it didn't work.",
    "denied": "",
}


def reply(saved: Saved, actions: list[Action], addr: str, room: str = "") -> str:
    """What add() did, in words. actions: all that were asked for, the same
    action on each. room: where they are, when a room was named."""
    first, now = actions[0], local(_now())
    if len(actions) == 1:
        thing = first.name
    else:
        # What was done, not what was asked: some may be skipped or refused.
        count, kind = len(saved.done or actions), first.entity_id.split(".")[0]
        thing = f"{count} {kind}{'' if count == 1 else 's'}{f' in {room}' if room else ''}"
    what, many = describe(first, thing), len(saved.done) > 1
    them = "them" if many else "it"
    if saved.error:
        text = ERRORS[saved.error].format(addr=addr, what=what)
    elif not saved.done:
        where = {"turn_on": "on", "turn_off": "off"}.get(
            first.service, f"at {first.data.get('temperature')}°")
        text = (f"{first.name if len(actions) == 1 else 'They'}"
                f"{' is' if len(actions) == 1 else ' are'} already {where}{addr}, "
                "so I haven't set anything.")
    else:
        back = "put {} back".format(them)
        if "temperature" not in first.data and "brightness_pct" not in first.data:
            back = f"turn {them} " + ("off" if first.service == "turn_on" else "back on")
        end = clock_text(saved.end, now) if saved.end else ""
        if saved.due is None:
            text = (f"I've {what.replace('turn', 'turned', 1)}{addr}. "
                    f"I'll {back} at {end}.")
        else:
            text = f"I'll {what} at {clock_text(saved.due, now)}{addr}"
            if end:
                text += f", and {back} at {end}"
            if saved.replaced:
                text += f", instead of {clock_text(saved.replaced, now)}"
            text += "."
    if saved.failed and saved.done:
        text += f" It didn't work for {', '.join(a.name for a in saved.failed)}."
    return f"{text} {saved.refusal}".strip()


def list_text(rows: list[dict]) -> str:
    """The waiting() rows in one line."""
    now = local(_now())
    return "; ".join(f"{describe(row['action'])} at {clock_text(row['due'], now)}"
                     for row in rows)


# ── clock and timer, replaced in tests ───────────────────────────────────────

def _now() -> float:
    return time.time()


def local(stamp: float) -> datetime:
    from homeassistant.util import dt as dt_util
    return dt_util.as_local(datetime.fromtimestamp(stamp, timezone.utc))


def _call_later(hass, delay: float, action) -> Callable[[], None]:
    from homeassistant.helpers.event import async_call_later
    return async_call_later(hass, delay, action)


def _at_started(hass, action) -> Callable[[], None]:
    from homeassistant.helpers.start import async_at_started
    return async_at_started(hass, action)


# ── store (blocking, for the executor) ───────────────────────────────────────

def _db_path() -> str:
    return paths.nova_path("reminders.db")


def _open():
    conn = _store.connect(_db_path())
    _store.ensure(conn, "timed_actions")
    conn.commit()
    return conn


def _rows(where: str, params: tuple = ()) -> list[dict]:
    with closing(_open()) as conn:
        return [dict(row) for row in conn.execute(
            f"SELECT * FROM timed_actions WHERE {where} ORDER BY due, id", params)]


def _save(new: list[dict], *, limit: bool = True) -> tuple[list[int], Optional[float]]:
    """Store rows in one go; their ids, and when the earliest one they
    replace was due. Asking again replaces the same action on the same
    device. A put back replaces only another put back."""
    with closing(_open()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        replaced = []
        for row in new:
            same = ("only_if IS NOT NULL" if row["only_if"] else "service = ?")
            params = (row["entity_id"],) + (() if row["only_if"] else (row["service"],))
            old = conn.execute(
                f"SELECT id, due FROM timed_actions WHERE status = 'waiting' "
                f"AND entity_id = ? AND {same}", params).fetchall()
            for each in old:
                conn.execute("UPDATE timed_actions SET status = 'cancelled' WHERE id = ?",
                             (each["id"],))
                replaced.append(each["due"])
        (count,) = conn.execute(
            "SELECT COUNT(*) FROM timed_actions WHERE status = 'waiting'").fetchone()
        if limit and count + len(new) > MAX_WAITING:
            raise _Full
        ids = [conn.execute(
            "INSERT INTO timed_actions (created, due, until, entity_id, name, service, "
            "data, only_if, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (_now(), row["due"], row["until"], row["entity_id"], row["name"], row["service"],
             json.dumps(row["data"]), json.dumps(row["only_if"]) if row["only_if"] else None,
             row["user_id"])).lastrowid for row in new]
    return ids, min(replaced, default=None)


def _move(row_id: int, was: str, to: str) -> bool:
    """Change a row's status if it is still ``was``. The one that succeeds
    owns the row, so nothing runs twice or after a cancel."""
    with closing(_open()) as conn, conn:
        return conn.execute("UPDATE timed_actions SET status = ? WHERE id = ? AND status = ?",
                            (to, row_id, was)).rowcount == 1


def _due(now: float) -> list[dict]:
    retry = _STATE.get("retry", {})
    return [row for row in _rows("status = 'waiting' AND due <= ?", (now,))
            if retry.get(row["id"], (0, 0))[1] <= now]


def _next_moment() -> Optional[float]:
    retry = _STATE.get("retry", {})
    return min((max(row["due"], retry.get(row["id"], (0, 0))[1])
                for row in _rows("status = 'waiting'")), default=None)


def _recover() -> None:
    """A row still running when Nova stopped goes back to waiting. Every
    action here is safe to send twice."""
    with closing(_open()) as conn, conn:
        conn.execute("UPDATE timed_actions SET status = 'waiting' WHERE status = 'running'")


# ── checks ───────────────────────────────────────────────────────────────────

def refused(hass, action: Action) -> bool:
    """Whether this action can't be timed: the wrong kind of device, one that
    may open or guard something, one not shared with Nova, or one policy
    would not run without asking."""
    domain = action.entity_id.split(".")[0]
    if action.service not in _SERVICES.get(domain, ()):
        return True
    state = assistant_view(hass).states.get(action.entity_id)
    if state is None:
        return True
    if domain == "switch":
        words = f"{action.entity_id} {state.attributes.get('friendly_name') or ''} {action.name}"
        if _GUARDED_RE.search(words.lower().replace("_", " ").replace(".", " ")):
            return True
    from . import policy
    return not policy.authorize_now(hass, policy.AuthorityRequest(
        domain, action.service, action.entity_id)).allowed


async def _barred(hass, row: dict) -> str:
    """Why a due action may not run any more, or ""."""
    if row["user_id"]:
        user = await hass.auth.async_get_user(row["user_id"])
        if (user is None or not user.is_active
                or await asked_by.not_allowed(hass, [row["entity_id"]])):
            return "your account can't control it any more"
    if assistant_view(hass).states.get(row["entity_id"]) is None:
        return "I can't find it any more"
    return "it's no longer something I can do on a timer" if refused(hass, _action(row)) else ""


def _action(row: dict) -> Action:
    data = row["data"]
    return Action(row["entity_id"], row["name"], row["service"],
                  json.loads(data) if isinstance(data, str) else data)


# ── putting back ─────────────────────────────────────────────────────────────

def _holds(state, only_if: dict) -> bool:
    """Whether the device is still as Nova left it."""
    if "state" in only_if and state.state != only_if["state"]:
        return False
    if "temperature" in only_if:
        now = state.attributes.get("temperature")
        return isinstance(now, (int, float)) and abs(now - only_if["temperature"]) < 0.5
    if "brightness_pct" in only_if:
        now = state.attributes.get("brightness")
        return isinstance(now, (int, float)) and abs(now / 2.55 - only_if["brightness_pct"]) <= 2
    return True


def _put_back(state, action: Action, earlier: list[dict]) -> Optional[dict]:
    """The row fields that undo action, or None when the device is already
    so and there is nothing to put back. earlier: put backs already waiting
    for this device. Asked again while one holds, Nova still goes back to
    what was there before the first."""
    if action.service == "set_temperature":
        only_if = {"temperature": action.data["temperature"]}
    elif action.service == "turn_off":
        only_if = {"state": "off"}
    else:
        only_if = {"state": "on", **action.data}
    for row in earlier:
        before = json.loads(row["only_if"])
        if before.keys() == only_if.keys() and _holds(state, before) and (
                "state" not in before or before["state"] == only_if["state"]):
            return {"service": row["service"], "data": json.loads(row["data"]),
                    "only_if": only_if}
    if action.service == "set_temperature":
        was = state.attributes.get("temperature")
        if not isinstance(was, (int, float)) or was == action.data["temperature"]:
            return None
        return {"service": "set_temperature", "data": {"temperature": was}, "only_if": only_if}
    level = state.attributes.get("brightness") if state.state == "on" else None
    data = {"brightness": level} if level else {}
    if action.service == "turn_off":
        if state.state != "on":
            return None
        return {"service": "turn_on", "data": data, "only_if": only_if}
    if "brightness_pct" in action.data and data:
        return {"service": "turn_on", "data": data, "only_if": only_if}
    return {"service": "turn_off", "data": {}, "only_if": only_if}


# ── acting ───────────────────────────────────────────────────────────────────

def _verify(hass, action: Action, row_id) -> None:
    from .agent import _verify_control
    domain = action.entity_id.split(".")[0]
    hass.async_create_task(_verify_control(
        hass, action.entity_id, action.service, domain, action.service,
        {"entity_id": action.entity_id, **action.data}, source="timed_action",
        action_id=row_id))


async def _act(hass, action: Action, until: Optional[float], user_id,
               limit: bool = False) -> str:
    """Send one action: "", "refused", "full", "db", "failed", or "already"
    when it had an end and nothing to put back. What puts it back is saved
    first, so a crash never leaves a heater on."""
    if refused(hass, action):
        return "refused"
    job = hass.async_add_executor_job
    undo = None
    if until is not None:
        state = hass.states.get(action.entity_id)
        try:
            earlier = await job(_rows, "status = 'waiting' AND only_if IS NOT NULL "
                                       "AND entity_id = ?", (action.entity_id,))
            back = _put_back(state, action, earlier)
            if back is None:
                return "already"
            ids, _ = await job(lambda: _save([{
                **back, "entity_id": action.entity_id, "name": action.name, "due": until,
                "until": None, "user_id": user_id}], limit=limit))
            undo = ids[0]
        except _Full:
            return "full"
        except Exception as exc:
            _LOGGER.warning("Timed action: could not save the end of it: %s", exc)
            return "db"
    from . import action_log
    domain = action.entity_id.split(".")[0]
    wanted = str(next(iter(action.data.values()), action.service))
    log_id = await job(lambda: action_log.start(
        action_log.new_request_id(), "control_device", "timed_action",
        requested_by_user_id=user_id, domain=domain, service=action.service,
        entity_id=action.entity_id, requested_state=wanted))
    try:
        await hass.services.async_call(domain, action.service,
                                       {"entity_id": action.entity_id, **action.data},
                                       blocking=True, context=asked_by.current())
    except Exception as exc:
        _LOGGER.warning("Timed action on %s failed: %s", action.entity_id, exc)
        if undo is not None:
            await job(_move, undo, "waiting", "cancelled")
        await job(lambda: action_log.set_execution(log_id, "failed",
                                                   reason_code="service_call_failed"))
        return "failed"
    await job(lambda: action_log.set_execution(log_id, "accepted"))
    _verify(hass, action, log_id)
    return ""


async def add(hass, actions: list[Action], when: When) -> Saved:
    """Save these for later, or do them now and save what puts them back."""
    if not actions or any(refused(hass, action) for action in actions):
        return Saved(error="refused")
    denied = await asked_by.not_allowed(hass, [a.entity_id for a in actions])
    saved = Saved(refusal=await asked_by.refusal(hass, [a.entity_id for a in actions])
                  if denied else "")
    actions = [a for a in actions if a.entity_id not in denied]
    if not actions:
        saved.error = "denied"
        return saved
    context = asked_by.current()
    user_id = context.user_id if context else None
    saved.due = when.start
    start = when.start.timestamp() if when.start else _now()
    until = (when.end.timestamp() if when.end else
             start + when.lasts.total_seconds() if when.lasts else None)
    saved.end = local(until) if until else None

    if when.start is None:
        results = await asyncio.gather(*(
            _act(hass, action, until, user_id, limit=True) for action in actions))
        for action, result in zip(actions, results):
            (saved.done if not result else
             saved.skipped if result == "already" else saved.failed).append(action)
        if saved.failed and not saved.done:
            saved.error = next(r for r in results if r not in ("", "already"))
    else:
        try:
            _ids, replaced = await hass.async_add_executor_job(lambda: _save([{
                "entity_id": a.entity_id, "name": a.name, "service": a.service,
                "data": a.data, "due": start, "until": until, "only_if": None,
                "user_id": user_id} for a in actions]))
        except _Full:
            saved.error = "full"
        except Exception as exc:
            _LOGGER.warning("Timed action: could not save: %s", exc)
            saved.error = "db"
        else:
            saved.done = actions
            saved.replaced = local(replaced) if replaced else None
    await _schedule()
    return saved


async def waiting(hass) -> list[dict]:
    """What is still to come, soonest first, less what the person asking may
    not control."""
    rows = await hass.async_add_executor_job(_rows, "status = 'waiting'")
    hidden = await asked_by.not_allowed(hass, {row["entity_id"] for row in rows})
    return [{"id": row["id"], "action": _action(row), "due": local(row["due"])}
            for row in rows if row["entity_id"] not in hidden]


async def cancel(hass, ids: list[int]) -> int:
    """How many were cancelled. One the person may not control stays."""
    count = 0
    for row in await waiting(hass):
        if row["id"] in ids:
            count += await hass.async_add_executor_job(
                _move, row["id"], "waiting", "cancelled")
    await _schedule()
    return count


# ── when due ─────────────────────────────────────────────────────────────────

async def _run_due(hass, row: dict) -> tuple[str, str]:
    """Run one claimed row: its new status, and what to tell the person."""
    action, now, retry = _action(row), _now(), _STATE.setdefault("retry", {})
    at = f"at {clock_text(local(row['due']), local(now), bare_today=True)}"
    late, first = now - row["due"], retry.get(row["id"], (None,))[0]
    if first is None and late > GRACE:
        worth_it = action.service == "turn_off" or row["only_if"]
        if not worth_it or late > LATE_LIMIT or (row["until"] and row["until"] <= now):
            return "missed", f"I wasn't running {at}, so I didn't {describe(action)}."
    barred = await _barred(hass, row)
    if barred:
        return "failed", f"I didn't {describe(action)} {at}: {barred}."
    state = hass.states.get(row["entity_id"])
    if state.state in ("unavailable", "unknown"):
        first = first or now
        if now - first < UNAVAILABLE_WAIT:
            retry[row["id"]] = (first, now + UNAVAILABLE_RETRY)
            return "waiting", ""
        return "failed", (f"{action.name} wasn't responding {at}, so I couldn't "
                          f"{describe(action, 'it')}.")
    if row["only_if"] and not _holds(state, json.loads(row["only_if"])):
        return "skipped", ""
    result = await _act(hass, action, row["until"], row["user_id"])
    if result in ("", "already"):
        return ("done" if not result else "skipped"), ""
    return "failed", f"I tried to {describe(action)} {at}, but it didn't work."


async def _run_group(hass, rows: list[dict]) -> list[str]:
    """One device's due rows, in order."""
    from homeassistant.core import Context
    told = []
    for row in rows:
        context = Context(user_id=row["user_id"]) if row["user_id"] else None
        try:
            with asked_by.request(context):
                status, text = await _run_due(hass, row)
        except Exception:
            _LOGGER.exception("Timed action %s failed", row["id"])
            status, text = "failed", f"I couldn't {describe(_action(row))}."
        if status != "waiting":
            _STATE.get("retry", {}).pop(row["id"], None)
        await hass.async_add_executor_job(_move, row["id"], "running", status)
        if text:
            told.append(text)
    return told


async def _run_rows(hass, rows: list[dict]) -> None:
    groups: dict[str, list] = {}
    for row in rows:
        try:
            if await hass.async_add_executor_job(_move, row["id"], "waiting", "running"):
                groups.setdefault(row["entity_id"], []).append(row)
        except Exception as exc:
            _LOGGER.warning("Timed action: could not update the store: %s", exc)
            _STATE.setdefault("retry", {})[row["id"]] = (None, _now() + UNAVAILABLE_RETRY)
    await _schedule()                 # a slow device never holds up the others
    told = [text for texts in await asyncio.gather(
        *(_run_group(hass, group) for group in groups.values())) for text in texts]
    await _schedule()
    if told:
        from . import delivery
        await delivery.async_deliver(hass, delivery.DeliveryRequest(
            source="timed_action", message=" ".join(told), category="reminder",
            requested_by_user=True))


async def _tick(_moment=None) -> None:
    hass = _STATE.get("hass")
    _STATE["cancel"] = None
    if hass is not None:
        await _run_rows(hass, await hass.async_add_executor_job(_due, _now()))


async def _schedule() -> None:
    """Set the timer for the next row. Only the latest call sets it, so a
    slower, older read never hides a row saved since."""
    hass = _STATE.get("hass")
    if hass is None:
        return
    turn = _STATE["turn"] = _STATE.get("turn", 0) + 1
    try:
        moment = await hass.async_add_executor_job(_next_moment)
    except Exception as exc:
        _LOGGER.warning("Timed actions could not be read: %s", exc)
        moment = _now() + UNAVAILABLE_RETRY
    if _STATE.get("turn") != turn or _STATE.get("hass") is None:
        return
    _stop_timer()
    if moment is not None:
        _STATE["cancel"] = _call_later(hass, max(0.0, moment - _now()), _tick)


def _stop_timer() -> None:
    cancel_timer, _STATE["cancel"] = _STATE.get("cancel"), None
    if cancel_timer:
        cancel_timer()


def async_start(hass) -> Callable[[], None]:
    """Run due actions once Home Assistant has started. Returns what stops it."""
    me = object()
    _STATE.update(owner=me, hass=None, retry={})

    async def _begin(_hass) -> None:
        if _STATE.get("owner") is not me:
            return
        _STATE["hass"] = hass
        try:
            await hass.async_add_executor_job(_recover)
        except Exception as exc:
            _LOGGER.warning("Timed actions could not be read: %s", exc)
        await _schedule()

    unsub = _at_started(hass, _begin)

    def _stop() -> None:
        unsub()
        if _STATE.get("owner") is me:
            _stop_timer()
            _STATE.update(owner=None, hass=None)
    return _stop
