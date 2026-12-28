"""Update approvals' panel command, nova/updates_list: the waiting store
updates (9.15.0). Administrators only."""
from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .safe_errors import safe_error_message

_LOGGER = logging.getLogger(f"{__package__}.websocket")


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
