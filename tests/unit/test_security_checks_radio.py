"""Security watch, Phase 2: Zigbee, Z-Wave and Matter checks."""
import pytest


@pytest.fixture
def m(load):
    return load("security.models")


@pytest.fixture
def ck(load):
    return load("security.checks")


LOCK = {"id": "dev_lock", "protocol": "zwave", "platform": "zwave_js", "name": "Front lock",
        "maker": "Acme", "model": "L1", "coordinator": False, "sensitive": True}
PLUG = {"id": "dev_plug", "protocol": "zigbee", "platform": "zha", "name": "Plug",
        "maker": "Acme", "model": "P1", "coordinator": False, "sensitive": False}

SAFE = {
    "radio_devices": [LOCK, PLUG],
    "radio_present": ["zigbee", "zwave"],
    "zwave_nodes": {"dev_lock": 2},
    "zwave_inclusion_active": False,
    "z2m_permit_join": [],
    "zha_permit_join": [],
    "coordinator_updates": [],
}


def _ctx(m, away=False, night=False, known=None):
    if known is None:
        known = {"radio": {"dev_lock": {}, "dev_plug": {}}, "radio_protocols": {"zigbee", "zwave"}}
    return m.Ctx(settings={}, now=0.0, away=away, night=night, known=known)


CASES = [
    ("zwave_insecure_security_class", {"zwave_nodes": {"dev_lock": 7}}, {}, "high"),
    ("zwave_insecure_security_class", {"zwave_nodes": {"dev_lock": -1}}, {}, "high"),
    ("zwave_insecure_security_class",
     {"radio_devices": [dict(LOCK, sensitive=False)], "zwave_nodes": {"dev_lock": 7}}, {}, "low"),
    ("zwave_inclusion_active", {"zwave_inclusion_active": True}, {}, "medium"),
    ("zigbee_permit_join_open", {"z2m_permit_join": ["switch.zigbee2mqtt_bridge_permit_join"]}, {}, "medium"),
    ("zigbee_permit_join_open", {"z2m_permit_join": ["switch.zigbee2mqtt_bridge_permit_join"]}, {"away": True}, "high"),
    ("radio_new_device_joined", {"radio_devices": [LOCK, PLUG, dict(PLUG, id="dev_new", name="Unknown")]}, {}, "low"),
    ("radio_new_device_joined", {"radio_devices": [LOCK, PLUG, dict(PLUG, id="dev_new", name="Unknown")]}, {"night": True}, "medium"),
    ("radio_coordinator_update_pending", {"coordinator_updates": ["update.zigbee_stick_firmware"]}, {}, "low"),
]


@pytest.mark.parametrize("check,change,ctxargs,severity", CASES,
                         ids=[f"{c}-{i}" for i, (c, *_r) in enumerate(CASES)])
def test_radio_check_fires(m, ck, check, change, ctxargs, severity):
    found, skipped = ck.run_checks(dict(SAFE, **change), _ctx(m, **ctxargs), {"radio"})
    assert [(f.check, f.severity) for f in found] == [(check, severity)]
    assert skipped == []


def test_radio_checks_quiet_on_safe_facts(m, ck):
    assert ck.run_checks(dict(SAFE), _ctx(m), {"radio"}) == ([], [])


def test_zwave_client_not_ready_is_not_checked(m, ck):
    found, skipped = ck.run_checks(dict(SAFE, zwave_nodes=None, zwave_inclusion_active=None),
                                   _ctx(m), {"radio"})
    assert found == []
    assert {c for c, _ in skipped} == {"zwave_insecure_security_class", "zwave_inclusion_active"}


def test_zha_permit_join_is_not_checked_when_zha_present(m, ck):
    _, skipped = ck.run_checks(dict(SAFE, zha_permit_join=None), _ctx(m), {"radio"})
    assert skipped == [("zha_permit_join_open", "needs zha_permit_join")]


def test_new_protocol_devices_are_not_new(m, ck):
    matter = dict(PLUG, id="dev_matter", protocol="matter", platform="matter")
    found, _ = ck.run_checks(dict(SAFE, radio_devices=[LOCK, PLUG, matter]), _ctx(m), {"radio"})
    assert found == []          # matter is not bootstrapped yet: the watch learns it quietly
