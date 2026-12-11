"""Security watch, Phase 3: the network checks (any router, then UniFi)."""
import pytest

_DERIVE = None
DAY = 86400.0
BOOT = 1000.0
NOW = BOOT + 10 * DAY


@pytest.fixture
def m(load):
    return load("security.models")


@pytest.fixture
def ck(load):
    return load("security.checks")


def _client(key, **over):
    c = {"key": key, "randomized": False, "connected": True, "name": f"Device {key}",
         "maker": "Acme", "integration": "unifi", "vlan": None, "is_guest": False,
         "essid": None, "trusted_by_registry": False}
    c.update(over)
    return c


SAFE = {
    "router_clients": [_client("k_old")],
    "upnp": None,
    "unifi_port_forwards": [],
    "router_updates": [],
}


def _known(**rows):
    router = {"k_old": {"first_seen": BOOT, "trusted": 0, "name": "Device k_old"}}
    router.update(rows)
    return {"router": router, "router_bootstrapped_at": {"unifi": BOOT},
            "meta": {"public_ip_key": "ipkey1", "port_mappings": 2}}


def _ctx(m, known=None, away=False, night=False, people=1, grace=5):
    return m.Ctx(settings={"security_unknown_grace_minutes": grace}, now=NOW, away=away,
                 night=night, known=dict(known or _known(), people_tracked=people))


@pytest.fixture(autouse=True)
def _derive(load):
    global _DERIVE
    _DERIVE = load("security.facts_router").derived_facts


def _run(m, ck, facts, **ctxargs):
    merged = dict(SAFE, **facts)
    merged.update(_DERIVE(merged))
    return ck.run_checks(merged, _ctx(m, **ctxargs), {"network"})


def test_router_checks_quiet_on_safe_facts(m, ck):
    found, skipped = _run(m, ck, {})
    assert found == [] and skipped == [("upnp_enabled", "upnp"),
                                        ("upnp_port_mapping_added", "upnp"),
                                        ("public_ip_changed", "upnp")]


@pytest.mark.parametrize("away,night,severity", [(False, False, "medium"),
                                                 (True, False, "high"),
                                                 (False, True, "high")])
def test_unknown_device_severity(m, ck, away, night, severity):
    known = _known(k_new={"first_seen": NOW - 600, "trusted": 0, "name": "Device k_new"})
    found, _ = _run(m, ck, {"router_clients": [_client("k_old"), _client("k_new")]},
                    known=known, away=away, night=night)
    assert [(f.check, f.key, f.severity, f.device_key) for f in found] == [
        ("unknown_device_joined", "k_new", severity, "k_new")]


def test_unknown_device_waits_for_grace(m, ck):
    known = _known(k_new={"first_seen": NOW - 120, "trusted": 0, "name": "x"})
    found, _ = _run(m, ck, {"router_clients": [_client("k_new")]}, known=known)
    assert found == []


def test_unknown_device_reported_after_it_left(m, ck):
    known = _known(k_new={"first_seen": NOW - 600, "trusted": 0, "name": "x"})
    found, _ = _run(m, ck, {"router_clients": [_client("k_new", connected=False)]}, known=known)
    assert "not connected now" in found[0].detail


@pytest.mark.parametrize("row,client", [
    ({"first_seen": NOW - 600, "trusted": 1, "name": "x"}, {}),               # trusted by the owner
    ({"first_seen": NOW - 600, "trusted": 0, "name": "x"}, {"trusted_by_registry": True}),
    ({"first_seen": BOOT, "trusted": 0, "name": "x"}, {}),                    # there at the first run
    ({"first_seen": NOW - 8 * DAY, "trusted": 0, "name": "x"}, {}),           # a week old: known now
])
def test_known_devices_are_quiet(m, ck, row, client):
    found, _ = _run(m, ck, {"router_clients": [_client("k_new", **client)]},
                    known=_known(k_new=row))
    assert found == []


def test_randomized_mac_reported_once_low(m, ck):
    known = _known(k_rand={"first_seen": NOW - 600, "trusted": 0, "name": "Device k_old"})
    found, _ = _run(m, ck, {"router_clients": [_client("k_old"),
                                                _client("k_rand", randomized=True, name="Device k_old")]},
                    known=known, away=True)
    assert [(f.key, f.severity) for f in found] == [("k_rand", "low")]


def test_guest_client_present_needs_away_and_untrusted(m, ck):
    known = _known(k_guest={"first_seen": NOW - 3 * DAY, "trusted": 0, "name": "Guest phone"})
    clients = [_client("k_old"), _client("k_guest", is_guest=True)]

    def guests(**kw):
        found, _ = _run(m, ck, {"router_clients": clients}, known=known, **kw)
        return [(f.check, f.severity) for f in found if f.check == "guest_client_present"]
    assert guests(away=False) == []
    assert guests(away=True, people=0) == []
    assert guests(away=True) == [("guest_client_present", "medium")]


@pytest.mark.parametrize("facts,check,severity", [
    ({"unifi_port_forwards": ["switch.port_forward_game"]}, "port_forward_active", "medium"),
    ({"router_updates": ["update.gateway"]}, "router_update_pending", "medium"),
    ({"upnp": {"enabled": True, "public_ip_key": "ipkey1", "port_mappings": 2}}, "upnp_enabled", "medium"),
    ({"upnp": {"enabled": None, "public_ip_key": "ipkey2", "port_mappings": 2}}, "public_ip_changed", "low"),
    ({"upnp": {"enabled": None, "public_ip_key": "ipkey1", "port_mappings": 3}}, "upnp_port_mapping_added", "low"),
])
def test_router_posture_checks(m, ck, facts, check, severity):
    found, _ = _run(m, ck, facts)
    assert [(f.check, f.severity) for f in found] == [(check, severity)]


def test_no_previous_value_is_no_change(m, ck):
    known = dict(_known(), meta={})
    found, _ = _run(m, ck, {"upnp": {"enabled": None, "public_ip_key": "ipkey9",
                                     "port_mappings": 9}}, known=known)
    assert found == []
