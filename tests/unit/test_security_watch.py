"""Security watch: one run. Quiet first run with one summary, alerts once,
standing findings daily, held messages retried, always phone only."""
import pytest

DAY = 86400.0
T0 = 1_000_000.0
SETTINGS = {"security_watch_enabled": True, "security_watch_ha": True,
            "security_watch_radio": True, "security_watch_network": True,
            "security_token_age_days": 90, "security_offline_minutes": 30,
            "security_unknown_grace_minutes": 5}

ADMIN = {"id": "u1", "name": "Alex", "is_admin": True, "active": True, "system": False}


class FakeDeliver:
    """Records each request; `held` makes the next deliveries push nowhere."""
    def __init__(self):
        self.requests, self.held = [], 0

    async def __call__(self, hass, req, push=None):
        self.requests.append(req)
        pushed = [] if self.held > 0 else ["phone"]
        self.held = max(0, self.held - 1)
        return type("Outcome", (), {"pushed": pushed})()


@pytest.fixture
def setup(load, tmp_path):
    w = load("security.watch")
    inv = load("security.inventory").Inventory(tmp_path / "security.db")
    facts = {"auth_users": [ADMIN], "auth_tokens": [], "failed_login": False}
    deliver = FakeDeliver()

    async def collect(hass, salt):
        return dict(facts)

    watch = w.SecurityWatch(object(), inv, deliver=deliver, collectors={"ha": collect},
                            run_in_executor=None, has_phone=lambda req: True)
    # Daytime, someone home: real quiet hours would follow the wall clock.
    watch._context = lambda hass: {"away": False, "night": False, "people_tracked": 1}
    return watch, facts, deliver


async def test_first_run_sends_one_summary_only(setup):
    watch, facts, deliver = setup
    facts["failed_login"] = True
    report = await watch.run_once(SETTINGS, T0)
    assert report.quiet is True
    (req,) = deliver.requests
    assert req.urgency == "low" and "security watch is on" in req.message
    assert "1 thing" in req.message
    await watch.run_once(SETTINGS, T0 + 300)
    assert len(deliver.requests) == 1      # the standing finding was in the summary


async def test_new_admin_after_bootstrap_alerts_once(setup):
    watch, facts, deliver = setup
    await watch.run_once(SETTINGS, T0)
    facts["auth_users"] = [ADMIN, dict(ADMIN, id="u2", name="Stranger")]
    await watch.run_once(SETTINGS, T0 + 300)
    await watch.run_once(SETTINGS, T0 + 600)
    assert len(deliver.requests) == 2
    assert "Stranger" in deliver.requests[1].message
    assert deliver.requests[1].urgency == "high"


async def test_standing_realerts_after_a_day(setup):
    watch, facts, deliver = setup
    await watch.run_once(SETTINGS, T0)
    facts["failed_login"] = False
    await watch.run_once(SETTINGS, T0 + 300)           # resolved
    facts["cloud_remote_ui"] = True
    await watch.run_once(SETTINGS, T0 + 600)           # new standing finding
    await watch.run_once(SETTINGS, T0 + 600 + DAY - 1)
    await watch.run_once(SETTINGS, T0 + 600 + DAY)
    titles = [r.message for r in deliver.requests[1:]]
    assert len(titles) == 2 and all("internet" in t for t in titles)


async def test_held_message_is_retried_once(setup):
    watch, facts, deliver = setup
    await watch.run_once(SETTINGS, T0)
    facts["auth_users"] = [ADMIN, dict(ADMIN, id="u2", name="Stranger")]
    deliver.held = 1
    await watch.run_once(SETTINGS, T0 + 300)           # held: no phone took it
    await watch.run_once(SETTINGS, T0 + 600)           # waits an hour
    await watch.run_once(SETTINGS, T0 + 300 + 3600)    # delivered
    await watch.run_once(SETTINGS, T0 + 600 + 3600)    # nothing new
    assert [("Stranger" in r.message) for r in deliver.requests[1:]] == [True, True]


async def test_alert_is_phone_only(setup):
    watch, facts, deliver = setup
    await watch.run_once(SETTINGS, T0)
    facts["failed_login"] = False
    facts["trusted_networks_bypass"] = True
    await watch.run_once(SETTINGS, T0 + 300)
    req = deliver.requests[-1]
    assert req.source == "security" and req.phone_only is True and req.push == "always"
    assert deliver.requests[0].phone_only is True


async def test_master_off_runs_nothing(setup):
    watch, facts, deliver = setup
    report = await watch.run_once(dict(SETTINGS, security_watch_enabled=False), T0)
    assert deliver.requests == [] and report.findings == []
    assert watch.last_report is None


async def test_family_switched_off_is_not_collected(setup, load):
    watch, facts, deliver = setup
    report = await watch.run_once(dict(SETTINGS, security_watch_ha=False), T0)
    assert report.findings == [] and report.not_checked == []


async def test_report_lists_checks_not_run(setup):
    watch, facts, deliver = setup
    report = await watch.run_once(SETTINGS, T0)
    assert ("addon_exposed_port", "addons") in report.not_checked
    assert watch.last_report is report


async def test_scheduled_run_builds_the_watch_once(load, tmp_path):
    w = load("security.watch")
    inv_mod = load("security.inventory")
    runtime = type("RT", (), {"security_watch": None})()
    built = []

    def factory(hass):
        built.append(1)
        return w.SecurityWatch(hass, inv_mod.Inventory(tmp_path / "s.db"),
                               deliver=FakeDeliver(), collectors={}, run_in_executor=None)
    await w.scheduled_run(object(), runtime, SETTINGS, T0, factory=factory)
    await w.scheduled_run(object(), runtime, SETTINGS, T0 + 300, factory=factory)
    assert built == [1] and runtime.security_watch.last_report is not None


async def test_scheduled_run_without_runtime_does_nothing(load):
    w = load("security.watch")
    assert await w.scheduled_run(object(), None, SETTINGS, T0) is None


def _radio_dev(dev_id, protocol):
    return {"id": dev_id, "protocol": protocol, "platform": protocol, "name": dev_id,
            "maker": None, "model": None, "coordinator": False, "sensitive": False}


async def test_a_protocol_added_later_is_learned_quietly(setup):
    watch, facts, deliver = setup
    collect_ha = watch._collectors["ha"]
    radio = {"radio_devices": [_radio_dev("z1", "zigbee")], "radio_present": ["zigbee"]}

    async def collect_radio(hass, salt):
        return dict(radio)
    watch._collectors["radio"] = collect_radio
    await watch.run_once(SETTINGS, T0)                      # learns accounts and zigbee
    radio["radio_devices"] = [_radio_dev("z1", "zigbee")] + [
        _radio_dev(f"m{i}", "matter") for i in range(5)]
    radio["radio_present"] = ["zigbee", "matter"]
    await watch.run_once(SETTINGS, T0 + 300)                # matter learned: summary only
    radio["radio_devices"].append(_radio_dev("m9", "matter"))
    await watch.run_once(SETTINGS, T0 + 600)                # one genuinely new device
    messages = [r.message for r in deliver.requests]
    assert len(messages) == 3
    assert "now also watching Matter" in messages[1]
    assert "m9" in messages[2] and "m0" not in messages[2]


async def test_context_comes_from_the_context_reader(setup, load):
    watch, facts, deliver = setup
    w = load("security.watch")
    watch._context = lambda hass: {"away": True, "night": False}
    report = await watch.run_once(SETTINGS, T0)
    assert watch.last_ctx.away is True


def _client(key, name=None):
    return {"key": key, "randomized": False, "connected": True, "name": name or key,
            "maker": None, "integration": "unifi", "vlan": None, "is_guest": False,
            "essid": None, "trusted_by_registry": False}


@pytest.fixture
def router_setup(setup):
    watch, facts, deliver = setup
    net = {"router_clients": [_client("k1"), _client("k2")], "upnp": None,
           "unifi_port_forwards": [], "router_updates": []}

    async def collect_net(hass, salt):
        return dict(net)
    watch._collectors["network"] = collect_net
    watch._context = lambda hass: {"away": False, "night": False, "people_tracked": 1}
    return watch, net, deliver


async def test_unknown_device_alerts_after_grace(router_setup):
    watch, net, deliver = router_setup
    await watch.run_once(SETTINGS, T0)                       # learns k1, k2
    net["router_clients"] = net["router_clients"] + [_client("k3", "Visitor phone")]
    await watch.run_once(SETTINGS, T0 + 60)                  # inside the 5-minute grace
    assert len(deliver.requests) == 1
    await watch.run_once(SETTINGS, T0 + 400)
    await watch.run_once(SETTINGS, T0 + 700)
    assert len(deliver.requests) == 2 and "Visitor phone" in deliver.requests[1].message


async def test_source_back_after_absence_is_quiet(router_setup):
    watch, net, deliver = router_setup
    await watch.run_once(SETTINGS, T0)
    clients = net["router_clients"]
    net["router_clients"] = None                             # router integration removed
    for i in range(1, 4):
        await watch.run_once(SETTINGS, T0 + i * DAY)
    net["router_clients"] = clients                          # and added back
    await watch.run_once(SETTINGS, T0 + 4 * DAY)
    await watch.run_once(SETTINGS, T0 + 4 * DAY + 600)
    assert len(deliver.requests) == 1


async def test_public_ip_change_is_remembered(router_setup):
    watch, net, deliver = router_setup
    net["upnp"] = {"enabled": None, "public_ip_key": "ip1", "port_mappings": 1}
    await watch.run_once(SETTINGS, T0)
    await watch.run_once(SETTINGS, T0 + 300)
    net["upnp"] = {"enabled": None, "public_ip_key": "ip2", "port_mappings": 1}
    await watch.run_once(SETTINGS, T0 + 600)
    await watch.run_once(SETTINGS, T0 + 900)
    assert [("address changed" in r.message) for r in deliver.requests] == [False, True]


async def test_offline_since_survives_a_restart(setup, load):
    watch, facts, deliver = setup
    facts["security_unavailable"] = {"lock.front_door": T0 - 3 * DAY}
    await watch.run_once(SETTINGS, T0)
    # Home Assistant restarted: its own last_changed now says "just now".
    w = load("security.watch")
    again = w.SecurityWatch(object(), watch.inventory, deliver=deliver,
                            collectors=watch._collectors, run_in_executor=None,
                            has_phone=lambda req: True)
    again._context = watch._context
    facts["security_unavailable"] = {"lock.front_door": T0 + 600}
    report = await again.run_once(SETTINGS, T0 + 600)
    (f,) = [x for x in report.findings if x.check == "security_device_offline"]
    assert "Offline since" in f.detail
    first = load("security.checks")._offline(
        {"security_unavailable": {"lock.front_door": T0 - 3 * DAY}}, again.last_ctx)[0]
    assert f.detail == first.detail


async def test_offline_since_is_forgotten_when_the_device_is_back(setup):
    watch, facts, deliver = setup
    facts["security_unavailable"] = {"lock.front_door": T0 - 3 * DAY}
    await watch.run_once(SETTINGS, T0)
    facts["security_unavailable"] = {}
    await watch.run_once(SETTINGS, T0 + 300)
    facts["security_unavailable"] = {"lock.front_door": T0 + 600}
    report = await watch.run_once(SETTINGS, T0 + 600)
    assert not [x for x in report.findings if x.check == "security_device_offline"]


async def test_a_failed_offline_reader_does_not_stop_the_run(setup):
    watch, facts, deliver = setup
    facts["security_unavailable"] = None                     # the reader raised
    report = await watch.run_once(SETTINGS, T0)
    assert not [x for x in report.findings if x.check == "security_device_offline"]


@pytest.mark.parametrize("stored", ["null", "[]", '"x"'])
async def test_a_damaged_offline_record_does_not_stop_the_run(setup, stored):
    watch, facts, deliver = setup
    watch.inventory.set_meta("offline_since", stored)
    facts["security_unavailable"] = {"lock.front_door": T0 - 3 * DAY}
    report = await watch.run_once(SETTINGS, T0)
    assert [x for x in report.findings if x.check == "security_device_offline"]


async def test_offline_since_is_forgotten_while_the_watch_is_off(setup):
    watch, facts, deliver = setup
    facts["security_unavailable"] = {"lock.front_door": T0 - 3 * DAY}
    await watch.run_once(SETTINGS, T0)
    await watch.run_once({**SETTINGS, "security_watch_enabled": False}, T0 + 300)
    facts["security_unavailable"] = {"lock.front_door": T0 + 600}
    report = await watch.run_once(SETTINGS, T0 + 600)
    assert not [x for x in report.findings if x.check == "security_device_offline"]
