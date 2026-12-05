"""The pattern learner looks back 30 days. Stored times are local ISO
strings with a "T"; the bound must be written the same way, or a row from
just past the cutoff day still counts (the window ran to 31 days)."""
import sqlite3
from datetime import datetime, timedelta

import pytest


@pytest.mark.parametrize("days_old, inside", [(29.5, True), (30.2, False), (30.9, False)])
def test_the_lookback_is_thirty_days(load, days_old, inside):
    patterns = load("automation.patterns")
    stamp = (datetime.now() - timedelta(days=days_old)).isoformat()
    with sqlite3.connect(":memory:") as conn:
        conn.execute("CREATE TABLE state_changes (timestamp TEXT)")
        conn.execute("INSERT INTO state_changes VALUES (?)", (stamp,))
        found = conn.execute(
            f"SELECT COUNT(*) FROM state_changes WHERE {patterns._LOOKBACK_SQL}").fetchone()[0]
    assert bool(found) is inside
