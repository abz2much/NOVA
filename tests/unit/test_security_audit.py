"""security_audit: a read only check of the home's security (8.85.15).

It reads Home Assistant states only. Open ways in, unlocked locks and a
disarmed alarm matter when nobody is home; a sensor or camera that cannot be
read matters always; and with nobody to compare against (no person entities)
it makes no claim about being away.
"""
import json
import sys

import pytest


@pytest.fixture
def house(load, monkeypatch, fake_hass):
    load("agent")
    home = sys.modules["jc.agent_runtime.capabilities.home"]
    exempt = set()
    monkeypatch.setattr(home, "_exempt_locks", lambda: exempt)

    class House:
        mod, hass, exempt_locks = home, fake_hass, exempt

        def put(self, entity_id, state, **attrs):
            fake_hass.states.set(entity_id, state, **attrs)

        async def audit(self):
            return json.loads(await home._exec_security_audit(fake_hass, {}))
    return House()


def _whats(report, severity=None):
    return [f["what"] for f in report["findings"]
            if severity in (None, f["severity"])]


async def test_an_open_door_with_nobody_home_is_high(house):
    house.put("person.sam", "not_home")
    house.put("binary_sensor.front_door", "on", device_class="door", friendly_name="Front door")
    report = await house.audit()
    assert report["anyone_home"] is False
    assert _whats(report, "high") == ["Front door is open and nobody is home"]


async def test_an_open_garage_with_nobody_home_is_high(house):
    house.put("person.sam", "not_home")
    house.put("cover.garage", "open", device_class="garage", friendly_name="Garage door")
    assert _whats(await house.audit(), "high") == ["Garage door is open and nobody is home"]


async def test_open_doors_are_normal_with_someone_home(house):
    house.put("person.sam", "home")
    house.put("binary_sensor.front_door", "on", device_class="door")
    house.put("lock.front", "unlocked")
    report = await house.audit()
    assert report["findings"] == [] and report["all_clear"] is True


async def test_an_unlocked_lock_with_nobody_home_is_high_unless_exempt(house):
    house.put("person.sam", "not_home")
    house.put("lock.front", "unlocked", friendly_name="Front lock")
    house.put("lock.thermostat_child", "unlocked", friendly_name="Child lock")
    house.exempt_locks.add("lock.thermostat_child")
    assert _whats(await house.audit(), "high") == ["Front lock is unlocked and nobody is home"]


async def test_a_disarmed_alarm_with_nobody_home_is_medium(house):
    house.put("person.sam", "not_home")
    house.put("alarm_control_panel.house", "disarmed", friendly_name="House alarm")
    assert _whats(await house.audit(), "medium") == ["House alarm is disarmed and nobody is home"]


async def test_an_armed_alarm_is_fine(house):
    house.put("person.sam", "not_home")
    house.put("alarm_control_panel.house", "armed_away")
    assert (await house.audit())["findings"] == []


@pytest.mark.parametrize("entity_id, state, attrs, what, severity", [
    ("alarm_control_panel.house", "unavailable", {"friendly_name": "House alarm"},
     "House alarm cannot be read", "medium"),
    ("binary_sensor.back_door", "unavailable",
     {"device_class": "door", "friendly_name": "Back door"},
     "Back door sensor cannot be read, so Nova cannot tell if it is open", "medium"),
    ("lock.front", "unavailable", {"friendly_name": "Front lock"},
     "Front lock cannot be read, so Nova cannot tell if it is locked", "medium"),
    ("camera.drive", "unavailable", {"friendly_name": "Drive camera"},
     "Drive camera is offline", "low")])
async def test_what_cannot_be_read_is_reported_even_with_someone_home(
        house, entity_id, state, attrs, what, severity):
    house.put("person.sam", "home")
    house.put(entity_id, state, **attrs)
    assert _whats(await house.audit(), severity) == [what]


async def test_with_nobody_to_compare_it_makes_no_claim_about_being_away(house):
    house.put("binary_sensor.front_door", "on", device_class="door")
    house.put("lock.front", "unlocked")
    report = await house.audit()
    assert report["anyone_home"] is None
    assert report["findings"] == [] and report["all_clear"] is False
    assert "cannot tell" in report["note"]


async def test_the_most_serious_come_first(house):
    house.put("person.sam", "not_home")
    house.put("camera.drive", "unavailable", friendly_name="Drive camera")
    house.put("alarm_control_panel.house", "disarmed", friendly_name="House alarm")
    house.put("lock.front", "unlocked", friendly_name="Front lock")
    assert [f["severity"] for f in (await house.audit())["findings"]] == ["high", "medium", "low"]


async def test_a_failure_is_an_error_not_a_crash(house, monkeypatch):
    monkeypatch.setattr(house.mod, "_security_findings",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert "error" in await house.audit()


# ── 9.2.0: the security watch's findings (Home Assistant and the network) ──

class _User:
    def __init__(self, admin):
        self.is_admin = admin


@pytest.fixture
def watched(house, load, monkeypatch):
    w = load("security.watch")
    m = load("security.models")
    report = m.Report(run_at=1000.0, findings=[
        m.Finding("addon_unprotected", "addons", "high",
                  "Protection mode is off for Terminal & SSH",
                  "Seen from 192.168.1.20 (AA:BB:CC:DD:EE:01).", "Turn it on.")],
        not_checked=[("upnp_enabled", "upnp")], counts={"high": 1})
    holder = {"report": report}
    monkeypatch.setattr(w, "get_watch", lambda hass: (
        type("W", (), {"last_report": holder["report"]})() if holder["report"] else None))
    users = {"admin": _User(True), "kid": _User(False)}

    class Auth:
        async def async_get_user(self, uid):
            return users.get(uid)
    house.hass.auth = Auth()

    async def audit(user_id=None):
        return json.loads(await house.mod._exec_security_audit(house.hass, {}, user_id=user_id))
    house.audit_as = audit
    house.holder = holder
    return house


async def test_audit_includes_the_watch_for_an_admin(watched):
    section = (await watched.audit_as("admin"))["home_assistant_and_network"]
    (f,) = section["findings"]
    assert f["check"] == "addon_unprotected" and f["severity"] == "high"
    assert "[lan ip]" in f["detail"] and "[mac]" in f["detail"]
    assert section["not_checked"] == [{"check": "upnp_enabled", "missing": "upnp",
                                       "reason": "The UPnP/IGD integration isn't set up or isn't running in "
                                                 "Home Assistant. That's expected if UPnP is off on your router"}]


@pytest.mark.parametrize("user", [None, "kid"])
async def test_audit_hides_details_from_non_admin(watched, user):
    (f,) = (await watched.audit_as(user))["home_assistant_and_network"]["findings"]
    assert set(f) == {"check", "severity", "title"}


async def test_audit_with_no_report(watched):
    watched.holder["report"] = None
    section = (await watched.audit_as("admin"))["home_assistant_and_network"]
    assert section == {"status": "first check still running"}
