"""What the security watch has seen before, in nova/security.db: the salt,
account and token ids, devices, finding state and which sources have had
their quiet first run. Synchronous: callers use the executor. Never holds a
secret, an IP address or a raw MAC."""
from __future__ import annotations

import secrets
import sqlite3
from pathlib import Path
from typing import Iterable, Optional

from ..persistence import sqlite as _store

DAY = 86400.0


def default_path() -> Path:
    from .. import paths
    return Path(paths.nova_path("security.db"))


class Inventory:
    def __init__(self, path: Optional[Path] = None) -> None:
        self._path = Path(path) if path else default_path()

    def _connect(self) -> sqlite3.Connection:
        conn = _store.connect(self._path)
        _store.ensure(conn, "security")
        conn.commit()
        return conn

    def _run(self, sql: str, args: tuple = ()) -> list:
        conn = self._connect()
        try:
            rows = conn.execute(sql, args).fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()

    def _many(self, sql: str, rows: Iterable[tuple]) -> None:
        conn = self._connect()
        try:
            conn.executemany(sql, list(rows))
            conn.commit()
        finally:
            conn.close()

    # ── salt ────────────────────────────────────────────────────────────
    def salt(self) -> str:
        found = self._run("SELECT value FROM security_meta WHERE key='salt'")
        if found:
            return found[0]["value"]
        value = secrets.token_hex(32)
        self._run("INSERT OR IGNORE INTO security_meta (key, value) VALUES ('salt', ?)",
                  (value,))
        return self._run("SELECT value FROM security_meta WHERE key='salt'")[0]["value"]

    # ── first runs ──────────────────────────────────────────────────────
    def is_bootstrapped(self, source: str) -> bool:
        return bool(self._run("SELECT 1 FROM security_sources WHERE source=?", (source,)))

    def mark_bootstrapped(self, source: str, now: float = 0.0) -> None:
        self._run("INSERT OR IGNORE INTO security_sources (source, bootstrapped) "
                  "VALUES (?, ?)", (source, now))

    def bootstrapped_at(self, source: str) -> Optional[float]:
        found = self._run("SELECT bootstrapped FROM security_sources WHERE source=?", (source,))
        return float(found[0]["bootstrapped"]) if found else None

    # ── remembered values (the public IP key, the UPnP mapping count) ───
    def get_meta(self, key: str) -> Optional[str]:
        found = self._run("SELECT value FROM security_meta WHERE key=?", (key,))
        return found[0]["value"] if found else None

    def set_meta(self, key: str, value: str) -> None:
        self._run("INSERT INTO security_meta (key, value) VALUES (?, ?) "
                  "ON CONFLICT (key) DO UPDATE SET value=excluded.value", (key, str(value)))

    # ── account and token ids ───────────────────────────────────────────
    def known_ids(self, kind: str) -> set:
        return {r["id"] for r in self._run(
            "SELECT id FROM security_ids WHERE kind=?", (kind,))}

    def record_ids(self, kind: str, ids: Iterable[str], now: float) -> None:
        self._many("INSERT OR IGNORE INTO security_ids (kind, id, first_seen) "
                   "VALUES (?, ?, ?)", ((kind, str(i), now) for i in ids))

    # ── devices ─────────────────────────────────────────────────────────
    def upsert_devices(self, source: str, rows: Iterable[dict], now: float) -> None:
        self._many(
            "INSERT INTO security_devices (source, key, name, maker, first_seen, last_seen) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (source, key) DO UPDATE SET "
            "name=excluded.name, maker=COALESCE(excluded.maker, maker), "
            "last_seen=excluded.last_seen",
            ((source, r["key"], r.get("name"), r.get("maker"), now, now) for r in rows))

    def devices(self, source: str) -> list:
        return [dict(r) for r in self._run(
            "SELECT * FROM security_devices WHERE source=? ORDER BY first_seen",
            (source,))]

    def trust(self, key: str) -> bool:
        conn = self._connect()
        try:
            # Only a network device can be trusted: the buttons and the
            # panel offer it for nothing else.
            cur = conn.execute("UPDATE security_devices SET trusted=1 "
                               "WHERE key=? AND source='router'", (key,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def is_trusted(self, key: str) -> bool:
        return bool(self._run(
            "SELECT 1 FROM security_devices WHERE key=? AND trusted=1", (key,)))

    def prune_devices(self, source: str, now: float, days: int = 30) -> int:
        conn = self._connect()
        try:
            cur = conn.execute(
                "DELETE FROM security_devices WHERE source=? AND trusted=0 "
                "AND last_seen < ?", (source, now - days * DAY))
            conn.commit()
            return cur.rowcount
        finally:
            conn.close()

    # ── findings ────────────────────────────────────────────────────────
    def finding_state(self) -> dict:
        return {r["fid"]: dict(r) for r in self._run("SELECT * FROM security_findings")}

    def mark_alerted(self, fids: Iterable[str], now: float) -> None:
        self._many(
            "INSERT INTO security_findings (fid, first_seen, last_alerted) "
            "VALUES (?, ?, ?) ON CONFLICT (fid) DO UPDATE SET "
            "last_alerted=excluded.last_alerted, resolved=NULL",
            ((f, now, now) for f in fids))

    def mark_resolved(self, fids: Iterable[str], now: float) -> None:
        self._many("UPDATE security_findings SET resolved=? WHERE fid=? AND resolved IS NULL",
                   ((now, f) for f in fids))

    def rename_check(self, old: str, new: str) -> None:
        """Carry a renamed check's stored state to its new id. A row the new
        id already has is kept."""
        self._run("UPDATE OR IGNORE security_findings SET fid = ? || substr(fid, ?) "
                  "WHERE fid LIKE ?", (new, len(old) + 1, old + ":%"))
        self._run("DELETE FROM security_findings WHERE fid LIKE ?", (old + ":%",))

    def snooze(self, fid: str, until: float, fingerprint: str = "") -> None:
        """Snooze a finding until a time. fingerprint: what a snooze for
        good covers, a hash with no names in it."""
        self._run(
            "INSERT INTO security_findings (fid, snoozed_until, snoozed_print) VALUES (?, ?, ?) "
            "ON CONFLICT (fid) DO UPDATE SET snoozed_until=excluded.snoozed_until, "
            "snoozed_print=excluded.snoozed_print",
            (fid, until, fingerprint or None))
