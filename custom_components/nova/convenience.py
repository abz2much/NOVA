"""The convenience path for anticipation alerts (8.48.0, one path since 9.6.0).

Anticipation alerts ("usually has activity by now", "usually home by now",
routine starts, departure reminders, someone heading home) are convenience,
not safety. They go through Nova's normal delivery, once, and each one is
kept with what happened and why:

* The panel's Routine alerts list shows each pattern, and lets you stop one
  pattern (and restart it). Nothing stops on its own, and no category is
  ever muted.
* Two Not helpful ratings in a row on one pattern (your phone taps, the
  only ratings Nova learns from) make the panel ask whether to stop it.
* Safety and security alerts are never here: an alert about a lock, a
  cover or the alarm, the "less secure than usual" anticipation alert and
  anything critical stay out of reach of learning.

Until 9.6.0 a second path judged each alert in shadow and could be switched
on per pattern. It repeated the same delivery rules, so it always agreed,
and it was removed. Its columns (shadow, shadow_reason, active) stay in the
schema, which only ever grows, and are written empty.

Rows live in decisions.db and are pruned after KEEP_DAYS days.
"""
from __future__ import annotations

import logging
import sqlite3
import time
from dataclasses import dataclass
from typing import Optional

_LOGGER = logging.getLogger(__name__)

KINDS = ("anticipation_overdue", "anticipation_routine", "anticipation_departure",
         "anticipation_presence", "anticipation_arriving")
KEEP_DAYS = 90
QUIET_DAYS = 14   # a pattern with no alert for this long leaves the list (9.6.1)

SAID, HELD = "said", "held"
CURRENT, STOPPED = "current", "stopped"   # who decided what happened
STOPPED_REASON = "you stopped this pattern"
_NOT_HELPFUL = ("unnecessary", "wrong")


@dataclass(frozen=True)
class Verdict:
    """What happened to one alert, and why."""
    say: bool
    reason: str = ""

    @property
    def word(self) -> str:
        return SAID if self.say else HELD


def eligible(action: dict) -> bool:
    """Whether this alert belongs on the convenience path."""
    kind = str(action.get("type") or "")
    if kind not in KINDS or not action.get("pattern_key"):
        return False
    try:
        from . import habituation
        return not habituation.exempt(urgency=action.get("urgency", ""), kind=kind,
                                      entity_id=action.get("entity_id", ""))
    except Exception:
        return False


async def async_handle(hass, config: dict, action: dict, sleeping: bool, reading) -> None:
    """Deliver one convenience alert, unless you stopped its pattern, and keep it."""
    from . import core_delivery
    key = str(action["pattern_key"])
    if await hass.async_add_executor_job(stopped, key):
        actual, by = Verdict(False, STOPPED_REASON), STOPPED
    else:
        said, why = await core_delivery._emit_action(hass, config, action, sleeping,
                                                     reading=reading)
        actual, by = Verdict(said, why), CURRENT
    await hass.async_add_executor_job(lambda: record(
        key, str(action.get("type") or ""), getattr(reading, "snapshot_id", "") or "",
        action.get("decision_id"), str(action.get("message") or "")[:200], actual, by))


# ── storage (decisions.db) ──────────────────────────────────────────────────

def _connect(db_path: Optional[str] = None) -> sqlite3.Connection:
    from . import decision_record
    from .persistence import sqlite as _store
    conn = _store.connect(db_path or decision_record._default_db(), busy_timeout_ms=None)
    _store.ensure(conn, "decision_records", "convenience")
    conn.row_factory = sqlite3.Row
    return conn


def stopped(pattern_key: str, db_path: Optional[str] = None) -> bool:
    """Whether you stopped this pattern. Never raises: unreadable is False,
    so the alert is delivered as usual."""
    try:
        conn = _connect(db_path)
        try:
            row = conn.execute("SELECT stopped FROM convenience_patterns "
                               "WHERE pattern_key = ?", (pattern_key,)).fetchone()
        finally:
            conn.close()
    except Exception as exc:
        _LOGGER.debug("convenience: choice unreadable: %s", exc)
        return False
    return bool(row["stopped"]) if row else False


def record(pattern_key: str, kind: str, snapshot_id: str, decision_id, message: str,
           actual: Verdict, decided_by: str = CURRENT,
           db_path: Optional[str] = None, now: Optional[float] = None) -> None:
    """Keep one alert and what happened to it. Never raises."""
    now = now or time.time()
    try:
        conn = _connect(db_path)
        try:
            conn.execute(
                "INSERT INTO convenience_shadow (ts, pattern_key, kind, snapshot_id, "
                "decision_id, message, actual, actual_reason, shadow, shadow_reason, "
                "decided_by) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (now, pattern_key, kind, snapshot_id,
                 int(decision_id) if decision_id is not None else None, message,
                 actual.word, actual.reason, "", "", decided_by))
            conn.execute("DELETE FROM convenience_shadow WHERE ts < ?",
                         (now - KEEP_DAYS * 86400.0,))
            conn.commit()
        finally:
            conn.close()
    except Exception as exc:
        _LOGGER.debug("convenience: record failed: %s", exc)


def _patterns(conn) -> dict:
    out: dict = {}
    for r in conn.execute(
            "SELECT pattern_key, kind, MIN(ts) AS first_ts, MAX(ts) AS last_ts "
            "FROM convenience_shadow GROUP BY pattern_key"):
        out[r["pattern_key"]] = {
            "pattern_key": r["pattern_key"], "kind": r["kind"],
            "first_ts": r["first_ts"], "last_ts": r["last_ts"],
            "stopped": False, "kept_ts": None}
    for r in conn.execute("SELECT pattern_key, stopped, kept_ts FROM convenience_patterns"):
        p = out.setdefault(r["pattern_key"], {
            "pattern_key": r["pattern_key"], "kind": "", "first_ts": None, "last_ts": None})
        p.update(stopped=bool(r["stopped"]), kept_ts=r["kept_ts"])
    return out


def _last_ratings(conn, pattern_key: str, since: Optional[float]) -> list:
    """The pattern's confirmed ratings, newest first, given after `since`."""
    from . import decision_record
    sources = sorted(decision_record.CONFIRMED_SOURCES)
    rows = conn.execute(
        "SELECT d.outcome FROM convenience_shadow s JOIN decision_records d "
        "ON d.id = s.decision_id WHERE s.pattern_key = ? AND d.outcome IS NOT NULL "
        "AND d.outcome_source IN (%s) AND d.outcome_ts > ? "
        "ORDER BY d.outcome_ts DESC LIMIT 2" % ", ".join("?" * len(sources)),
        [pattern_key, *sources, float(since or 0.0)]).fetchall()
    return [r["outcome"] for r in rows]


def status(db_path: Optional[str] = None, now: Optional[float] = None) -> dict:
    """What the panel shows: each pattern with its latest message, whether
    you stopped it and whether to ask about stopping it. A pattern with no
    alert for QUIET_DAYS (a device that went, an event that ended) leaves
    the list; a stopped one stays, so it can be restarted."""
    now = now or time.time()
    conn = _connect(db_path)
    try:
        patterns = {k: p for k, p in _patterns(conn).items()
                    if p["stopped"] or (p["last_ts"] or 0) >= now - QUIET_DAYS * 86400.0}
        last_msgs = {r["pattern_key"]: r["message"] for r in conn.execute(
            "SELECT pattern_key, message FROM convenience_shadow s WHERE ts = "
            "(SELECT MAX(ts) FROM convenience_shadow WHERE pattern_key = s.pattern_key)")}
        for key, p in patterns.items():
            p["example"] = last_msgs.get(key, "")
            kept = p.pop("kept_ts", None)
            last = [] if p["stopped"] else _last_ratings(conn, key, kept)
            p["ask_stop"] = len(last) == 2 and all(o in _NOT_HELPFUL for o in last)
    finally:
        conn.close()
    return {"patterns": sorted(patterns.values(), key=lambda p: -(p["last_ts"] or 0))}


def set_choice(pattern_key: str, what: str, db_path: Optional[str] = None,
               now: Optional[float] = None) -> str:
    """Your choice for one pattern: "stop", "restart" or "keep" (answering
    the stop question with no). Returns "ok" or "unknown"."""
    now = now or time.time()
    column, value = {"stop": ("stopped", 1), "restart": ("stopped", 0),
                     "keep": ("kept_ts", now)}.get(what, (None, None))
    if column is None:
        return "unknown"
    conn = _connect(db_path)
    try:
        conn.execute(
            "INSERT INTO convenience_patterns (pattern_key, updated_ts) VALUES (?, ?) "
            "ON CONFLICT(pattern_key) DO NOTHING", (pattern_key, now))
        conn.execute(f"UPDATE convenience_patterns SET {column} = ?, updated_ts = ? "
                     "WHERE pattern_key = ?", (value, now, pattern_key))
        if what == "restart":
            # Ratings given before the restart are not asked about again.
            conn.execute("UPDATE convenience_patterns SET kept_ts = ? WHERE pattern_key = ?",
                         (now, pattern_key))
        conn.commit()
    finally:
        conn.close()
    return "ok"
