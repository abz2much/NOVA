"""What update approvals' panel commands do (ws_updates.py).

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
        self.calls = []

    async def panel(self):
        return {"updates": self.rows, "restart": ["Demo Lights"]}

    async def install(self, keys, user_id, now):
        self.calls.append(("install", keys, user_id))
        return {"installed": ["Demo Lights"], "failed": [], "changed": []}

    async def restart(self, user_id):
        self.calls.append(("restart", user_id))
        return "restarting"

    def pending_restart(self):
        return ["Demo Lights"]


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


@pytest.mark.parametrize("name", ["ws_updates_list", "ws_updates_install", "ws_updates_restart"])
async def test_non_admin_gets_an_error(ws, name):
    conn = _Conn(admin=False)
    await getattr(ws, name)(None, conn, {"id": 1, "entity_id": "update.demo_lights", "latest": "1.1.0"})
    assert conn.errors == [(1, "unauthorized", "")] and conn.results == [] and ws._fake.calls == []


async def test_list_returns_rows_and_the_waiting_restart(ws):
    conn = _Conn()
    await ws.ws_updates_list(None, conn, {"id": 2})
    assert conn.results == [(2, {"updates": [{"entity_id": "update.demo_lights", "latest": "1.1.0"}],
                                 "restart": ["Demo Lights"]})]


async def test_install_passes_the_connections_user_and_the_version(ws):
    conn = _Conn()
    await ws.ws_updates_install(None, conn, {"id": 3, "entity_id": "update.demo_lights", "latest": "1.1.0"})
    assert ws._fake.calls == [("install", ["update.demo_lights|1.1.0"], "user-1")]
    assert conn.results == [(3, {"outcome": "installed", "restart": ["Demo Lights"]})]


async def test_install_outcome_failed_and_changed(ws):
    async def failed(keys, user_id, now):
        return {"installed": [], "failed": ["Demo Lights"], "changed": []}
    async def changed(keys, user_id, now):
        return {"installed": [], "failed": [], "changed": ["Demo Lights"]}
    async def running(keys, user_id, now):
        return {"installed": [], "failed": [], "running": ["Demo Lights"], "changed": []}
    for fn, outcome in ((failed, "failed"), (changed, "changed"), (running, "running")):
        ws._fake.install = fn
        conn = _Conn()
        await ws.ws_updates_install(None, conn, {"id": 4, "entity_id": "update.demo_lights", "latest": "1.1.0"})
        assert conn.results[0][1]["outcome"] == outcome


async def test_restart_passes_the_connections_user(ws):
    conn = _Conn()
    await ws.ws_updates_restart(None, conn, {"id": 5})
    assert ws._fake.calls == [("restart", "user-1")]
    assert conn.results == [(5, {"outcome": "restarting"})]


async def test_an_error_is_sent_safely(ws):
    async def boom(user_id):
        raise RuntimeError("secret token abc")
    ws._fake.restart = boom
    conn = _Conn()
    await ws.ws_updates_restart(None, conn, {"id": 6})
    assert conn.errors[0][:2] == (6, "updates_restart_failed")
    assert "secret" not in conn.errors[0][2]
