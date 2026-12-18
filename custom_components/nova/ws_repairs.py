"""The repairs watcher's panel commands (9.13.0). Administrators only, as
Home Assistant's own Repairs page.

nova/repairs_list      the current repairs, explained, with their buttons
nova/repairs_approve   run one allow-listed fix option
nova/repairs_ignore    ignore one repair that has no fix
"""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .safe_errors import safe_error_message

_LOGGER = logging.getLogger(f"{__package__}.websocket")

_ID = vol.All(str, vol.Length(min=1, max=255))
_SHORT = vol.All(str, vol.Length(min=1, max=64))


def _watch(hass):
    from .repairs.watch import ensure_watch, _runtime
    return ensure_watch(hass, _runtime(hass))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "nova/repairs_list",
})
@websocket_api.async_response
async def ws_repairs_list(hass: HomeAssistant, connection: websocket_api.ActiveConnection,
                          msg: dict[str, Any]) -> None:
    try:
        watch = _watch(hass)
        connection.send_result(msg["id"], {"repairs": list(getattr(watch, "rows", []) or [])})
    except Exception as exc:
        _LOGGER.exception("repairs_list failed: %s", exc)
        connection.send_error(msg["id"], "repairs_list_failed", safe_error_message(exc))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "nova/repairs_approve",
    vol.Required("domain"): _SHORT,
    vol.Required("issue_id"): _ID,
    vol.Required("option"): _SHORT,
    vol.Required("hash"): _SHORT,
})
@websocket_api.async_response
async def ws_repairs_approve(hass: HomeAssistant, connection: websocket_api.ActiveConnection,
                             msg: dict[str, Any]) -> None:
    try:
        outcome = await _watch(hass).approve(msg["domain"], msg["issue_id"], msg["option"],
                                             connection.user.id, msg["hash"])
        connection.send_result(msg["id"], {"outcome": outcome})
    except Exception as exc:
        _LOGGER.exception("repairs_approve failed: %s", exc)
        connection.send_error(msg["id"], "repairs_approve_failed", safe_error_message(exc))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "nova/repairs_ignore",
    vol.Required("domain"): _SHORT,
    vol.Required("issue_id"): _ID,
    vol.Required("hash"): _SHORT,
})
@websocket_api.async_response
async def ws_repairs_ignore(hass: HomeAssistant, connection: websocket_api.ActiveConnection,
                            msg: dict[str, Any]) -> None:
    try:
        outcome = await _watch(hass).ignore(msg["domain"], msg["issue_id"],
                                            connection.user.id, msg["hash"])
        connection.send_result(msg["id"], {"outcome": outcome})
    except Exception as exc:
        _LOGGER.exception("repairs_ignore failed: %s", exc)
        connection.send_error(msg["id"], "repairs_ignore_failed", safe_error_message(exc))
