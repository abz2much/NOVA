"""Security watch settings: what the panel may write."""
import pytest


@pytest.fixture
def sc(load):
    return load("safety_config")


@pytest.mark.parametrize("key,ok,low,high", [
    ("security_token_age_days", 90, 6, 3651),
    ("security_offline_minutes", 30, 4, 1441),
    ("security_unknown_grace_minutes", 5, 0, 121),
])
def test_security_numbers_are_bounded(sc, key, ok, low, high):
    assert sc.valid_panel_value(key, ok) is True
    assert sc.valid_panel_value(key, low) is False
    assert sc.valid_panel_value(key, high) is False
    assert sc.valid_panel_value(key, "x") is False


@pytest.mark.parametrize("key", ["security_watch_enabled", "security_watch_ha",
                                 "security_watch_radio", "security_watch_network"])
def test_security_switches_are_true_booleans(sc, key):
    assert sc.valid_panel_value(key, False) is True
    assert sc.valid_panel_value(key, "false") is False


def test_checks_off_lists_only_real_checks(sc):
    assert sc.valid_panel_value("security_checks_off", '["cloud_remote_ui_on", "upnp_enabled"]') is True
    assert sc.valid_panel_value("security_checks_off", "[]") is True
    assert sc.valid_panel_value("security_checks_off", '["not_a_check"]') is False
    assert sc.valid_panel_value("security_checks_off", "cloud_remote_ui_on") is False
