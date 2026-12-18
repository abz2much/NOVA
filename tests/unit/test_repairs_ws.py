"""What the repairs watcher's panel commands do (ws_repairs.py).

The real admin gate is pinned by test_websocket_admin_gate.py, which reads
the decorators. Here require_admin is stubbed as a working gate, so a
non-admin is refused before the handler runs, and the watch is a fake.
"""
from __future__ import annotations

import sys
import types

import pytest


class _Conn:
    def __init__(self, admin=True):
        self.user = types.SimpleNamespace(id="user-1", is_admin=admin)
        self.results, self.errors = [], []

    def send_result(self, msg_id, result=None):
        self.results.append((msg_id, result))

    def send_error(self, msg_id, code, message=""):
        self.errors.append((msg_id, code, message))


def _require_admin(fn):
    async def gated(hass, connection, msg):
        if not connection.user.is_admin:
            connection.send_error(msg["id"], "unauthorized", "")
            return None
        return await fn(hass, connection, msg)
    return gated


class _Watch:
    def __init__(self):
        self.rows = [{"issue_id": "a"}]
        self.calls = []

    async def approve(self, *args):
        self.calls.append(("approve",) + args)
        return "fixed"

    async def ignore(self, *args):
        self.calls.append(("ignore",) + args)
        return "ignored"


@pytest.fixture
def ws(load, monkeypatch):
    api = types.ModuleType("homeassistant.components.websocket_api")
    api.websocket_command = lambda schema: (lambda fn: fn)
    api.async_response = lambda fn: fn
    api.require_admin = _require_admin
    api.ActiveConnection = _Conn
    monkeypatch.setitem(sys.modules, "homeassistant.components.websocket_api", api)
    monkeypatch.setattr(sys.modules["homeassistant.components"], "websocket_api", api,
                        raising=False)
    sys.modules.pop("jc.ws_repairs", None)
    mod = load("ws_repairs")
    watch = _Watch()
    monkeypatch.setattr(mod, "_watch", lambda hass: watch)
    mod._fake = watch
    yield mod
    sys.modules.pop("jc.ws_repairs", None)


async def test_non_admin_gets_an_error_from_repairs_list(ws):
    conn = _Conn(admin=False)
    await ws.ws_repairs_list(None, conn, {"id": 1})
    assert conn.errors == [(1, "unauthorized", "")] and conn.results == []


async def test_repairs_list_returns_the_watch_rows(ws):
    conn = _Conn()
    await ws.ws_repairs_list(None, conn, {"id": 2})
    assert conn.results == [(2, {"repairs": [{"issue_id": "a"}]})]


async def test_approve_passes_through_to_the_watch(ws):
    conn = _Conn()
    await ws.ws_repairs_approve(None, conn, {"id": 3, "domain": "spook", "issue_id": "x",
                                             "option": "remove", "hash": "h"})
    assert ws._fake.calls == [("approve", "spook", "x", "remove", "user-1", "h")]
    assert conn.results == [(3, {"outcome": "fixed"})]


async def test_ignore_passes_through_to_the_watch(ws):
    conn = _Conn()
    await ws.ws_repairs_ignore(None, conn, {"id": 4, "domain": "spook", "issue_id": "x",
                                            "hash": "h"})
    assert ws._fake.calls == [("ignore", "spook", "x", "user-1", "h")]
    assert conn.results == [(4, {"outcome": "ignored"})]
