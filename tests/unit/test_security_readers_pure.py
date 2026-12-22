"""Security watch readers: the pure helpers. Keys must match the ones already
stored, MAC forms must normalise to one shape, masking must leave ordinary
text alone, and one failing reader must not stop the others."""
import hashlib
import hmac

import pytest


@pytest.fixture
def pn(load):
    return load("security.pseudonym")


@pytest.fixture
def rd(load):
    return load("security.redact")


@pytest.fixture
def fh(load):
    return load("security.facts_ha")


@pytest.fixture
def fr(load):
    return load("security.facts_router")


# ── pseudonym ───────────────────────────────────────────────────────────────

def test_key_for_matches_stored_keys(pn):
    want = hmac.new(b"pepper", b"mac|aa:bb:cc:dd:ee:01", hashlib.sha256).hexdigest()[:16]
    assert pn.key_for("pepper", "mac", "  AA:BB:CC:DD:EE:01 ") == want


@pytest.mark.parametrize("mac,randomized", [
    ("02-00-00-00-00-01", True),
    (" 0a:00:00:00:00:01 ", True),
    ("06:00:00:00:00:01", True),
    ("01:00:00:00:00:01", False),
    ("02:00:00:00:00", False),
    ("02:00:00:00:00:01:02", False),
    ("02:00-00:00:00:01", False),
    ("0200.0000.0001", False),
    ("", False),
])
def test_randomized_mac_forms(pn, mac, randomized):
    assert pn.is_randomized_mac(mac) is randomized


# ── redact ──────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,expected", [
    ("lo 127.0.0.1 and ::1", "lo [lan ip] and [lan ip]"),
    ("dns 8.8.8.8", "dns [public ip]"),
    ("docs 198.51.100.4 and 192.0.2.1", "docs [public ip] and [public ip]"),
    ("ll 169.254.10.1", "ll [lan ip]"),
    ("bad 999.1.1.1 stays", "bad 999.1.1.1 stays"),
    ("NAS.INTERNAL and box.localdomain", "[hostname] and [hostname]"),
    ("example.com stays", "example.com stays"),
    ("at 10:30 and 10:30:15", "at 10:30 and 10:30:15"),
    ("ip=192.168.1.5,", "ip=[lan ip],"),
    ("v6 2606:4700:4700::1111", "v6 [public ip]"),
    ("ula fd00::5", "ula [lan ip]"),
    ("MAC 0A-1B-2C-3D-4E-5F.", "MAC [mac]."),
    ("", ""),
])
def test_redact_more(rd, text, expected):
    assert rd.redact(text) == expected


# ── facts_router.normalize_mac ─────────────────────────────────────────────

@pytest.mark.parametrize("value,expected", [
    ("AA:BB:CC:DD:EE:FF", "aa:bb:cc:dd:ee:ff"),
    ("aa-bb-cc-dd-ee-ff", "aa:bb:cc:dd:ee:ff"),
    ("aabb.ccdd.eeff", "aa:bb:cc:dd:ee:ff"),
    ("AABBCCDDEEFF", "aa:bb:cc:dd:ee:ff"),
    (" aa:bb:cc:dd:ee:ff ", "aa:bb:cc:dd:ee:ff"),
    ("aa:bb:cc:dd:ee", None),
    ("zz:bb:cc:dd:ee:ff", None),
    ("aabbccddeeff00", None),
    (None, None),
    (12, None),
])
def test_normalize_mac(fr, value, expected):
    assert fr.normalize_mac(value) == expected


# ── facts_ha ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("config,public", [
    ({"triggers": [{"trigger": "webhook", "webhook_id": "x", "local_only": False}]}, True),
    ({"trigger": {"platform": "webhook", "webhook_id": "x", "local_only": False}}, True),
    ({"trigger": [{"platform": "state"}, {"platform": "webhook", "local_only": False}]}, True),
    ({"triggers": [{"trigger": "webhook", "webhook_id": "x"}]}, False),
    ({"triggers": [{"trigger": "webhook", "local_only": True}]}, False),
    ({"triggers": [{"trigger": "webhook", "local_only": 0}]}, False),
    ({"triggers": [{"trigger": "state", "local_only": False}]}, False),
    # Home Assistant flattens nested lists of triggers when it sets one up.
    ({"triggers": [{"triggers": [{"trigger": "webhook", "local_only": False}]}]}, True),
    ({"triggers": [{"triggers": {"trigger": "webhook", "local_only": False}}]}, True),
    ({"triggers": [{"triggers": [{"trigger": "webhook"}]}]}, False),
    ({}, False),
    ({"triggers": "webhook"}, False),
])
def test_has_public_webhook(fh, config, public):
    assert fh.has_public_webhook(config) is public


def test_constants(fh):
    assert fh.NOVA_DOMAIN == "nova"
    assert fh.LOGIN_NOTIFICATION_ID == "http-login"
    assert set(fh.SENSITIVE_DOMAINS) == {"lock", "alarm_control_panel"}
    assert set(fh.ENTRY_COVER_CLASSES) == {"door", "garage", "gate"}
    assert set(fh.SECURITY_DOMAINS) == {"lock", "alarm_control_panel", "camera"}
    assert set(fh.DISCOVERY_SOURCES) == {"ssdp", "zeroconf", "dhcp", "homekit"}
    assert set(fh.ROUTER_PLATFORMS) == {
        "fritz", "unifi", "eero", "asuswrt", "tplink_omada", "keenetic_ndms2",
        "mikrotik", "netgear", "freebox", "upnp"}


@pytest.mark.parametrize("raw,expected", [
    ("  Front \n\t door  ", "Front door"),
    (None, ""),
    ("", ""),
    ("x" * 100, "x" * 64),
])
def test_label(fh, raw, expected):
    assert fh.clean_label(raw) == expected


def test_collect_sync_guards_every_reader(fh, monkeypatch):
    """Against a bare object every reader fails or finds nothing: none raises."""
    facts = fh.collect_sync(object())
    assert set(facts) >= {
        "failed_login", "exposed_sensitive", "assist_agents_outside_nova",
        "cloud_remote_ui", "http", "trusted_networks_bypass", "addons",
        "public_webhooks", "discovered_flows", "updates", "security_unavailable"}
    assert "auth_users" not in facts


async def test_read_auth_failure_is_not_checked(fh):
    assert await fh.read_auth(object()) == (None, None)
