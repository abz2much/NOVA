"""Update approvals' panel commands (9.15.0). Administrators only.

nova/updates_list      waiting store updates and a waiting restart
nova/updates_install   install one waiting update, as this administrator
nova/updates_restart   restart Home Assistant after Nova's installs, as this administrator
"""
from __future__ import annotations

import logging
import time
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .safe_errors import safe_error_message

_LOGGER = logging.getLogger(f"{__package__}.websocket")

_ID = vol.All(str, vol.Length(min=1, max=255))
_SHORT = vol.All(str, vol.Length(min=1, max=64))


def _watch(hass):
    from .updates.watch import ensure_watch, _runtime
    return ensure_watch(hass, _runtime(hass))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "nova/updates_list",
})
@websocket_api.async_response
async def ws_updates_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection,
                          msg: dict[str, Any]) -> None:
    try:
        connection.send_result(msg["id"], await _watch(hass).panel())
    except Exception as exc:
        _LOGGER.exception("updates_list failed: %s", exc)
        connection.send_error(msg["id"], "updates_list_failed", safe_error_message(exc))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "nova/updates_install",
    vol.Required("entity_id"): _ID,
    vol.Required("latest"): _SHORT,
})
@websocket_api.async_response
async def ws_updates_install(hass: HomeAssistant, connection: websocket_api.ActiveConnection,
                             msg: dict[str, Any]) -> None:
    try:
        watch = _watch(hass)
        done = await watch.install([f"{msg['entity_id']}|{msg['latest']}"], connection.user.id,
                                   time.time())
        outcome = next((k for k in ("installed", "failed", "running", "changed") if done.get(k)), "refused")
        connection.send_result(msg["id"], {"outcome": outcome, "restart": watch.pending_restart()})
    except Exception as exc:
        _LOGGER.exception("updates_install failed: %s", exc)
        connection.send_error(msg["id"], "updates_install_failed", safe_error_message(exc))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "nova/updates_restart",
})
@websocket_api.async_response
async def ws_updates_restart(hass: HomeAssistant, connection: websocket_api.ActiveConnection,
                             msg: dict[str, Any]) -> None:
    try:
        outcome = await _watch(hass).restart(connection.user.id)
        connection.send_result(msg["id"], {"outcome": outcome})
    except Exception as exc:
        _LOGGER.exception("updates_restart failed: %s", exc)
        connection.send_error(msg["id"], "updates_restart_failed", safe_error_message(exc))
