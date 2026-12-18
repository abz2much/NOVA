"""Security watch, Phase 1: the Home Assistant checks. Each check fires on
the facts that show the problem and stays quiet on safe facts."""
import pytest

DAY = 86400.0
NOW = 400 * DAY


@pytest.fixture
def m(load):
    return load("security.models")


@pytest.fixture
def ck(load):
    return load("security.checks")


def _ctx(m, **over):
    settings = {"security_token_age_days": 90, "security_offline_minutes": 30}
    settings.update(over.pop("settings", {}))
    base = dict(settings=settings, now=NOW, away=False, night=False,
                known={"users": {"u1"}, "tokens": {"t1"}})
    base.update(over)
    return m.Ctx(**base)


SAFE = {
    "auth_users": [{"id": "u1", "name": "Alex", "is_admin": True, "active": True, "system": False}],
    "auth_tokens": [{"id": "t1", "user_id": "u1", "type": "long_lived_access_token",
                     "client_name": "Tablet", "created": NOW - 10 * DAY}],
    "failed_login": False,
    "exposed_sensitive": {"conversation": ["lock.front_door"], "cloud.alexa": [],
                          "cloud.google_assistant": []},
    "assist_agents_outside_nova": [],
    "cloud_remote_ui": False,
    "trusted_networks_bypass": False,
    "http": {"ip_ban_enabled": True, "threshold": 5},
    "addons": [{"slug": "core_ssh", "name": "Terminal & SSH", "ports": [],
                "protected": True, "running": True, "info_known": True}],
    "public_webhooks": [],
    "discovered_flows": [],
    "updates": [{"entity_id": "update.front_lock_firmware", "security": True, "on": False}],
    "security_unavailable": {},
}

UNSAFE = [
    ("voice_unlock_without_nova", {"assist_agents_outside_nova": ["conversation.home_assistant"]}, "high"),
    ("sensitive_entity_exposed", {"exposed_sensitive": {"conversation": [], "cloud.alexa": ["lock.front_door"], "cloud.google_assistant": []}}, "high"),
    ("new_admin_or_token", {"auth_users": SAFE["auth_users"] + [{"id": "u9", "name": "New", "is_admin": True, "active": True, "system": False}]}, "high"),
    ("new_admin_or_token", {"auth_tokens": SAFE["auth_tokens"] + [{"id": "t9", "user_id": "u1", "type": "long_lived_access_token", "client_name": "x", "created": NOW}]}, "high"),
    ("long_lived_token_old", {"auth_tokens": [dict(SAFE["auth_tokens"][0], created=NOW - 91 * DAY)]}, "low"),
    ("failed_logins", {"failed_login": True}, "medium"),
    ("cloud_remote_ui_on", {"cloud_remote_ui": True}, "low"),
    ("addon_exposed_port", {"addons": [dict(SAFE["addons"][0], ports=[22])]}, "high"),
    ("addon_exposed_port", {"addons": [dict(SAFE["addons"][0], slug="a0d7b954_grafana", name="Grafana", ports=[3000])]}, "medium"),
    ("addon_unprotected", {"addons": [dict(SAFE["addons"][0], protected=False)]}, "high"),
    ("webhook_public", {"public_webhooks": ["automation.garage_webhook"]}, "medium"),
    ("trusted_networks_bypass_login", {"trusted_networks_bypass": True}, "medium"),
    ("ip_ban_off", {"http": {"ip_ban_enabled": False, "threshold": -1}}, "medium"),
    ("ip_ban_off", {"http": {"ip_ban_enabled": True, "threshold": -1}}, "low"),
    ("discovered_unconfigured_device", {"discovered_flows": [{"handler": "shelly", "source": "zeroconf", "title": "Shelly Plug"}]}, "low"),
    ("security_update_pending", {"updates": [dict(SAFE["updates"][0], on=True)]}, "medium"),
    ("security_device_offline", {"security_unavailable": {"lock.front_door": NOW - 45 * 60}}, "high"),
]


@pytest.mark.parametrize("check,change,severity", UNSAFE,
                         ids=[f"{c}-{i}" for i, (c, _, _) in enumerate(UNSAFE)])
def test_ha_check_fires(m, ck, check, change, severity):
    facts = dict(SAFE, **change)
    found, skipped = ck.run_checks(facts, _ctx(m), {"ha"})
    mine = [f for f in found if f.check == check]
    assert mine and mine[0].severity == severity
    assert skipped == []
    assert all(f.check == check for f in found), [f.check for f in found]


def test_ha_checks_quiet_on_safe_facts(m, ck):
    found, skipped = ck.run_checks(dict(SAFE), _ctx(m), {"ha"})
    assert found == [] and skipped == []


def test_offline_under_threshold_is_quiet(m, ck):
    facts = dict(SAFE, security_unavailable={"lock.front_door": NOW - 29 * 60})
    found, _ = ck.run_checks(facts, _ctx(m), {"ha"})
    assert found == []


def test_offline_is_an_event(m, ck):
    facts = dict(SAFE, security_unavailable={"lock.front_door": NOW - 45 * 60})
    (f,) = ck.run_checks(facts, _ctx(m), {"ha"})[0]
    assert f.standing is False and f.key == "lock.front_door"


def test_offline_finding_reads_the_same_on_every_run(m, ck, load):
    facts = dict(SAFE, security_unavailable={"lock.front_door": NOW - 45 * 60})
    (a,) = ck.run_checks(facts, _ctx(m), {"ha"})[0]
    (b,) = ck.run_checks(facts, _ctx(m, now=NOW + 300), {"ha"})[0]
    fp = load("security.watch").fingerprint
    assert fp(a) == fp(b)                  # so "Snooze always" holds
    assert "Offline since" in a.detail


def test_running_addon_without_details_is_not_judged(m, ck):
    addon = dict(SAFE["addons"][0], ports=[22], protected=False, info_known=False)
    found, _ = ck.run_checks(dict(SAFE, addons=[addon]), _ctx(m), {"ha"})
    assert found == []


def test_unread_facts_are_not_checked(m, ck):
    facts = dict(SAFE, addons=None, cloud_remote_ui=None)
    found, skipped = ck.run_checks(facts, _ctx(m), {"ha"})
    assert found == []
    assert {c for c, _ in skipped} == {"addon_exposed_port", "addon_unprotected",
                                         "cloud_remote_ui_on"}


def test_one_reader_failing_leaves_others(load, monkeypatch):
    fh = load("security.facts_ha")

    def boom(hass):
        raise RuntimeError("HA changed")
    monkeypatch.setattr(fh, "_read_cloud", boom)
    monkeypatch.setattr(fh, "_read_trusted_networks", lambda hass: False)
    facts = fh.collect_sync(object(), only=("cloud_remote_ui", "trusted_networks_bypass"))
    assert facts == {"cloud_remote_ui": None, "trusted_networks_bypass": False}


@pytest.mark.parametrize("http", [{"ip_ban_enabled": False, "threshold": -1},
                                  {"ip_ban_enabled": True, "threshold": -1}])
def test_ip_ban_fix_points_at_the_network_settings(m, ck, http):
    """Since 2026.10 (Nova's minimum) Home Assistant keeps HTTP settings in
    Settings > System > Network and ignores an http: block in YAML."""
    found, _ = ck.run_checks(dict(SAFE, http=http), _ctx(m), {"ha"})
    (finding,) = [f for f in found if f.check == "ip_ban_off"]
    assert "Settings > System > Network" in finding.fix
    assert "configuration.yaml" not in finding.fix + finding.detail


def test_offline_since_is_in_home_assistant_s_time_zone(m, ck, monkeypatch):
    import datetime as _dt
    import sys
    plus5 = _dt.timezone(_dt.timedelta(hours=5))
    monkeypatch.setattr(sys.modules["homeassistant.util.dt"], "as_local",
                        lambda value: value.astimezone(plus5))
    since = _dt.datetime(2026, 12, 18, 10, 0, tzinfo=_dt.timezone.utc).timestamp()
    facts = dict(SAFE, security_unavailable={"lock.front_door": since})
    (f,) = [x for x in ck.run_checks(facts, _ctx(m, now=since + 3600), {"ha"})[0]
            if x.check == "security_device_offline"]
    assert f.detail.startswith("Offline since 18 Dec, 15:00.")
