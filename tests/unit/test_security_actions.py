"""Security watch, Phase 4: the Trust and Snooze phone buttons. Only an
administrator's tap counts, and only on a button this install sent."""
import pytest

DAY = 86400.0
T0 = 1_000_000.0
SETTINGS = {"security_watch_enabled": True, "security_watch_ha": False,
            "security_watch_radio": False, "security_watch_network": True,
            "security_unknown_grace_minutes": 5}
ADMIN, GUEST = "admin-user", "guest-user"


class FakeDeliver:
    """Records each request and runs the watch's own push, as delivery does."""
    def __init__(self):
        self.requests = []

    async def __call__(self, hass, req, push=None):
        self.requests.append((req, push))
        pushed = list(await push("rid1")) if push else ["phone"]
        return type("Outcome", (), {"pushed": pushed})()


class FakeNotify:
    def __init__(self):
        self.payloads = []

    async def __call__(self, hass, config, payload, **kw):
        self.payloads.append(payload)
        return ["notify.phone"]


def _client(key):
    return {"key": key, "randomized": False, "connected": True, "name": key,
            "maker": None, "integration": "unifi", "vlan": None, "is_guest": False,
            "essid": None, "trusted_by_registry": False}


@pytest.fixture
def setup(load, tmp_path):
    w = load("security.watch")
    inv = load("security.inventory").Inventory(tmp_path / "security.db")
    net = {"router_clients": [_client("k1")], "upnp": None,
           "unifi_port_forwards": [], "router_updates": []}

    async def collect(hass, salt):
        return dict(net)

    async def is_admin(hass, user_id):
        return user_id == ADMIN
    notify = FakeNotify()
    deliver = FakeDeliver()
    watch = w.SecurityWatch(object(), inv, deliver=deliver, collectors={"network": collect},
                            run_in_executor=None, notify=notify, is_admin=is_admin,
                            has_phone=lambda req: True)
    watch._context = lambda hass: {"away": False, "night": False, "people_tracked": 1}
    return watch, net, deliver, notify, inv


async def _new_device_alert(watch, net):
    await watch.run_once(SETTINGS, T0)                      # learns k1
    net["router_clients"] = [_client("k1"), _client("k9")]
    await watch.run_once(SETTINGS, T0 + 60)                 # first sight of k9
    await watch.run_once(SETTINGS, T0 + 400)                # past the grace


def _buttons(notify):
    return [a["action"] for a in notify.payloads[-1]["data"]["actions"]]


async def test_lone_unknown_device_push_has_buttons(setup):
    watch, net, deliver, notify, inv = setup
    await _new_device_alert(watch, net)
    trust, snooze = _buttons(notify)
    token = watch.action_token(inv.salt())
    assert trust == f"NOVA_SEC_TRUST_{token}_k9"
    assert snooze == f"NOVA_SEC_SNOOZE_{token}_k9"
    assert notify.payloads[-1]["title"] == "Nova security"


async def test_trust_tap_from_admin_trusts(setup):
    watch, net, deliver, notify, inv = setup
    await _new_device_alert(watch, net)
    trust, _ = _buttons(notify)
    assert await watch.handle_action(trust, ADMIN, T0 + 500) is True
    assert inv.is_trusted("k9")


async def test_trust_tap_from_non_admin_ignored(setup):
    watch, net, deliver, notify, inv = setup
    await _new_device_alert(watch, net)
    trust, _ = _buttons(notify)
    assert await watch.handle_action(trust, GUEST, T0 + 500) is False
    assert await watch.handle_action(trust, None, T0 + 500) is False
    assert not inv.is_trusted("k9")


async def test_foreign_token_ignored(setup):
    watch, net, deliver, notify, inv = setup
    await _new_device_alert(watch, net)
    assert await watch.handle_action("NOVA_SEC_TRUST_deadbeef_k9", ADMIN, T0 + 500) is False
    assert await watch.handle_action("NOVA_SLEEP_YES_1234", ADMIN, T0 + 500) is False
    assert not inv.is_trusted("k9")


async def test_snooze_hides_for_a_day(setup):
    watch, net, deliver, notify, inv = setup
    await _new_device_alert(watch, net)
    _, snooze = _buttons(notify)
    assert await watch.handle_action(snooze, ADMIN, T0 + 500) is True
    state = inv.finding_state()["unknown_device_joined:k9"]
    assert state["snoozed_until"] == T0 + 500 + DAY


async def test_several_findings_push_without_buttons(setup):
    watch, net, deliver, notify, inv = setup
    await watch.run_once(SETTINGS, T0)
    net["router_clients"] = [_client("k1"), _client("k8"), _client("k9")]
    await watch.run_once(SETTINGS, T0 + 60)
    await watch.run_once(SETTINGS, T0 + 400)
    req, push = deliver.requests[-1]
    assert push is None


async def test_scheduled_run_listens_for_taps_once(load, tmp_path):
    w = load("security.watch")
    inv_mod = load("security.inventory")
    listened, unsubs = [], []

    class Bus:
        def async_listen(self, event, cb):
            listened.append(event)
            return lambda: None
    hass = type("H", (), {"bus": Bus()})()
    resources = type("R", (), {"add_unsub": lambda self, u: unsubs.append(u)})()
    runtime = type("RT", (), {"security_watch": None, "resources": resources})()

    def factory(h):
        return w.SecurityWatch(h, inv_mod.Inventory(tmp_path / "s.db"), deliver=FakeDeliver(),
                               collectors={}, run_in_executor=None)
    await w.scheduled_run(hass, runtime, SETTINGS, T0, factory=factory)
    await w.scheduled_run(hass, runtime, SETTINGS, T0 + 300, factory=factory)
    assert listened == ["mobile_app_notification_action"] and len(unsubs) == 1


async def test_report_view_names_only_for_admins(setup):
    watch, net, deliver, notify, inv = setup
    await _new_device_alert(watch, net)
    from importlib import import_module
    w = import_module(type(watch).__module__)
    admin = w.report_view(watch.last_report, admin=True)
    other = w.report_view(watch.last_report, admin=False)
    (fa,) = admin["findings"]
    (fo,) = other["findings"]
    assert fa["fid"] == "unknown_device_joined:k9" and fa["device_key"] == "k9"
    assert "k9" in fa["title"]
    assert "k9" not in repr(fo) and "fid" not in fo
    assert admin["counts"]["network_devices"] == 2
    assert w.report_view(None, admin=True)["status"] == "first check still running"


async def test_trust_and_snooze_leave_the_report_at_once(setup):
    watch, net, deliver, notify, inv = setup
    await _new_device_alert(watch, net)
    assert [f.device_key for f in watch.last_report.findings] == ["k9"]
    watch.trust_device("k9")
    assert watch.last_report.findings == []
    net["router_clients"] = [_client("k1"), _client("k8")]
    await watch.run_once(SETTINGS, T0 + 800)
    await watch.run_once(SETTINGS, T0 + 1200)
    (finding,) = watch.last_report.findings
    watch.snooze_finding(finding.fid, T0 + 1300)
    assert watch.last_report.findings == []
