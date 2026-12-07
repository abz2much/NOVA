"""Security watch: the final review's findings, one test each. No phone
means no retries, a restart never re-alerts, a source seen later is learned
on its own, and a second router is learned quietly."""
import types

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


# ── The 9.2.0 review's small items ─────────────────────────────────────────

GUEST_ID = "guest-user"


class _Notify:
    """async_send_configured_notifications: each phone gets payload_for(phone)."""
    def __init__(self, phones):
        self.phones, self.sent = phones, {}

    async def __call__(self, hass, config, payload, payload_for=None, **kw):
        for phone in self.phones:
            self.sent[phone] = payload_for(phone) if payload_for else payload
        return list(self.phones)


class _Deliver:
    async def __call__(self, hass, req, push=None):
        pushed = list(await push("rid1")) if push else ["phone"]
        return type("Outcome", (), {"pushed": pushed})()


@pytest.fixture
def network(load, tmp_path):
    """A watch on the network that has just alerted about one new device, k9."""
    w = load("security.watch")
    inv = load("security.inventory").Inventory(tmp_path / "security.db")
    net = {"router_clients": [_client("k1")], "upnp": None,
           "unifi_port_forwards": [], "router_updates": []}

    async def collect(hass, salt):
        return dict(net)

    async def is_admin(hass, user_id):
        return user_id == ADMIN["id"]

    async def admin_phones(hass):
        return ["notify.mobile_app_alex"]
    notify = _Notify(["notify.mobile_app_alex", "notify.mobile_app_kid"])
    watch = w.SecurityWatch(object(), inv, deliver=_Deliver(), collectors={"network": collect},
                            run_in_executor=None, notify=notify, is_admin=is_admin,
                            admin_phones=admin_phones, has_phone=lambda req: True)
    watch._context = lambda hass: {"away": False, "night": False, "people_tracked": 1}

    async def alert():
        settings = dict(SETTINGS, security_watch_ha=False, security_watch_radio=False)
        await watch.run_once(settings, T0)
        net["router_clients"] = [_client("k1"), _client("k9")]
        await watch.run_once(settings, T0 + 60)
        await watch.run_once(settings, T0 + 400)
    return types.SimpleNamespace(watch=watch, inv=inv, notify=notify, alert=alert, w=w)


async def test_buttons_go_only_to_administrators_phones(network):
    """A non-admin's tap is ignored, so their phone gets the words alone."""
    await network.alert()
    admin, kid = (network.notify.sent[p] for p in ("notify.mobile_app_alex",
                                                    "notify.mobile_app_kid"))
    assert len(admin["data"]["actions"]) == 2
    assert "actions" not in kid.get("data", {}) and kid["message"] == admin["message"]


async def test_a_tap_changes_the_report_on_the_event_loop(network):
    """Only the store is touched in the executor; the panel's report is
    changed back on the event loop."""
    import asyncio
    import threading
    await network.alert()
    watch = network.watch
    loop_thread, touched = threading.get_ident(), []

    class Hass:
        async def async_add_executor_job(self, fn, *args):
            return await asyncio.to_thread(fn, *args)
    watch.hass, watch._executor = Hass(), "hass"
    report = watch.last_report
    real = type(report)
    report.__class__ = type("Watched", (real,), {"__setattr__": lambda self, k, v: (
        touched.append(threading.get_ident()), real.__setattr__(self, k, v))})
    token = watch.action_token(network.inv.salt())
    assert await watch.handle_action(f"NOVA_SEC_SNOOZE_{token}_k9", ADMIN["id"], T0 + 500)
    assert await watch.handle_action(f"NOVA_SEC_TRUST_{token}_k9", ADMIN["id"], T0 + 600)
    assert touched and set(touched) == {loop_thread}


def test_only_a_network_device_can_be_trusted(load, tmp_path):
    inv = load("security.inventory").Inventory(tmp_path / "security.db")
    inv.upsert_devices("radio", [{"key": "z1"}], T0)
    assert inv.trust("z1") is False and not inv.is_trusted("z1")


async def test_taps_are_heard_from_setup_on(network, monkeypatch):
    """Before the first five-minute run there is no watch yet; a tap must
    still reach one."""
    w, heard, tasks = network.w, {}, []

    class Bus:
        def async_listen(self, event, cb):
            heard[event] = cb
            return lambda: None

    class Hass:
        bus = Bus()

        def async_create_task(self, coro):
            tasks.append(coro)
    runtime = types.SimpleNamespace(security_watch=None)
    monkeypatch.setattr(w, "_runtime", lambda hass: runtime)
    monkeypatch.setattr(w, "SecurityWatch", lambda hass, inv: network.watch)
    w.async_listen(Hass())
    token = network.watch.action_token(network.inv.salt())
    await network.alert()
    event = types.SimpleNamespace(data={"action": f"NOVA_SEC_TRUST_{token}_k9"},
                                  context=types.SimpleNamespace(user_id=ADMIN["id"]))
    heard["mobile_app_notification_action"](event)
    for coro in tasks:
        await coro
    assert runtime.security_watch is network.watch and network.inv.is_trusted("k9")


def test_exposure_to_cloud_assistants_needs_home_assistant_cloud(load):
    ck = load("security.checks")
    m = load("security.models")
    ctx = m.Ctx(settings={}, now=T0, away=False, night=False, known={})
    exposed = {"exposed_sensitive": {"cloud.alexa": ["lock.front_door"]}}
    for logged_in, fires in ((False, False), (True, True), (None, True)):
        found = ck._cloud_exposed(dict(exposed, cloud_logged_in=logged_in), ctx)
        assert bool(found) is fires, logged_in


async def test_the_ip_ban_check_keeps_its_old_state_and_switch(make, load):
    """The check was named for a proxy but tests IP banning. Its new name
    keeps what was stored and switched off under the old one."""
    w = load("security.watch")
    assert "ip_ban_off" in w.checks_off({"security_checks_off": ["http_proxy_misconfigured"]})
    deliver = FakeDeliver()
    facts = {"auth_users": [ADMIN], "auth_tokens": [], "http": {"ip_ban_enabled": False}}
    watch = make(facts, deliver=deliver)
    await watch.run_once(SETTINGS, T0)                        # first run: one summary
    watch.inventory._run("DELETE FROM security_findings")     # as stored before the rename
    watch.inventory.mark_alerted(["http_proxy_misconfigured:http"], T0)
    watch = make(facts, deliver=deliver)                      # the restart after the update
    await watch.run_once(SETTINGS, T0 + 300)
    assert len(deliver.requests) == 1                         # not alerted again
    assert "ip_ban_off:http" in watch.inventory.finding_state()


async def test_a_snoozed_new_token_comes_back_after_its_day(make):
    """Snoozed before it was sent: the token must not be learned while it
    waits, or it is never mentioned again."""
    deliver = FakeDeliver()
    token = {"id": "t9", "user_id": "u1", "type": "long_lived_access_token",
             "client_name": "Unknown script", "created": T0}
    facts = {"auth_users": [ADMIN], "auth_tokens": [], "failed_login": False}
    watch = make(facts, deliver=deliver)
    await watch.run_once(SETTINGS, T0)
    facts["auth_tokens"] = [token]
    deliver.pushed = False
    await watch.run_once(SETTINGS, T0 + 300)                  # not delivered
    await watch.snooze_finding("new_admin_or_token:token:t9", T0 + 400)
    deliver.pushed = True
    await watch.run_once(SETTINGS, T0 + 4000)                 # snoozed: quiet
    await watch.run_once(SETTINGS, T0 + 400 + DAY + 60)
    assert len(deliver.requests) == 3 and "Unknown script" in deliver.requests[-1].message
