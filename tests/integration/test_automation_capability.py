"""Phase 5 automation capability against a real Home Assistant: a real
executor thread pool (D1). Adding a suggestion through Home Assistant's own
automations is in test_handover_reload.py."""
import sqlite3
from datetime import datetime, timedelta


def _seed_history(db: str, days: int = 12) -> None:
    conn = sqlite3.connect(db)
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS state_changes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL,
        entity_id TEXT NOT NULL, domain TEXT NOT NULL, old_state TEXT,
        new_state TEXT NOT NULL, area_id TEXT, hour INTEGER, day_of_week INTEGER,
        triggered_by TEXT DEFAULT 'system', person TEXT DEFAULT 'unknown',
        source_entity_id TEXT DEFAULT '', source_confidence REAL DEFAULT 0.0);
    CREATE TABLE IF NOT EXISTS commands (
        id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL, text TEXT NOT NULL,
        handled_by TEXT DEFAULT 'agent', entity_ids TEXT DEFAULT '[]',
        person TEXT DEFAULT 'unknown', hour INTEGER, day_of_week INTEGER);
    """)
    base = datetime.now() - timedelta(days=days + 2)
    for d in range(days):
        when = (base + timedelta(days=d)).replace(hour=18, minute=0, second=0)
        conn.execute(
            "INSERT INTO state_changes (timestamp, entity_id, domain, old_state, "
            "new_state, area_id, hour, day_of_week) VALUES (?,?,?,?,?,?,?,?)",
            (when.isoformat(), "light.porch", "light", "off", "on", "", 18,
             when.weekday()))
    conn.commit()
    conn.close()


async def test_pattern_analysis_finds_routines_on_the_real_executor(
        hass, tmp_path, monkeypatch):
    from custom_components.nova.automation import patterns
    db = str(tmp_path / "patterns.db")
    _seed_history(db)
    analyzer = patterns.PatternAnalyzer()
    analyzer._db = db
    stored = []
    monkeypatch.setattr(analyzer, "_store_suggestion",
                        lambda p: (stored.append(p), True)[1])
    monkeypatch.setattr(analyzer, "_store_person_pattern", lambda p: False)
    monkeypatch.setattr(analyzer, "_promote_to_knowledge", lambda pats: 0)
    monkeypatch.setattr(patterns, "_learned_threshold_delta", lambda: 0.0)

    found = await analyzer.analyze(hass)

    assert any(p.pattern_type == "time_routine" for p in found)
    assert stored
