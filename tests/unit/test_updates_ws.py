"""What update approvals' panel command does (ws_updates.py).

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
        self.rows = [{"entity_id": "update.demo_lights", "latest": "1.1.0"}]

    async def panel(self):
        return {"updates": self.rows}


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
    sys.modules.pop("jc.ws_updates", None)
    mod = load("ws_updates")
    watch = _Watch()
    monkeypatch.setattr(mod, "_watch", lambda hass: watch)
    mod._fake = watch
    yield mod
    sys.modules.pop("jc.ws_updates", None)


async def test_non_admin_gets_an_error(ws):
    conn = _Conn(admin=False)
    await ws.ws_updates_list(None, conn, {"id": 1})
    assert conn.errors == [(1, "unauthorized", "")] and conn.results == []


async def test_list_returns_the_waiting_updates(ws):
    conn = _Conn()
    await ws.ws_updates_list(None, conn, {"id": 2})
    assert conn.results == [(2, {"updates": [{"entity_id": "update.demo_lights", "latest": "1.1.0"}]})]


async def test_an_error_is_sent_safely(ws):
    async def boom():
        raise RuntimeError("secret token abc")
    ws._fake.panel = boom
    conn = _Conn()
    await ws.ws_updates_list(None, conn, {"id": 6})
    assert conn.errors[0][:2] == (6, "updates_list_failed")
    assert "secret" not in conn.errors[0][2]
