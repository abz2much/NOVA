"""Security checks: the "Not checked" list reads as plain English. Each row
names the check and says why it could not run, in words a person can act
on, never a fact key such as "needs upnp". Wording only: which checks run
and how they decide are unchanged."""
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PANEL_JS = ROOT / "frontend" / "src" / "panel" / "security-watch.js"
PANEL_STRINGS = ROOT / "frontend" / "i18n" / "panel_strings.json"
I18N = ROOT / "custom_components" / "nova" / "frontend" / "i18n"

# The wording the owner approved, one reason per fact a check needs.
REASONS = {
    "upnp": "The UPnP/IGD integration isn't set up or isn't running in Home Assistant. "
            "That's expected if UPnP is off on your router",
    "router_clients": "No device tracker in Home Assistant reports connected devices. "
                      "If your router's integration is set up, check that its device trackers are enabled",
    "router_updates": "No router integration in Home Assistant reports firmware updates that Nova can read",
    # Added with the silent-pass fix: these checks said nothing when they could not look.
    "upnp_port_mappings": "The UPnP/IGD sensor Number of port mapping entries (IPv4) is off. "
                          "Home Assistant turns it off by default. Turn it on in the UPnP/IGD integration to check this",
    "router_guest_wifi": "Your router's integration doesn't report which devices are on guest Wi-Fi. "
                         "UniFi Network does",
    "unifi_port_forwards": "Nova reads port forwards only from the UniFi Network integration, and Home "
                           "Assistant has no UniFi port forward switches. Other routers' port forwards aren't checked",
    "addons": "Apps need Home Assistant OS or a Supervised install, or Nova couldn't read the app list",
    "zha_permit_join": "Nova can't tell whether ZHA is accepting new devices",
    "zwave_nodes": "Nova couldn't read Z-Wave JS. It may still be starting",
    "zwave_inclusion_active": "Nova couldn't read Z-Wave JS. It may still be starting",
    "z2m_permit_join": "Nova couldn't read Zigbee2MQTT's permit join switch in Home Assistant",
    "radio_devices": "Nova couldn't read Home Assistant's device list",
    "coordinator_updates": "Nova couldn't read Home Assistant's devices or updates",
    "auth_users": "Nova couldn't read Home Assistant's users and tokens",
    "auth_tokens": "Nova couldn't read Home Assistant's users and tokens",
    "failed_login": "Nova couldn't read Home Assistant's login notices",
    "exposed_sensitive": "Nova couldn't read what's exposed to voice assistants",
    "assist_agents_outside_nova": "Nova couldn't read your voice assistant settings",
    "cloud_remote_ui": "Nova couldn't read the remote access settings",
    "http": "Nova couldn't read Home Assistant's login protection settings",
    "trusted_networks_bypass": "Nova couldn't read Home Assistant's login settings",
    "public_webhooks": "Nova couldn't read your automations",
    "discovered_flows": "Nova couldn't read newly discovered devices",
    "updates": "Nova couldn't read Home Assistant's updates",
    "security_unavailable": "Nova couldn't read your security devices",
    "error": "This check hit an error. Nova runs it again every five minutes",
}

# The check names the owner approved, shown in place of the check id.
NAMES = {
    "ip_ban_off": "IP banning and login attempts threshold",
    "trusted_networks_bypass_login": "Trusted networks login bypass",
    "cloud_remote_ui_on": "Home Assistant Link remote access",
    "failed_logins": "Failed logins",
    "new_admin_or_token": "New administrators and long-lived access tokens",
    "long_lived_token_old": "Old long-lived access tokens",
    "voice_unlock_without_nova": "Locks and doors reachable by voice assistants that don't use Nova",
    "sensitive_entity_exposed": "Locks, alarms and doors exposed to Alexa or Google Assistant",
    "addon_exposed_port": "App host ports",
    "addon_unprotected": "App protection mode",
    "webhook_public": "Automation webhook triggers that aren't local only",
    "discovered_unconfigured_device": "Devices Home Assistant discovered",
    "security_update_pending": "Updates for locks, alarms and cameras",
    "security_device_offline": "Lock, alarm and camera availability",
    "zwave_insecure_security_class": "Z-Wave security classes",
    "zwave_inclusion_active": "Z-Wave inclusion",
    "zigbee_permit_join_open": "Zigbee2MQTT permit join",
    "zha_permit_join_open": "ZHA permit join",
    "radio_new_device_joined": "New Zigbee, Z-Wave and Matter devices",
    "radio_coordinator_update_pending": "Zigbee, Z-Wave and Bluetooth adapter firmware",
    "unknown_device_joined": "New devices connected to your router",
    "guest_client_present": "Guest Wi-Fi while nobody is home (UniFi)",
    "port_forward_active": "UniFi port forwards",
    "router_update_pending": "Router and network device firmware",
    "upnp_enabled": "UPnP/IGD",
    "upnp_port_mapping_added": "UPnP/IGD port mappings",
    "public_ip_changed": "Public IP address",
}


@pytest.fixture
def m(load):
    return load("security.models")


@pytest.fixture
def ck(load):
    return load("security.checks")


def _ctx(m):
    return m.Ctx(settings={}, now=1000.0, away=False, night=False, known={})


def _js_table(name):
    src = PANEL_JS.read_text(encoding="utf-8")
    block = re.search(r"static " + name + r" = \{(.*?)\n  \};", src, re.S)
    assert block, f"{name} is missing from security-watch.js"
    return {k: json.loads(v) for k, v in re.findall(r'(\w+): ("(?:[^"\\]|\\.)*")', block.group(1))}


# ── Server ─────────────────────────────────────────────────────────────

def test_every_fact_a_check_needs_has_the_approved_reason(ck):
    needed = {k for c in ck.CHECKS for k in c.needs} | {"error"}
    assert set(ck.NOT_CHECKED_REASONS) == needed
    assert ck.NOT_CHECKED_REASONS == REASONS


def test_a_missing_fact_is_reported_by_its_key(m, ck):
    cat = (m.Check("two", "ha", frozenset({"b", "a"}), lambda f, c: []),)
    _, skipped = ck.run_checks({}, _ctx(m), {"ha"}, catalogue=cat)
    assert skipped == [("two", "a")]


def test_a_row_carries_the_key_and_the_plain_reason(ck):
    assert ck.not_checked_rows([("upnp_enabled", "upnp"), ("boom", "error")]) == [
        {"check": "upnp_enabled", "missing": "upnp", "reason": REASONS["upnp"]},
        {"check": "boom", "missing": "error", "reason": REASONS["error"]}]


def test_an_unknown_key_still_says_what_is_missing(ck):
    assert ck.not_checked_rows([("x", "made_up")]) == [
        {"check": "x", "missing": "made_up", "reason": "needs made_up"}]


def test_report_dict_and_panel_view_use_the_plain_reason(m, load):
    w = load("security.watch")
    report = m.Report(run_at=1.0, not_checked=[("upnp_enabled", "upnp")])
    row = {"check": "upnp_enabled", "missing": "upnp", "reason": REASONS["upnp"]}
    assert report.as_dict()["not_checked"] == [row]
    for admin in (True, False):
        assert w.report_view(report, admin)["not_checked"] == [row]


# ── Panel ──────────────────────────────────────────────────────────────

def test_panel_names_every_check_with_the_approved_name(ck):
    assert _js_table("SEC_CHECK_NAMES") == NAMES
    assert set(NAMES) == {c.id for c in ck.CHECKS}


def test_panel_reasons_match_the_server_word_for_word(ck):
    assert _js_table("SEC_NOT_CHECKED_REASONS") == ck.NOT_CHECKED_REASONS


def test_panel_renders_names_and_reasons_through_translation():
    src = PANEL_JS.read_text(encoding="utf-8")
    assert "this._tx(NovaPanel.SEC_CHECK_NAMES[" in src
    assert "this._tx(NovaPanel.SEC_NOT_CHECKED_REASONS[" in src


@pytest.mark.parametrize("lang", sorted(p.stem for p in I18N.glob("*.json")))
def test_every_name_and_reason_is_translated(lang):
    strings = set(json.loads(PANEL_STRINGS.read_text(encoding="utf-8")))
    table = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    wording = set(NAMES.values()) | set(REASONS.values())
    keep = {"UPnP/IGD"}       # a protocol name, the same in every language
    for text in wording - keep:
        assert text in strings, f"not in panel_strings.json: {text}"
        assert table.get(text, "").strip(), f"{lang}: no translation for {text}"
