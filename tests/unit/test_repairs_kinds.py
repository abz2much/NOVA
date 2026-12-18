"""Repairs watcher rules: what each repair offers, which fixes may ever be
approved, and the switch that is off until the owner turns it on."""
import pytest


@pytest.fixture
def k(load):
    return load("repairs.kinds")


@pytest.fixture
def entry(k):
    return k.AllowEntry("m", "MenuFlow", ("remove", "ignore"))


@pytest.mark.parametrize("fixable,listed,own,expected", [
    (True, True, False, ("approve", "open")),
    (True, False, False, ("open",)),
    (False, False, False, ("ignore", "open")),
    (False, False, True, ("open",)),
    (True, True, True, ("open",)),
])
def test_offers(k, entry, fixable, listed, own, expected):
    assert k.offers(fixable, entry if listed else None, own) == expected


def test_restart_and_plain_confirm_are_never_allowed(k):
    allow = {
        "spook|restart_required": k.AllowEntry(
            "custom_components.spook.repairs", "RestartRequiredFixFlow", ("confirm",)),
        "x|y": k.AllowEntry(
            "homeassistant.components.repairs.issue_handler", "ConfirmRepairFlow", ()),
        "z|w": k.AllowEntry("m", "MenuFlow", ("remove",)),
    }
    assert k.allow_entry("spook", "restart_required", allow) is None
    assert k.allow_entry("x", "y", allow) is None
    assert k.allow_entry("z", "w", allow) == allow["z|w"]


def test_kind_falls_back_to_issue_id(k):
    assert k.kind_of("hue", None, "abc", "en") == "hue|abc|en"
    assert k.kind_of("hue", "old_option", "abc", "en") == "hue|old_option|en"


def test_repairs_watch_is_off_by_default(load):
    assert load("settings_schema").default("repairs_watch_enabled") is False
