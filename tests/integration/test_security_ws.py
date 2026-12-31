"""Security watch panel commands against a real Home Assistant: Trust and
Snooze are admin only, and the report shows names only to an admin."""
import pytest

from custom_components.nova.runtime import domain_runtime
from custom_components.nova.security.inventory import Inventory
from custom_components.nova.security.models import Finding, Report
from custom_components.nova.security.watch import SecurityWatch

from .test_websocket_security import _setup_nova


@pytest.fixture
async def watch(hass, tmp_path):
    await _setup_nova(hass)
    w = SecurityWatch(hass, Inventory(tmp_path / "security.db"), collectors={})
    await hass.async_add_executor_job(
        w.inventory.upsert_devices, "router", [{"key": "k9", "name": "Kitchen tablet"}], 1.0)
    w.last_report = Report(run_at=1.0, findings=[Finding(
        "unknown_device_joined", "k9", "medium", "Unknown device Kitchen tablet joined",
        device_key="k9")], counts={"network_devices": 2})
    domain_runtime(hass).security_watch = w
    return w


@pytest.mark.parametrize("message", [
    {"type": "nova/security_trust", "key": "k9"},
    {"type": "nova/security_snooze", "fid": "unknown_device_joined:k9"},
])
async def test_ws_trust_requires_admin(hass, hass_ws_client, hass_read_only_access_token,
                                       watch, message):
    client = await hass_ws_client(hass, access_token=hass_read_only_access_token)
    await client.send_json_auto_id(message)
    resp = await client.receive_json()
    assert resp["success"] is False and resp["error"]["code"] == "unauthorized"
    assert not await hass.async_add_executor_job(watch.inventory.is_trusted, "k9")


async def test_ws_trust_and_snooze_from_admin(hass, hass_ws_client, watch):
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "nova/security_trust", "key": "k9"})
    assert (await client.receive_json())["success"] is True
    assert await hass.async_add_executor_job(watch.inventory.is_trusted, "k9")
    await client.send_json_auto_id({"type": "nova/security_snooze",
                                    "fid": "unknown_device_joined:k9"})
    assert (await client.receive_json())["success"] is True
    state = await hass.async_add_executor_job(watch.inventory.finding_state)
    assert state["unknown_device_joined:k9"]["snoozed_until"] > 1.0


async def test_ws_report_names_only_for_admin(hass, hass_ws_client,
                                              hass_read_only_access_token, watch):
    admin = await hass_ws_client(hass)
    await admin.send_json_auto_id({"type": "nova/security_report"})
    result = (await admin.receive_json())["result"]
    assert "Kitchen tablet" in result["findings"][0]["title"]
    other = await hass_ws_client(hass, access_token=hass_read_only_access_token)
    await other.send_json_auto_id({"type": "nova/security_report"})
    result = (await other.receive_json())["result"]
    assert "Kitchen" not in repr(result) and "fid" not in result["findings"][0]


@pytest.mark.parametrize("caller,allowed", [("admin", True), ("user", False)])
async def test_trust_service_is_for_admins(hass, watch, caller, allowed):
    from homeassistant.auth.const import GROUP_ID_ADMIN, GROUP_ID_USER
    from homeassistant.core import Context
    from homeassistant.exceptions import Unauthorized
    await hass.auth.async_create_user("owner", group_ids=[GROUP_ID_ADMIN])
    group = GROUP_ID_ADMIN if caller == "admin" else GROUP_ID_USER
    user = await hass.auth.async_create_user(caller, group_ids=[group])
    call = hass.services.async_call("nova", "security_trust_device", {"key": "k9"},
                                    blocking=True, context=Context(user_id=user.id))
    if allowed:
        await call
    else:
        with pytest.raises(Unauthorized):
            await call
    assert await hass.async_add_executor_job(watch.inventory.is_trusted, "k9") is allowed


async def test_ws_snooze_always_and_back_on(hass, hass_ws_client, watch):
    from custom_components.nova.security.watch import ALWAYS_UNTIL
    client = await hass_ws_client(hass)
    fid = "unknown_device_joined:k9"
    for mode, expected in (("always", ALWAYS_UNTIL), ("off", 0)):
        await client.send_json_auto_id({"type": "nova/security_snooze", "fid": fid,
                                        "mode": mode})
        assert (await client.receive_json())["success"] is True
        state = await hass.async_add_executor_job(watch.inventory.finding_state)
        assert state[fid]["snoozed_until"] == expected
    await client.send_json_auto_id({"type": "nova/security_snooze", "fid": fid,
                                    "mode": "forever"})
    assert (await client.receive_json())["success"] is False


async def test_ws_refuses_snooze_always_for_a_one_off_event(hass, hass_ws_client, watch):
    watch.last_report.findings.append(Finding(
        "new_admin_or_token", "token:t9", "high", "A new access token", standing=False))
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "nova/security_snooze",
                                    "fid": "new_admin_or_token:token:t9", "mode": "always"})
    reply = await client.receive_json()
    assert reply["success"] is False and reply["error"]["code"] == "security_snooze_refused"
    state = await hass.async_add_executor_job(watch.inventory.finding_state)
    assert "new_admin_or_token:token:t9" not in state
