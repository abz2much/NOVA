"""Nothing Nova learns, logs or caches is kept past 90 days, and what the user
chose (facts they stated and confirmed, confirmed relations, repeating
reminders, open goals and suggestions, installed suggestions, stopped
convenience patterns) is kept until they remove it."""
import sqlite3
import time
from datetime import datetime, timedelta

import pytest

OLD = time.time() - 91 * 86400
NEW = time.time() - 80 * 86400
OLD_DAY = (datetime.now() - timedelta(days=91)).isoformat(sep=" ")
NEW_DAY = (datetime.now() - timedelta(days=80)).isoformat(sep=" ")
CHAT_OLD = (datetime.utcnow() - timedelta(days=31)).isoformat()   # chats: 30 days
CHAT_NEW = (datetime.utcnow() - timedelta(days=20)).isoformat()


@pytest.fixture
def ret(load, tmp_path, monkeypatch):
    mod = load("retention")
    monkeypatch.setattr(mod, "_db_path", lambda name: str(tmp_path / name))
    return mod


def _db(ret, tmp_path, name, component):
    store = ret._store
    conn = sqlite3.connect(str(tmp_path / name))
    store.ensure(conn, component)
    return conn


# (database, schema component, table, rows as (sql, params, kept?))
CASES = {
    "spoken history": ("conversations.db", "spoken_history", "spoken_history", [
        ("INSERT INTO spoken_history (timestamp, text, source, speakers) VALUES (?, 'a', 'alert', '[]')", (OLD,), False),
        ("INSERT INTO spoken_history (timestamp, text, source, speakers) VALUES (?, 'b', 'alert', '[]')", (NEW,), True),
    ]),
    "action log": ("conversations.db", "action_log", "action_log", [
        ("INSERT INTO action_log (request_id, ts_created, ts_updated, action, source) VALUES ('r1', ?, ?, 'x', 'y')", (OLD, OLD), False),
        ("INSERT INTO action_log (request_id, ts_created, ts_updated, action, source) VALUES ('r2', ?, ?, 'x', 'y')", (NEW, NEW), True),
    ]),
    "facts": ("knowledge.db", "facts", "facts", [
        ("INSERT INTO facts (key, value, source, status, created_at, updated_at) VALUES ('a', 'v', 'observed', 'pending', ?, ?)", (OLD, OLD), False),
        ("INSERT INTO facts (key, value, source, status, created_at, updated_at) VALUES ('b', 'v', 'observed', 'pending', ?, ?)", (NEW, NEW), True),
        ("INSERT INTO facts (key, value, source, status, created_at, updated_at) VALUES ('c', 'v', 'stated', 'confirmed', ?, ?)", (OLD, OLD), True),
        ("INSERT INTO facts (key, value, source, status, created_at, updated_at) VALUES ('d', 'v', 'observed', 'confirmed', ?, ?)", (OLD, OLD), True),
    ]),
    "relations": ("knowledge.db", "relations", "relations", [
        ("INSERT INTO relations (subject, predicate, object, status, created_at, updated_at, deleted_at) VALUES ('a', 'p', 'o', 'confirmed', ?, ?, ?)", (OLD, OLD, OLD), False),
        ("INSERT INTO relations (subject, predicate, object, status, created_at, updated_at) VALUES ('b', 'p', 'o', 'pending', ?, ?)", (OLD, OLD), False),
        ("INSERT INTO relations (subject, predicate, object, status, created_at, updated_at) VALUES ('c', 'p', 'o', 'pending', ?, ?)", (NEW, NEW), True),
        ("INSERT INTO relations (subject, predicate, object, status, created_at, updated_at) VALUES ('d', 'p', 'o', 'confirmed', ?, ?)", (OLD, OLD), True),
    ]),
    "suggestions": ("patterns.db", "pattern_log", "suggestions", [
        ("INSERT INTO suggestions (pattern_type, description, created, status, dismissed_at) VALUES ('t', 'a', ?, 'dismissed', ?)", (OLD_DAY, OLD_DAY), True),
        ("INSERT INTO suggestions (pattern_type, description, created, status) VALUES ('t', 'r', ?, 'rejected')", (OLD_DAY,), True),
        ("INSERT INTO suggestions (pattern_type, description, created, status, dismissed_at) VALUES ('t', 'b', ?, 'dismissed', ?)", (OLD_DAY, NEW_DAY), True),
        ("INSERT INTO suggestions (pattern_type, description, created, status) VALUES ('t', 'c', ?, 'pending')", (OLD_DAY,), True),
        ("INSERT INTO suggestions (pattern_type, description, created, status) VALUES ('t', 'd', ?, 'superseded')", (OLD_DAY,), False),
        ("INSERT INTO suggestions (pattern_type, description, created, status, approved_at) VALUES ('t', 'e', ?, 'installed', ?)", (OLD_DAY, OLD_DAY), True),
    ]),
    "automation trials": ("patterns.db", "automation_trials", "automation_trials", [
        ("INSERT INTO automation_trials (suggestion_id, automation_id, installed_at, last_run) VALUES (1, 'a', ?, ?)", (OLD, OLD), False),
        ("INSERT INTO automation_trials (suggestion_id, automation_id, installed_at, last_run) VALUES (2, 'b', ?, ?)", (OLD, NEW), True),
    ]),
    "follow-ups": ("patterns.db", "followups", "followups", [
        ("INSERT INTO followups (created_ts, due_ts, instruction, status) VALUES (?, ?, 'i', 'done')", (OLD_DAY, OLD_DAY), False),
        ("INSERT INTO followups (created_ts, due_ts, instruction, status) VALUES (?, ?, 'i', 'done')", (OLD_DAY, NEW_DAY), True),
        ("INSERT INTO followups (created_ts, due_ts, instruction, status) VALUES (?, ?, 'i', 'pending')", (OLD_DAY, OLD_DAY), True),
    ]),
    "goals": ("patterns.db", "goals", "goals", [
        ("INSERT INTO goals (created_ts, updated_ts, title, outcome, status, next_check_ts) VALUES (?, ?, 't', 'o', 'done', ?)", (OLD_DAY, OLD_DAY, OLD_DAY), False),
        ("INSERT INTO goals (created_ts, updated_ts, title, outcome, status, next_check_ts) VALUES (?, ?, 't', 'o', 'failed', ?)", (OLD_DAY, NEW_DAY, NEW_DAY), True),
        ("INSERT INTO goals (created_ts, updated_ts, title, outcome, status, next_check_ts) VALUES (?, ?, 't', 'o', 'active', ?)", (OLD_DAY, OLD_DAY, OLD_DAY), True),
    ]),
    "learned device models": ("patterns.db", "cognition", "cognition_model", [
        ("INSERT INTO cognition_model (entity_id, data, updated) VALUES ('a', '{}', ?)", (OLD,), False),
        ("INSERT INTO cognition_model (entity_id, data, updated) VALUES ('b', '{}', ?)", (NEW,), True),
    ]),
    "decision records": ("decisions.db", "decision_records", "decision_records", [
        ("INSERT INTO decision_records (ts, kind) VALUES (?, 'k')", (OLD,), False),
        ("INSERT INTO decision_records (ts, kind) VALUES (?, 'k')", (NEW,), True),
    ]),
    "convenience patterns": ("decisions.db", "convenience", "convenience_patterns", [
        ("INSERT INTO convenience_patterns (pattern_key, updated_ts) VALUES ('a', ?)", (OLD,), False),
        ("INSERT INTO convenience_patterns (pattern_key, updated_ts) VALUES ('b', ?)", (NEW,), True),
        ("INSERT INTO convenience_patterns (pattern_key, stopped, updated_ts) VALUES ('c', 1, ?)", (OLD,), True),
        # Switching paths is gone (9.6.0): an old switched-on row is pruned too.
        ("INSERT INTO convenience_patterns (pattern_key, active, updated_ts) VALUES ('d', 1, ?)", (OLD,), False),
    ]),
    "AI use per day": ("provider_activity.db", "provider_activity", "provider_activity_daily", [
        ("INSERT INTO provider_activity_daily (day, provider, model, role, location, data_category) VALUES (?, 'p', 'm', 'r', 'l', 'd')", (OLD_DAY[:10],), False),
        ("INSERT INTO provider_activity_daily (day, provider, model, role, location, data_category) VALUES (?, 'p', 'm', 'r', 'l', 'd')", (NEW_DAY[:10],), True),
    ]),
    "chat copies in memory search": ("nova.db", "memory_fts", "memory_fts", [
        ("INSERT INTO memory_fts (content, metadata, timestamp) VALUES ('a', '{}', ?)", (CHAT_OLD,), False),
        ("INSERT INTO memory_fts (content, metadata, timestamp) VALUES ('b', '{}', ?)", (CHAT_NEW,), True),
    ]),
    "person routines": ("patterns.db", "person_patterns", "person_patterns", [
        ("INSERT INTO person_patterns (person, pattern_type, description, last_seen) VALUES ('p', 't', 'a', ?)", (OLD_DAY,), False),
        ("INSERT INTO person_patterns (person, pattern_type, description, last_seen) VALUES ('p', 't', 'b', ?)", (NEW_DAY,), True),
        ("INSERT INTO person_patterns (person, pattern_type, description, last_seen, forgotten_at) VALUES ('p', 't', 'c', ?, ?)", (OLD_DAY, NEW_DAY), True),
        ("INSERT INTO person_patterns (person, pattern_type, description, last_seen, forgotten_at) VALUES ('p', 't', 'd', ?, ?)", (NEW_DAY, OLD_DAY), False),
    ]),
    "reminders": ("reminders.db", "reminders", "reminders", [
        ("INSERT INTO reminders (created, label, trigger_at) VALUES (?, 'a', ?)", (OLD_DAY, OLD_DAY), False),
        ("INSERT INTO reminders (created, label, trigger_at) VALUES (?, 'b', ?)", (OLD_DAY, NEW_DAY), True),
        ("INSERT INTO reminders (created, label, trigger_at, repeat) VALUES (?, 'c', ?, 'daily')", (OLD_DAY, OLD_DAY), True),
    ]),
    "timed actions": ("reminders.db", "timed_actions", "timed_actions", [
        ("INSERT INTO timed_actions (created, due, entity_id, name, service, data, status) VALUES (?, ?, 'light.a', 'A', 'turn_on', '{}', 'done')", (OLD, OLD), False),
        ("INSERT INTO timed_actions (created, due, entity_id, name, service, data, status) VALUES (?, ?, 'light.a', 'A', 'turn_on', '{}', 'done')", (NEW, NEW), True),
        ("INSERT INTO timed_actions (created, due, entity_id, name, service, data, status) VALUES (?, ?, 'light.a', 'A', 'turn_on', '{}', 'waiting')", (OLD, OLD), True),
    ]),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_a_store_keeps_only_the_last_90_days_and_what_the_user_chose(ret, tmp_path, case):
    name, component, table, rows = CASES[case]
    conn = _db(ret, tmp_path, name, component)
    ids = []
    for sql, params, kept in rows:
        ids.append((conn.execute(sql, params).lastrowid, kept))
    conn.commit()
    conn.close()
    ret.purge_stores()
    conn = sqlite3.connect(str(tmp_path / name))
    left = {row[0] for row in conn.execute(f"SELECT rowid FROM {table}")}
    conn.close()
    assert left == {rowid for rowid, kept in ids if kept}


def test_a_store_that_does_not_exist_yet_is_skipped(ret):
    assert ret.purge_stores() == 0


@pytest.mark.parametrize("module, days", [
    ("convenience", lambda m: m.KEEP_DAYS),
    ("person_patterns", lambda m: m.STALE_AFTER_DAYS),
    ("scene_memory", lambda m: m.RETENTION_RANGE[1]),
    ("proactive_briefing", lambda m: m.MAX_AGE_DAYS),
    ("habituation", lambda m: m.MAX_AGE_DAYS),
    ("doorbell_training", lambda m: m.MAX_AGE_DAYS),
    ("reasoning_cache", lambda m: m.MAX_AGE / 86400),
    ("ws_log", lambda m: m._MAX_AGE_DAYS),
])
def test_no_store_keeps_anything_past_90_days(load, module, days):
    assert days(load(module)) <= 90


def test_one_failing_rule_does_not_undo_the_others(ret, tmp_path, monkeypatch):
    conn = _db(ret, tmp_path, "conversations.db", "spoken_history")
    conn.execute("INSERT INTO spoken_history (timestamp, text, source, speakers) "
                 "VALUES (?, 'a', 'alert', '[]')", (OLD,))
    conn.execute("CREATE TABLE action_log (id INTEGER)")   # an old file, no ts_updated
    conn.commit()
    conn.close()
    ret.purge_stores()
    conn = sqlite3.connect(str(tmp_path / "conversations.db"))
    assert conn.execute("SELECT COUNT(*) FROM spoken_history").fetchone()[0] == 0
    conn.close()
