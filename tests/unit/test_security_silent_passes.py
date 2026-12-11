"""Checks that could not look must say "Not checked", not pass. Three cases:
the UPnP/IGD port mapping sensor is off (Home Assistant disables it by
default), the router reports no guest Wi-Fi field (only UniFi does), and
Z-Wave JS is set up but not loaded yet."""
from types import SimpleNamespace

import pytest

DAY = 86400.0
NOW = 10 * DAY


@pytest.fixture
def m(load):
    return load("security.models")


@pytest.fixture
def ck(load):
    return load("security.checks")


@pytest.fixture
def fr(load):
    return load("security.facts_router")


@pytest.fixture
def fra(load):
    return load("security.facts_radio")


def _ctx(m):
    return m.Ctx(settings={}, now=NOW, away=True, night=False,
                 known={"people_tracked": 1, "meta": {"port_mappings": 2}, "router": {}})


def _client(**over):
    c = {"key": "k1", "randomized": False, "connected": True, "name": "Phone",
         "maker": None, "integration": "fritz", "vlan": None, "is_guest": None,
         "essid": None, "trusted_by_registry": False}
    c.update(over)
    return c


NETWORK = {"router_clients": [_client()], "unifi_port_forwards": [], "router_updates": [],
           "upnp": {"enabled": True, "public_ip_key": "ipkey1", "port_mappings": None}}


def _skipped(m, ck, facts):
    return dict(ck.run_checks(facts, _ctx(m), {"network", "radio"})[1])


# ── UPnP/IGD port mappings ─────────────────────────────────────────────────

def test_port_mapping_sensor_off_is_not_checked(m, ck, fr):
    facts = dict(NETWORK, **fr.derived_facts(NETWORK))
    assert _skipped(m, ck, facts).get("upnp_port_mapping_added") == "upnp_port_mappings"


def test_port_mapping_count_read_runs_the_check(m, ck, fr):
    upnp = dict(NETWORK["upnp"], port_mappings=3)
    facts = dict(NETWORK, upnp=upnp)
    facts.update(fr.derived_facts(facts))
    found, skipped = ck.run_checks(facts, _ctx(m), {"network"})
    assert "upnp_port_mapping_added" not in dict(skipped)
    assert [f.check for f in found if f.check == "upnp_port_mapping_added"] == [
        "upnp_port_mapping_added"]


def test_no_upnp_keeps_the_upnp_reason(m, ck, fr):
    facts = dict(NETWORK, upnp=None)
    facts.update(fr.derived_facts(facts))
    assert _skipped(m, ck, facts).get("upnp_port_mapping_added") == "upnp"


# ── Guest Wi-Fi ────────────────────────────────────────────────────────────

def test_router_without_guest_field_is_not_checked(m, ck, fr):
    facts = dict(NETWORK, **fr.derived_facts(NETWORK))
    assert _skipped(m, ck, facts).get("guest_client_present") == "router_guest_wifi"


def test_router_with_guest_field_runs_the_check(m, ck, fr):
    facts = dict(NETWORK, router_clients=[_client(is_guest=False)])
    facts.update(fr.derived_facts(facts))
    assert "guest_client_present" not in _skipped(m, ck, facts)


def test_no_router_keeps_the_router_reason(m, ck, fr):
    facts = dict(NETWORK, router_clients=None)
    facts.update(fr.derived_facts(facts))
    assert _skipped(m, ck, facts).get("guest_client_present") == "router_clients"


# ── Z-Wave JS set up but not loaded ────────────────────────────────────────

def _hass(entries, loaded):
    return SimpleNamespace(config_entries=SimpleNamespace(
        async_entries=lambda domain: list(entries) if domain == "zwave_js" else [],
        async_loaded_entries=lambda domain: list(loaded) if domain == "zwave_js" else []))


def test_zwave_set_up_but_not_loaded_is_not_read(fra):
    with pytest.raises(RuntimeError):
        fra._read_zwave(_hass(entries=["entry"], loaded=[]))


def test_no_zwave_at_all_has_nothing_to_check(fra):
    assert fra._read_zwave(_hass(entries=[], loaded=[])) == ({}, False)


# ── Every new fact key has a plain reason ──────────────────────────────────

@pytest.mark.parametrize("key", ["upnp_port_mappings", "router_guest_wifi"])
def test_new_fact_keys_have_reasons(ck, key):
    assert ck.NOT_CHECKED_REASONS.get(key)
