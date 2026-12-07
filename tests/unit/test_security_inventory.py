"""Security watch: the store, the per-install salt and address keys."""
import pytest


@pytest.fixture
def pn(load):
    return load("security.pseudonym")


@pytest.fixture
def inv(load, tmp_path):
    mod = load("security.inventory")
    return mod.Inventory(tmp_path / "security.db")


DAY = 86400.0


def test_salt_is_stable_per_file(load, tmp_path):
    mod = load("security.inventory")
    first = mod.Inventory(tmp_path / "security.db").salt()
    again = mod.Inventory(tmp_path / "security.db").salt()
    other = mod.Inventory(tmp_path / "other.db").salt()
    assert first == again
    assert len(first) == 64 and int(first, 16) >= 0
    assert other != first


def test_key_for_is_salted_and_normalised(pn):
    a = pn.key_for("salt-one", "mac", "AA:BB:CC:DD:EE:01")
    assert a == pn.key_for("salt-one", "mac", " aa:bb:cc:dd:ee:01 ")
    assert a != pn.key_for("salt-two", "mac", "aa:bb:cc:dd:ee:01")
    assert a != pn.key_for("salt-one", "ip", "aa:bb:cc:dd:ee:01")
    assert len(a) == 16 and "aa" not in a.split(":")


@pytest.mark.parametrize("mac,randomized", [
    ("02:00:00:00:00:01", True),
    ("DA:A1:19:00:00:01", True),
    ("00:1a:2b:3c:4d:5e", False),
    ("not a mac", False),
])
def test_randomized_mac(pn, mac, randomized):
    assert pn.is_randomized_mac(mac) is randomized


def test_prune_keeps_trusted_and_recent(inv):
    now = 100 * DAY
    inv.upsert_devices("router", [{"key": "old", "name": "Old phone"}], now - 31 * DAY)
    inv.upsert_devices("router", [{"key": "kept", "name": "Printer"}], now - 31 * DAY)
    inv.upsert_devices("router", [{"key": "new", "name": "Laptop"}], now - 2 * DAY)
    assert inv.trust("kept") is True
    assert inv.prune_devices("router", now, days=30) == 1
    assert {d["key"] for d in inv.devices("router")} == {"kept", "new"}
    assert inv.is_trusted("kept") and not inv.is_trusted("new")


def test_upsert_keeps_first_seen(inv):
    inv.upsert_devices("router", [{"key": "k", "name": "A"}], 10.0)
    inv.upsert_devices("router", [{"key": "k", "name": "B"}], 20.0)
    (row,) = inv.devices("router")
    assert (row["first_seen"], row["last_seen"], row["name"]) == (10.0, 20.0, "B")


def test_bootstrap_and_known_ids(inv):
    assert inv.is_bootstrapped("auth") is False
    inv.mark_bootstrapped("auth")
    assert inv.is_bootstrapped("auth") is True
    inv.record_ids("users", ["u1", "u2"], 5.0)
    inv.record_ids("users", ["u2"], 6.0)
    assert inv.known_ids("users") == {"u1", "u2"}
    assert inv.known_ids("tokens") == set()


def test_finding_state_round_trip(inv):
    inv.mark_alerted(["addon_unprotected:ssh"], 50.0)
    inv.snooze("unknown_device_joined:k", 900.0)
    state = inv.finding_state()
    assert state["addon_unprotected:ssh"]["last_alerted"] == 50.0
    assert state["unknown_device_joined:k"]["snoozed_until"] == 900.0
    inv.mark_resolved(["addon_unprotected:ssh"], 60.0)
    assert inv.finding_state()["addon_unprotected:ssh"]["resolved"] == 60.0
    inv.mark_alerted(["addon_unprotected:ssh"], 70.0)
    assert inv.finding_state()["addon_unprotected:ssh"]["resolved"] is None


def test_bootstrapped_at_and_meta(inv):
    assert inv.bootstrapped_at("router") is None
    inv.mark_bootstrapped("router", 42.0)
    assert inv.bootstrapped_at("router") == 42.0
    assert inv.get_meta("public_ip_key") is None
    inv.set_meta("public_ip_key", "abc")
    inv.set_meta("public_ip_key", "def")
    assert inv.get_meta("public_ip_key") == "def"
