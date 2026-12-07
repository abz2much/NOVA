"""The security watch's panel commands (9.2.0).

nova/security_report   the watch's last report: names, details and the
                       keys the buttons need for an administrator, a fixed
                       name-free title per finding for everyone else
nova/security_trust    trust one network device (admin)
nova/security_snooze   snooze one finding for a day, always, or no longer (admin)

Nothing here changes Home Assistant: Trust and Snooze write only Nova's own
security store.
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


@websocket_api.websocket_command({
    vol.Required("type"): "nova/security_report",
})
@websocket_api.async_response
async def ws_security_report(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    try:
        from .security.watch import get_watch, report_view
        watch = get_watch(hass)
        admin = bool(connection.user and connection.user.is_admin)
        connection.send_result(msg["id"], report_view(
            getattr(watch, "last_report", None), admin))
    except Exception as exc:
        _LOGGER.exception("security_report failed: %s", exc)
        connection.send_error(msg["id"], "security_report_failed", safe_error_message(exc))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "nova/security_trust",
    vol.Required("key"): vol.All(str, vol.Length(min=1, max=64)),
})
@websocket_api.async_response
async def ws_security_trust(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    try:
        from .security.watch import trust_key
        trusted = await hass.async_add_executor_job(trust_key, hass, msg["key"])
        connection.send_result(msg["id"], {"trusted": bool(trusted)})
    except Exception as exc:
        _LOGGER.exception("security_trust failed: %s", exc)
        connection.send_error(msg["id"], "security_trust_failed", safe_error_message(exc))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): "nova/security_snooze",
    vol.Required("fid"): vol.All(str, vol.Length(min=1, max=300)),
    vol.Optional("mode", default="day"): vol.In(("day", "always", "off")),
})
@websocket_api.async_response
async def ws_security_snooze(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    try:
        from .security.watch import snooze_fid
        days = {"day": 1.0, "always": None, "off": 0}[msg["mode"]]
        await hass.async_add_executor_job(snooze_fid, hass, msg["fid"], time.time(), days)
        connection.send_result(msg["id"], {"snoozed": True})
    except ValueError:
        connection.send_error(msg["id"], "security_snooze_refused",
                              "A one-off event can only be snoozed for a day.")
    except Exception as exc:
        _LOGGER.exception("security_snooze failed: %s", exc)
        connection.send_error(msg["id"], "security_snooze_failed", safe_error_message(exc))
