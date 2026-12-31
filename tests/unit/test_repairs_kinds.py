"""Repairs watcher rules: what each repair offers, and the switch that is
off until the owner turns it on."""
import pytest


@pytest.fixture
def k(load):
    return load("repairs.kinds")


# Nova never runs a fix (12.0.0): a repair that has one only links to it.
@pytest.mark.parametrize("fixable,expected", [
    (True, ("open",)),
    (False, ("ignore", "open")),
])
def test_offers(k, fixable, expected):
    assert k.offers(fixable) == expected


def test_kind_falls_back_to_issue_id(k):
    assert k.kind_of("hue", None, "abc", "en") == "hue|abc|en"
    assert k.kind_of("hue", "old_option", "abc", "en") == "hue|old_option|en"


def test_repairs_watch_is_off_by_default(load):
    assert load("settings_schema").default("repairs_watch_enabled") is False
