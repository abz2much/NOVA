"""Security watch: the final review's findings, one test each. No phone
means no retries, a restart never re-alerts, a source seen later is learned
on its own, and a second router is learned quietly."""
import pytest

DAY = 86400.0
T0 = 1_000_000.0
SETTINGS = {"security_watch_enabled": True, "security_watch_ha": True,
            "security_watch_radio": True, "security_watch_network": True,
            "security_unknown_grace_minutes": 5}
ADMIN = {"id": "u1", "name": "Alex", "is_admin": True, "active": True, "system": False}


class FakeDeliver:
    def __init__(self, pushed=True):
        self.requests, self.pushed = [], pushed

    async def __call__(self, hass, req, push=None):
        self.requests.append(req)
        return type("Outcome", (), {"pushed": ["phone"] if self.pushed else []})()


def _client(key, integration="fritz"):
    return {"key": key, "randomized": False, "connected": True, "name": key,
            "maker": None, "integration": integration, "vlan": None, "is_guest": False,
            "essid": None, "trusted_by_registry": False}


def _radio(dev_id, protocol):
    return {"id": dev_id, "protocol": protocol, "platform": protocol, "name": dev_id,
            "maker": None, "model": None, "coordinator": False, "sensitive": False}


@pytest.fixture
def make(load, tmp_path):
    w = load("security.watch")
    inv_mod = load("security.inventory")
    path = tmp_path / "security.db"

    def build(facts, deliver=None, phone=True, families=("ha",)):
        async def collect(hass, salt):
            return dict(facts)
        collectors = {f: collect for f in families}
        watch = w.SecurityWatch(object(), inv_mod.Inventory(path), deliver=deliver or FakeDeliver(),
                                collectors=collectors, run_in_executor=None,
                                has_phone=lambda req: phone)
        watch._context = lambda hass: {"away": False, "night": False, "people_tracked": 1}
        return watch
    return build


async def test_no_phone_sends_nothing_and_still_learns(make):
    facts = {"auth_users": [ADMIN], "auth_tokens": []}
    deliver = FakeDeliver(pushed=False)
    watch = make(facts, deliver, phone=False)
    await watch.run_once(SETTINGS, T0)
    facts["auth_users"] = [ADMIN, dict(ADMIN, id="u2", name="Second")]
    for i in range(1, 6):
        await watch.run_once(SETTINGS, T0 + 300 * i)
    assert deliver.requests == []
    assert watch.inventory.known_ids("users") == {"u1", "u2"}


async def test_a_failed_send_waits_an_hour(make):
    facts = {"auth_users": [ADMIN], "auth_tokens": []}
    deliver = FakeDeliver()
    watch = make(facts, deliver)
    await watch.run_once(SETTINGS, T0)
    facts["auth_users"] = [ADMIN, dict(ADMIN, id="u2", name="Second")]
    deliver.pushed = False
    for i in range(1, 7):                                  # 30 minutes of failures
        await watch.run_once(SETTINGS, T0 + 300 * i)
    assert len(deliver.requests) == 2                      # summary, one failed try
    deliver.pushed = True
    await watch.run_once(SETTINGS, T0 + 300 + 3600)
    assert len(deliver.requests) == 3 and "Second" in deliver.requests[-1].message


async def test_restart_does_not_realert_an_event_finding(make):
    facts = {"auth_users": [ADMIN], "auth_tokens": [], "discovered_flows": []}
    deliver = FakeDeliver()
    watch = make(facts, deliver)
    await watch.run_once(SETTINGS, T0)
    facts["discovered_flows"] = [{"handler": "hue", "title": "Hue bridge", "source": "zeroconf"}]
    await watch.run_once(SETTINGS, T0 + 300)
    assert len(deliver.requests) == 2
    after = make(facts, deliver)                           # Home Assistant restarted
    facts["discovered_flows"] = []                         # discovery not back yet
    await after.run_once(SETTINGS, T0 + 1000)
    facts["discovered_flows"] = [{"handler": "hue", "title": "Hue bridge", "source": "zeroconf"}]
    await after.run_once(SETTINGS, T0 + 1300)
    assert len(deliver.requests) == 2


async def test_a_source_seen_later_does_not_swallow_other_changes(make):
    facts = {"auth_users": [ADMIN], "auth_tokens": [], "radio_devices": [], "radio_present": []}
    deliver = FakeDeliver()
    watch = make(facts, deliver, families=("ha", "radio"))
    await watch.run_once(SETTINGS, T0)
    facts["auth_users"] = [ADMIN, dict(ADMIN, id="u9", name="Intruder")]
    facts["radio_devices"] = [_radio("z1", "zigbee"), _radio("z2", "zigbee")]
    facts["radio_present"] = ["zigbee"]
    await watch.run_once(SETTINGS, T0 + 300)
    later = deliver.requests[1:]
    assert len(later) == 1
    assert "Intruder" in later[0].message and "Zigbee" in later[0].message
    assert "z1" not in later[0].message
    assert later[0].urgency == "high"


async def test_a_second_router_is_learned_quietly(make):
    net = {"auth_users": [ADMIN], "auth_tokens": [], "router_clients": [_client("a1")],
           "upnp": None, "unifi_port_forwards": [], "router_updates": []}
    deliver = FakeDeliver()
    watch = make(net, deliver, families=("ha", "network"))
    await watch.run_once(SETTINGS, T0)
    net["router_clients"] = [_client("a1")] + [_client(f"b{i}", "unifi") for i in range(30)]
    for i in range(1, 4):
        await watch.run_once(SETTINGS, T0 + DAY + 300 * i)
    later = deliver.requests[1:]
    assert len(later) == 1 and "New device" not in later[0].message
    assert not [f for f in watch.last_report.findings if f.check == "unknown_device_joined"]
    net["router_clients"].append(_client("b99", "unifi"))
    await watch.run_once(SETTINGS, T0 + DAY + 1200)
    await watch.run_once(SETTINGS, T0 + DAY + 1600)
    assert "New device on your network: b99" in deliver.requests[-1].message


@pytest.mark.parametrize("off", [["cloud_remote_ui_on"], '["cloud_remote_ui_on"]'])
async def test_a_check_switched_off_never_runs(make, off):
    facts = {"auth_users": [ADMIN], "auth_tokens": [], "cloud_remote_ui": True}
    deliver = FakeDeliver()
    watch = make(facts, deliver)
    settings = dict(SETTINGS, security_checks_off=off)
    await watch.run_once(settings, T0)
    await watch.run_once(settings, T0 + 2 * DAY)
    report = watch.last_report
    assert not [f for f in report.findings if f.check == "cloud_remote_ui_on"]
    assert "cloud_remote_ui_on" not in {c for c, _ in report.not_checked}
    assert len(deliver.requests) == 1                      # the summary only


async def test_report_lists_every_check_for_the_settings(make, load):
    w = load("security.watch")
    watch = make({"auth_users": [ADMIN], "auth_tokens": []})
    for view in (w.report_view(None, admin=False),):
        cat = view["catalogue"]
        assert {c["check"] for c in cat} == {c.id for c in load("security.checks").CHECKS}
        assert all(c["family"] in ("ha", "radio", "network") and c["title"] for c in cat)


async def test_the_activity_log_copy_has_no_names(make, load):
    """The push names the device or account for its own
    recipient; the copy every user can read does not."""
    facts = {"auth_users": [ADMIN], "auth_tokens": []}
    deliver = FakeDeliver()
    watch = make(facts, deliver)
    await watch.run_once(SETTINGS, T0)
    facts["auth_users"] = [ADMIN, dict(ADMIN, id="u9", name="Intruder")]
    await watch.run_once(SETTINGS, T0 + 300)
    req = deliver.requests[-1]
    assert "Intruder" in req.message
    assert req.log_message and "Intruder" not in req.log_message
    generic = load("security.checks").GENERIC_TITLES
    assert any(t in req.log_message for t in generic.values())
