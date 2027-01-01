"""Nothing Nova learns, logs or caches is kept past KEEP_DAYS (90 days).

Run once a day by the nightly purge. Each rule below deletes the rows of one
table that are older than the limit. What the user chose stays until they
remove it: facts they stated or confirmed, confirmed relations, repeating
reminders, open goals and follow-ups, pending, approved and installed
suggestions, suggestions they dismissed (and ones the review turned down,
which count the same), so Nova never offers them again, and convenience
patterns they stopped or switched on. Copies of chat turns in the memory
search table go after CHAT_DAYS, like the chats themselves.

A database file or table that does not exist yet is skipped.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import time
from datetime import datetime

from . import paths
from .persistence import sqlite as _store

_LOGGER = logging.getLogger(__name__)

KEEP_DAYS = 90
CHAT_DAYS = 30

# (database file, table, WHERE clause). :cut is the cut-off as epoch seconds,
# :day the cut-off date as YYYY-MM-DD for columns that hold ISO text (only
# the date part is compared, so "T" or " " between date and time is fine).
# :chat_day is the same for CHAT_DAYS. One rule failing (an old file missing
# a column, say) never undoes the others: each is saved on its own.
_RULES = (
    ("conversations.db", "spoken_history", "timestamp < :cut"),
    ("conversations.db", "action_log", "ts_updated < :cut"),
    ("knowledge.db", "facts", "status = 'pending' AND updated_at < :cut"),
    ("knowledge.db", "relations",
     "(deleted_at IS NOT NULL AND deleted_at < :cut)"
     " OR (deleted_at IS NULL AND status = 'pending' AND updated_at < :cut)"),
    ("patterns.db", "suggestions",
     "status IN ('superseded', 'retired', 'already_automated')"
     " AND substr(created, 1, 10) < :day"),
    ("patterns.db", "person_patterns",
     "(forgotten_at IS NULL AND (last_seen IS NULL OR substr(last_seen, 1, 10) < :day))"
     " OR substr(forgotten_at, 1, 10) < :day"),
    ("patterns.db", "automation_trials",
     "MAX(installed_at, COALESCE(last_run, 0), COALESCE(manual_outcome_ts, 0)) < :cut"),
    ("patterns.db", "followups", "status != 'pending' AND substr(due_ts, 1, 10) < :day"),
    ("patterns.db", "goals", "status != 'active' AND substr(updated_ts, 1, 10) < :day"),
    ("patterns.db", "cognition_model", "COALESCE(updated, 0) < :cut"),
    ("decisions.db", "decision_records", "ts < :cut"),
    ("decisions.db", "convenience_patterns", "stopped = 0 AND updated_ts < :cut"),
    ("provider_activity.db", "provider_activity_daily", "day < :day"),
    ("reminders.db", "reminders", "repeat IS NULL AND substr(trigger_at, 1, 10) < :day"),
    ("reminders.db", "timed_actions", "status != 'waiting' AND due < :cut"),
    ("nova.db", "memory_fts", "substr(timestamp, 1, 10) < :chat_day"),
)


def _db_path(name: str) -> str:
    # nova.db (memory and document search) sits in the config folder itself.
    return paths.nova_db() if name == "nova.db" else paths.nova_path(name)


def cutoff(now: float | None = None) -> float:
    """The oldest moment kept, as epoch seconds."""
    return (now if now is not None else time.time()) - KEEP_DAYS * 86400


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                        (table,)).fetchone() is not None


def purge_stores(now: float | None = None) -> int:
    """Delete everything past KEEP_DAYS from every store in _RULES. Blocking:
    run it in the executor. Returns how many rows went."""
    cut = cutoff(now)
    day = limit_date(now)
    by_db: dict[str, list[tuple[str, str]]] = {}
    for name, table, where in _RULES:
        by_db.setdefault(name, []).append((table, where))
    removed = 0
    for name, rules in by_db.items():
        path = _db_path(name)
        if not os.path.exists(path):
            continue
        try:
            conn = _store.connect(path, mkdir=False)
        except Exception as exc:
            _LOGGER.warning("Nova retention: cannot open %s: %s", name, exc)
            continue
        params = {"cut": cut, "day": day, "chat_day": limit_date(now, CHAT_DAYS)}
        try:
            gone = 0
            for table, where in rules:
                try:
                    if not _table_exists(conn, table):
                        continue
                    gone += conn.execute(f"DELETE FROM {table} WHERE {where}",
                                         params).rowcount or 0
                    conn.commit()
                except Exception as exc:
                    conn.rollback()
                    _LOGGER.warning("Nova retention: purge of %s in %s failed: %s",
                                    table, name, exc)
            if gone:
                _store.compact(conn)
            removed += gone
        except Exception as exc:
            _LOGGER.warning("Nova retention: purge of %s failed: %s", name, exc)
        finally:
            conn.close()
    return removed


def older_than_limit(ts: float, now: float | None = None) -> bool:
    """True for a moment (epoch seconds) past KEEP_DAYS."""
    try:
        return float(ts) < cutoff(now)
    except (TypeError, ValueError):
        return False


def limit_date(now: float | None = None, days: int = KEEP_DAYS) -> str:
    """The cut-off ``days`` back as an ISO date, for stores keyed by date text."""
    moment = (now if now is not None else time.time()) - days * 86400
    return datetime.fromtimestamp(moment).strftime("%Y-%m-%d")


__all__ = ["KEEP_DAYS", "cutoff", "limit_date", "older_than_limit", "purge_stores"]
