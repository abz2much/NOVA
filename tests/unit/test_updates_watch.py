"""Update approvals: which updates count, when Nova tells, the one message
per batch, what an administrator's tap may do, and the restart question.
Off until switched on; every update from the Marketplace and HACS
only; installs and restarts only as the administrator who tapped."""
import types

import pytest

T0 = 1_000_000.0
ADMIN, KID = "u-admin", "u-kid"


def state(eid, on=True, installed="1.0.0", latest="1.1.0", name=None, url=None):
    return types.SimpleNamespace(
        entity_id=eid, state="on" if on else "off",
        attributes={"friendly_name": name or eid.split(".")[1].replace("_", " ").title(),
                    "installed_version": installed, "latest_version": latest,
                    "release_url": url})


class Reg:
    def __init__(self, rows):
        self.rows = rows

    def async_get(self, key):
        return self.rows.get(key)


def registries(*specs):
    """specs: (entity_id, platform, model, unique_id)."""
    entities, devices = {}, {}
    for eid, platform, model, uid in specs:
        entities[eid] = types.SimpleNamespace(platform=platform, device_id=f"d-{eid}",
                                              unique_id=uid)
        devices[f"d-{eid}"] = types.SimpleNamespace(model=model)
    return Reg(entities), Reg(devices)


@pytest.fixture
def w(load):
    return load("updates.watch")


def test_every_update_from_the_two_stores_counts(w):
    ents, devs = registries(
        ("update.demo_lights", "marketplace", "integration", "11"),
        ("update.demo_hacs", "hacs", "integration", "4242"),
        ("update.demo_card", "marketplace", "plugin", "12"),
        ("update.demo_theme", "hacs", "theme", "13"),
        ("update.demo_other", "some_other", "integration", "14"),
        ("update.demo_off", "marketplace", "integration", "15"))
    states = [state("update.demo_lights"), state("update.demo_hacs", installed="2.0.0", latest="2.1.0"),
              state("update.demo_card"), state("update.demo_theme"), state("update.demo_other"),
              state("update.demo_off", on=False)]
    got = w.find_candidates(None, states=states, entities=ents)
    assert [c.entity_id for c in got] == ["update.demo_card", "update.demo_hacs",
                                          "update.demo_lights", "update.demo_theme"]


def test_candidate_key_is_entity_and_latest_version(w):
    ents, devs = registries(("update.demo_hacs", "hacs", "integration", "4242"))
    c = w.find_candidates(None, states=[state("update.demo_hacs", installed="2.0.0", latest="2.1.0",
                                              url="https://example.invalid/r")],
                          entities=ents)[0]
    assert c.key == "update.demo_hacs|2.1.0"
    assert (c.installed, c.latest, c.unique_id, c.platform) == ("2.0.0", "2.1.0", "4242", "hacs")
    assert (c.name, c.release_url) == ("Demo Hacs", "https://example.invalid/r")


@pytest.mark.parametrize("url,expected", [
    ("https://example.invalid/r", "https://example.invalid/r"),
    ("http://example.invalid/r", "http://example.invalid/r"),
    ("javascript:alert(1)", None),
    ("JAVASCRIPT:alert(1)", None),
    ("data:text/html,<script>alert(1)</script>", None),
    ("ftp://example.invalid/r", None),
])
def test_release_url_keeps_only_http_or_https(w, url, expected):
    ents, _ = registries(("update.demo_hacs", "hacs", "integration", "4242"))
    c = w.find_candidates(None, states=[state("update.demo_hacs", url=url)], entities=ents)[0]
    assert c.release_url == expected


def test_an_entity_with_no_registry_entry_is_skipped(w):
    ents, _ = registries(("update.demo_lights", "marketplace", "integration", "11"))
    orphan = state("update.demo_orphan")
    assert [c.entity_id for c in w.find_candidates(None, states=[orphan, state("update.demo_lights")],
                                                   entities=ents)] == ["update.demo_lights"]


def test_setting_is_off_by_default(load):
    assert load("settings_schema").default("update_approvals_enabled") is False


# ── the watcher ────────────────────────────────────────────────────────────
ON = {"update_approvals_enabled": True}
READY = T0 + 301
REPO = "https://github.com/demo/nova"


def cand(w, n, installed="1.0.0", latest="1.1.0", uid=None, url=None, platform="marketplace"):
    return w.Candidate(entity_id=f"update.demo_{n}", name=f"Demo {n.title()}",
                       installed=installed, latest=latest, unique_id=uid or n,
                       platform=platform, release_url=url)


class Deliver:
    def __init__(self):
        self.requests = []

    async def __call__(self, hass, req, push=None):
        self.requests.append(req)
        pushed = await push("r1") if push else []
        return types.SimpleNamespace(pushed=pushed)


class Issues:
    """An issue registry: (domain, issue_id) -> issue."""
    def __init__(self):
        self.issues = {}

    def add(self, domain, issue_id):
        self.issues[(domain, issue_id)] = types.SimpleNamespace(
            domain=domain, issue_id=issue_id, active=True, dismissed_version=None)

    def async_get_issue(self, domain, issue_id):
        return self.issues.get((domain, issue_id))


class Call:
    def __init__(self, domain, service, data, blocking, context):
        self.domain, self.service, self.data = domain, service, data
        self.blocking, self.context = blocking, context


class Services:
    """update.install flips the fake state off and may add a restart repair;
    homeassistant.restart may raise."""
    def __init__(self, s):
        self.s, self.calls, self.fail, self.restart_error = s, [], set(), None

    async def async_call(self, domain, service, data, blocking=False, context=None):
        self.calls.append(Call(domain, service, data, blocking, context))
        if domain == "homeassistant":
            if self.restart_error:
                raise self.restart_error
            return
        eid = data["entity_id"]
        if eid in self.fail:
            raise RuntimeError("download failed")
        c = self.s.current[eid]
        self.s.current[eid] = state(eid, on=False, installed=c.attributes["latest_version"],
                                    latest=c.attributes["latest_version"])
        uid = self.s.uids.get(eid)
        if uid in self.s.restart_for:
            self.s.issues.add("marketplace", f"restart_required_{uid}_tags/v1.1.0")


@pytest.fixture
def setup(w, tmp_path):
    s = types.SimpleNamespace(w=w, candidates=[], deliver=Deliver(), sent=[], summarised=[],
                              logs=[], issues=Issues(), current={}, uids={}, restart_for=set(),
                              phones=["notify.mobile_app_admin"])
    s.services = Services(s)

    def find(hass):
        return list(s.candidates)

    async def notes(hass, entity_id):
        return "## 1.1\nFixes the login loop."

    async def summarise(hass, name, old, new, notes_):
        s.summarised.append((name, new))
        return "Fixes the login loop."

    async def send(payload):
        s.sent.append(payload)
        return list(s.phones)

    async def is_admin(user_id):
        return user_id == ADMIN

    s.watch = w.UpdateWatch(
        None, deliver=s.deliver, send=send, is_admin=is_admin, find=find, notes=notes,
        summarise=summarise, services=s.services, registry=s.issues,
        get_state=lambda eid: s.current.get(eid), repo_url=REPO,
        state_path=tmp_path / "u.json", token="tok00001", log=s.logs.append,
        run_in_executor=None)
    s.watch.started(T0)
    return s


def offer(s, *cands):
    s.candidates = list(cands)
    for c in cands:
        s.current[c.entity_id] = state(c.entity_id, installed=c.installed, latest=c.latest)
        s.uids[c.entity_id] = c.unique_id


def actions(payload):
    return payload.get("data", {}).get("actions", [])


async def test_off_reads_nothing_and_sends_nothing(setup, w):
    def boom(hass):
        raise AssertionError("read while off")
    setup.watch._find = boom
    assert await setup.watch.run_once({"update_approvals_enabled": False}, READY) == []
    assert setup.deliver.requests == []


async def test_waits_five_minutes_after_start_then_sixty_seconds_quiet(setup, w):
    offer(setup, cand(w, "lights"))
    await setup.watch.run_once(ON, T0 + 299)
    assert setup.deliver.requests == []
    setup.watch.note_change(READY)
    await setup.watch.run_once(ON, READY + 59)
    assert setup.deliver.requests == []
    await setup.watch.run_once(ON, READY + 61)
    assert len(setup.deliver.requests) == 1


async def test_one_update_is_one_message_with_install_and_later(setup, w):
    offer(setup, cand(w, "lights"))
    rows = await setup.watch.run_once(ON, READY)
    p = setup.sent[-1]
    assert p["title"] == "Nova: updates"
    assert p["message"] == "Demo Lights 1.0.0 → 1.1.0: Fixes the login loop."
    assert [a["title"] for a in actions(p)] == ["Install now", "Later", "Open Needs you"]
    assert actions(p)[0]["action"].startswith("NOVA_UPDATE_INSTALL_tok00001_")
    assert actions(p)[1]["action"].startswith("NOVA_UPDATE_LATER_tok00001_")
    req = setup.deliver.requests[0]
    assert req.source == "updates" and req.phone_only and req.push == "always"
    assert rows == [{"entity_id": "update.demo_lights", "name": "Demo Lights", "installed": "1.0.0",
                     "latest": "1.1.0", "summary": "Fixes the login loop.", "release_url": None,
                     "key": "update.demo_lights|1.1.0", "unique_id": "lights",
                     "platform": "marketplace"}]
    assert setup.logs == [] or all("Demo" not in line for line in setup.logs)


async def test_three_updates_are_one_message(setup, w):
    offer(setup, cand(w, "a"), cand(w, "b"), cand(w, "c"))
    await setup.watch.run_once(ON, READY)
    assert len(setup.deliver.requests) == 1
    assert setup.sent[-1]["message"] == "3 updates: Demo A 1.1.0, Demo B 1.1.0, Demo C 1.1.0."


async def test_seven_updates_name_five_and_say_two_more(setup, w):
    offer(setup, *[cand(w, n) for n in "abcdefg"])
    await setup.watch.run_once(ON, READY)
    msg = setup.sent[-1]["message"]
    assert msg.startswith("7 updates: Demo A 1.1.0,") and msg.endswith("Demo E 1.1.0 and 2 more.")


async def test_a_told_update_is_not_told_again(setup, w):
    offer(setup, cand(w, "lights"))
    await setup.watch.run_once(ON, READY)
    setup.watch.note_change(READY + 100)
    await setup.watch.run_once(ON, READY + 200)
    assert len(setup.deliver.requests) == 1


async def test_a_newer_version_of_a_told_update_is_told(setup, w):
    offer(setup, cand(w, "lights"))
    await setup.watch.run_once(ON, READY)
    offer(setup, cand(w, "lights", latest="1.2.0"))
    setup.watch.note_change(READY + 100)
    await setup.watch.run_once(ON, READY + 200)
    assert len(setup.deliver.requests) == 2
    assert setup.sent[-1]["message"].startswith("Demo Lights 1.0.0 → 1.2.0")


async def test_each_version_is_summarised_once(setup, w):
    offer(setup, cand(w, "lights"))
    await setup.watch.run_once(ON, READY)
    setup.watch.note_change(READY + 100)
    await setup.watch.run_once(ON, READY + 200)
    assert setup.summarised == [("Demo Lights", "1.1.0")]


async def test_runs_never_overlap(setup, w):
    import asyncio
    release = asyncio.Event()

    async def slow(hass, name, old, new, notes_):
        await release.wait()
        return "Fixes."

    async def executor(fn, *args):
        await asyncio.sleep(0)
        return fn(*args)

    setup.watch._summarise = slow
    setup.watch._io = executor
    offer(setup, cand(w, "lights"))
    first = asyncio.ensure_future(setup.watch.run_once(ON, READY))
    for _ in range(5):
        await asyncio.sleep(0)
    setup.watch.note_change(READY)
    second = asyncio.ensure_future(setup.watch.run_once(ON, READY + 61))
    for _ in range(5):
        await asyncio.sleep(0)
    release.set()
    await asyncio.wait_for(asyncio.gather(first, second), 5)
    assert len(setup.deliver.requests) == 1


async def test_no_admin_phone_means_not_told(setup, w):
    setup.phones = []
    offer(setup, cand(w, "lights"))
    await setup.watch.run_once(ON, READY)
    setup.phones = ["notify.mobile_app_admin"]
    setup.watch.note_change(READY + 100)
    await setup.watch.run_once(ON, READY + 200)
    assert len(setup.deliver.requests) == 2


async def test_a_gone_update_leaves_the_list(setup, w):
    offer(setup, cand(w, "lights"))
    await setup.watch.run_once(ON, READY)
    offer(setup)
    setup.watch.note_change(READY + 100)
    assert await setup.watch.run_once(ON, READY + 200) == []


async def test_told_keys_are_forgotten_after_90_days(setup, w):
    import json
    offer(setup, cand(w, "lights"))
    await setup.watch.run_once(ON, READY)
    offer(setup)
    setup.watch.note_change(READY + 100)
    await setup.watch.run_once(ON, READY + 200)
    setup.watch.note_change(READY + 91 * 86400)
    await setup.watch.run_once(ON, READY + 91 * 86400 + 100)
    told = json.loads(setup.watch._path().read_text())["told"]
    assert told == {}


# ── Install now and Later ──────────────────────────────────────────────────
def button(s, title):
    return next(a["action"] for a in actions(s.sent[-1]) if a["title"] == title)


async def told(s, w, *cands):
    offer(s, *cands)
    await s.watch.run_once(ON, READY)
    return s.sent[-1]


async def test_install_now_from_an_admin_installs_every_update_as_that_admin(setup, w):
    await told(setup, w, cand(w, "a"), cand(w, "b"))
    assert await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    calls = setup.services.calls
    assert [(c.domain, c.service, c.data["entity_id"]) for c in calls] == [
        ("update", "install", "update.demo_a"), ("update", "install", "update.demo_b")]
    assert all(c.context.user_id == ADMIN and c.blocking for c in calls)
    assert setup.sent[-1]["message"] == "Installed: Demo A, Demo B."
    assert setup.watch.rows == []
    assert all("Demo" not in line for line in setup.logs)


async def test_a_non_admin_tap_installs_nothing(setup, w):
    await told(setup, w, cand(w, "a"))
    sent = len(setup.sent)
    assert not await setup.watch.handle_action(button(setup, "Install now"), KID, READY + 10)
    assert setup.services.calls == [] and len(setup.sent) == sent


async def test_a_tap_after_24_hours_is_stale(setup, w):
    await told(setup, w, cand(w, "a"))
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 24 * 3600 + 1)
    assert setup.services.calls == []
    assert setup.sent[-1]["message"] == "Those updates were already handled."


async def test_a_tap_with_another_installs_token_is_ignored(setup, w):
    await told(setup, w, cand(w, "a"))
    action = button(setup, "Install now").replace("tok00001", "tok99999")
    assert not await setup.watch.handle_action(action, ADMIN, READY + 10)
    assert setup.services.calls == []


async def test_a_version_changed_since_the_message_is_skipped_and_listed(setup, w):
    await told(setup, w, cand(w, "lights"))
    setup.current["update.demo_lights"] = state("update.demo_lights", latest="1.2.0")
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert setup.services.calls == []
    assert setup.sent[-1]["message"] == "Changed, see Needs you: Demo Lights."


async def test_one_failure_does_not_stop_the_rest(setup, w):
    await told(setup, w, cand(w, "a"), cand(w, "b"))
    setup.services.fail.add("update.demo_a")
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert len(setup.services.calls) == 2
    assert setup.sent[-1]["message"] == (
        "Installed: Demo B. Failed: Demo A (RuntimeError (details are in the Home Assistant log)).")
    assert [r["entity_id"] for r in setup.watch.rows] == ["update.demo_a"]


async def test_novas_own_update_goes_last(setup, w):
    nova = cand(w, "a_nova", url=REPO.upper() + "/releases/tag/v9.15.0")
    await told(setup, w, nova, cand(w, "b"), cand(w, "c"))
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert [c.data["entity_id"] for c in setup.services.calls] == [
        "update.demo_b", "update.demo_c", "update.demo_a_nova"]


async def test_the_restart_repair_of_an_install_is_recorded(setup, w):
    import json
    setup.restart_for.add("4242")
    await told(setup, w, cand(w, "lights", uid="4242"))
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    installed = json.loads(setup.watch._path().read_text())["installed"]
    assert list(installed) == ["marketplace|restart_required_4242_tags/v1.1.0"]
    assert installed["marketplace|restart_required_4242_tags/v1.1.0"]["name"] == "Demo Lights"


async def test_a_restart_repair_of_another_repository_is_not_recorded(setup, w):
    import json
    setup.issues.add("marketplace", "restart_required_42_tags/v2.0.0")   # 42 is not 4242
    await told(setup, w, cand(w, "lights", uid="4"))
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert json.loads(setup.watch._path().read_text())["installed"] == {}


async def test_later_leaves_the_updates_waiting_and_never_asks_again(setup, w):
    await told(setup, w, cand(w, "lights"))
    assert await setup.watch.handle_action(button(setup, "Later"), ADMIN, READY + 10)
    assert setup.services.calls == []
    assert setup.sent[-1]["message"] == "Left in Needs you."
    setup.watch.note_change(READY + 100)
    rows = await setup.watch.run_once(ON, READY + 200)
    assert [r["entity_id"] for r in rows] == ["update.demo_lights"]
    assert len(setup.deliver.requests) == 1


# ── the restart question ───────────────────────────────────────────────────
async def installed_needing_restart(s, w):
    s.restart_for.add("4242")
    await told(s, w, cand(w, "lights", uid="4242"))
    await s.watch.handle_action(button(s, "Install now"), ADMIN, READY + 10)


async def test_an_install_that_needs_a_restart_sends_one_restart_question(setup, w):
    await installed_needing_restart(setup, w)
    p = setup.sent[-1]
    assert p["message"] == "Restart Home Assistant to finish Demo Lights?"
    assert [a["title"] for a in actions(p)] == ["Restart now", "Later", "Open Needs you"]
    assert actions(p)[0]["action"].startswith("NOVA_UPDATE_RESTART_tok00001_")
    assert actions(p)[1]["action"].startswith("NOVA_UPDATE_WAIT_tok00001_")
    assert setup.sent[-2]["message"] == "Installed: Demo Lights."
    assert not any(c.domain == "homeassistant" for c in setup.services.calls)


async def test_an_install_with_no_restart_repair_sends_no_restart_question(setup, w):
    await told(setup, w, cand(w, "lights"))
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert setup.sent[-1]["message"] == "Installed: Demo Lights."


async def test_restart_now_from_an_admin_restarts_as_that_admin(setup, w):
    await installed_needing_restart(setup, w)
    assert await setup.watch.handle_action(button(setup, "Restart now"), ADMIN, READY + 20)
    call = setup.services.calls[-1]
    assert (call.domain, call.service, call.blocking, call.context.user_id) == (
        "homeassistant", "restart", True, ADMIN)
    assert setup.sent[-1]["message"] == "Restarting Home Assistant if its configuration check passes."


async def test_restart_now_from_a_non_admin_does_nothing(setup, w):
    await installed_needing_restart(setup, w)
    assert not await setup.watch.handle_action(button(setup, "Restart now"), KID, READY + 20)
    assert not any(c.domain == "homeassistant" for c in setup.services.calls)


async def test_a_refused_restart_says_why_and_does_not_claim_it_restarted(setup, w):
    await installed_needing_restart(setup, w)
    setup.services.restart_error = RuntimeError("Config invalid: bad.yaml line 3\nmore detail")
    await setup.watch.handle_action(button(setup, "Restart now"), ADMIN, READY + 20)
    # Not a Home Assistant error here (no HA in unit tests): its text stays in the
    # log. Home Assistant's own refusal text is checked in the integration test.
    assert setup.sent[-1]["message"] == \
        "Home Assistant did not restart: RuntimeError (details are in the Home Assistant log)"
    assert setup.watch.pending_restart() == ["Demo Lights"]


async def test_restart_now_after_the_restart_already_happened_is_stale(setup, w):
    await installed_needing_restart(setup, w)
    setup.issues.issues.clear()                     # the restart cleared the repair
    action = button(setup, "Restart now")
    await setup.watch.handle_action(action, ADMIN, READY + 20)
    assert not any(c.domain == "homeassistant" for c in setup.services.calls)
    assert setup.sent[-1]["message"] == "Nothing waits for a restart."


async def test_later_on_the_restart_never_asks_again(setup, w):
    await installed_needing_restart(setup, w)
    asked = len(setup.sent)
    await setup.watch.handle_action(button(setup, "Later"), ADMIN, READY + 20)
    assert setup.sent[-1]["message"] == "The restart waits in Needs you."
    setup.watch.note_change(READY + 100)
    await setup.watch.run_once(ON, READY + 200)
    assert len(setup.sent) == asked + 1
    assert setup.watch.pending_restart() == ["Demo Lights"]


async def test_a_restart_repair_from_a_hand_install_never_raises_the_question(setup, w):
    setup.issues.add("marketplace", "restart_required_77_tags/v3.0.0")   # installed by hand
    await told(setup, w, cand(w, "lights"))
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert setup.sent[-1]["message"] == "Installed: Demo Lights."
    assert setup.watch.pending_restart() == []


async def test_restart_from_the_panel(setup, w):
    await installed_needing_restart(setup, w)
    assert await setup.watch.restart(KID) == "refused"
    assert await setup.watch.restart(ADMIN) == "restarting"
    setup.issues.issues.clear()
    assert await setup.watch.restart(ADMIN) == "stale"


async def test_a_gone_restart_repair_is_forgotten(setup, w):
    import json
    await installed_needing_restart(setup, w)
    setup.issues.issues.clear()
    setup.watch.note_change(READY + 100)
    await setup.watch.run_once(ON, READY + 200)
    assert json.loads(setup.watch._path().read_text())["installed"] == {}


async def test_restart_after_a_nova_reload_still_finds_the_waiting_restart(setup, w):
    await installed_needing_restart(setup, w)
    setup.watch._installed = {}                     # a fresh watcher after a reload
    assert await setup.watch.restart(ADMIN) == "restarting"


async def test_the_panel_list_reads_the_waiting_restart_after_a_reload(setup, w):
    await installed_needing_restart(setup, w)
    setup.watch._installed = {}
    assert await setup.watch.panel() == {"updates": [], "restart": ["Demo Lights"]}


# ── final review fixes ─────────────────────────────────────────────────────
async def test_a_version_that_changes_during_the_batch_is_skipped(setup, w):
    await told(setup, w, cand(w, "a"), cand(w, "b"))
    real = setup.services.async_call

    async def store_refreshes(domain, service, data, blocking=False, context=None):
        await real(domain, service, data, blocking, context)
        if data.get("entity_id") == "update.demo_a":     # b gets a newer version meanwhile
            setup.current["update.demo_b"] = state("update.demo_b", latest="1.2.0")
    setup.services.async_call = store_refreshes
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert [c.data["entity_id"] for c in setup.services.calls] == ["update.demo_a"]
    assert setup.sent[-1]["message"] == "Installed: Demo A. Changed, see Needs you: Demo B."


async def test_the_shown_version_is_asked_for_when_the_store_allows_it(setup, w):
    await told(setup, w, cand(w, "a"))
    setup.current["update.demo_a"].attributes["supported_features"] = 23
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert setup.services.calls[0].data == {"entity_id": "update.demo_a", "version": "1.1.0"}


async def test_without_specific_versions_no_version_is_sent(setup, w):
    await told(setup, w, cand(w, "a"))
    setup.current["update.demo_a"].attributes["supported_features"] = 1
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert setup.services.calls[0].data == {"entity_id": "update.demo_a"}


async def test_no_message_claims_a_restart_that_was_refused(setup, w):
    await installed_needing_restart(setup, w)
    before = len(setup.sent)
    setup.services.restart_error = RuntimeError("Config invalid")
    await setup.watch.handle_action(button(setup, "Restart now"), ADMIN, READY + 20)
    said = [p["message"] for p in setup.sent[before:]]
    assert said[0] == "Restarting Home Assistant if its configuration check passes."
    assert "Restarting Home Assistant." not in said
    assert said[-1].startswith("Home Assistant did not restart: ")


async def test_the_repairs_watcher_sees_each_restart_repair_as_soon_as_it_is_made(setup, w):
    setup.restart_for.add("4242")
    await told(setup, w, cand(w, "a", uid="4242"), cand(w, "b"))
    seen = []
    real = setup.services.async_call

    async def watch_between(domain, service, data, blocking=False, context=None):
        if data.get("entity_id") == "update.demo_b":     # a repairs run during the second install
            seen.append(setup.watch.installed_keys())
        await real(domain, service, data, blocking, context)
    setup.services.async_call = watch_between
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert seen == [{"marketplace|restart_required_4242_tags/v1.1.0"}]


async def test_the_repair_its_own_install_made_is_recorded_not_an_older_one(setup, w):
    import json
    setup.issues.add("marketplace", "restart_required_4242_tags/v1.0.0")   # an earlier hand install
    setup.restart_for.add("4242")
    await told(setup, w, cand(w, "lights", uid="4242"))
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    installed = json.loads(setup.watch._path().read_text())["installed"]
    assert list(installed) == ["marketplace|restart_required_4242_tags/v1.1.0"]


# ── deferred minors, fixed in 9.16.1 ───────────────────────────────────────
async def test_an_install_that_takes_too_long_keeps_running_and_says_so(setup, w, monkeypatch):
    import asyncio
    monkeypatch.setattr(w, "INSTALL_WAIT", 0.01)
    gate = asyncio.Event()
    real = setup.services.async_call

    async def call(domain, service, data, blocking=False, context=None):
        if data.get("entity_id") == "update.demo_a":
            await gate.wait()
        return await real(domain, service, data, blocking, context)
    setup.services.async_call = call
    await told(setup, w, cand(w, "a"), cand(w, "b"))
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert setup.sent[-1]["message"] == \
        "Installed: Demo B. Still installing, see Needs you: Demo A."
    assert [r["entity_id"] for r in setup.watch.rows] == ["update.demo_a"]
    gate.set()                         # Home Assistant finishes on its own, not cancelled
    for _ in range(3):
        await asyncio.sleep(0)
    assert setup.current["update.demo_a"].state == "off"


async def test_needs_you_lists_saved_updates_before_the_first_run_after_a_restart(setup, w):
    await told(setup, w, cand(w, "a"), cand(w, "b"))
    setup.current["update.demo_b"] = state("update.demo_b", on=False)   # installed by hand
    fresh = w.UpdateWatch(None, get_state=lambda eid: setup.current.get(eid),
                          registry=setup.issues, state_path=setup.watch._state_path,
                          run_in_executor=None)
    fresh.started(READY + 500)
    await fresh.run_once(ON, READY + 510)        # inside the 5 minutes: no run yet
    got = await fresh.panel()
    assert [r["entity_id"] for r in got["updates"]] == ["update.demo_a"]


async def test_switched_off_needs_you_shows_no_saved_updates(setup, w):
    await told(setup, w, cand(w, "a"))
    fresh = w.UpdateWatch(None, get_state=lambda eid: setup.current.get(eid),
                          registry=setup.issues, state_path=setup.watch._state_path,
                          run_in_executor=None)
    await fresh.run_once({"update_approvals_enabled": False}, READY + 510)
    assert (await fresh.panel())["updates"] == []


async def test_a_restart_button_relabelled_as_install_does_nothing(setup, w):
    await installed_needing_restart(setup, w)
    as_install = button(setup, "Restart now").replace("_RESTART_", "_INSTALL_")
    await setup.watch.handle_action(as_install, ADMIN, READY + 20)
    assert setup.sent[-1]["message"] == "Those updates were already handled."


async def test_an_install_button_relabelled_as_restart_never_restarts(setup, w):
    await installed_needing_restart(setup, w)          # a restart is waiting
    offer(setup, cand(w, "b"))
    setup.watch.note_change(READY + 30)
    await setup.watch.run_once(ON, READY + 100)
    as_restart = button(setup, "Install now").replace("_INSTALL_", "_RESTART_")
    await setup.watch.handle_action(as_restart, ADMIN, READY + 110)
    assert not any(c.domain == "homeassistant" for c in setup.services.calls)
    assert setup.sent[-1]["message"] == "Those updates were already handled."


async def test_novas_own_update_goes_last_when_it_tracks_commits(setup, w):
    nova = cand(w, "a_nova", url=REPO)        # the store links the repository itself
    await told(setup, w, nova, cand(w, "b"))
    await setup.watch.handle_action(button(setup, "Install now"), ADMIN, READY + 10)
    assert [c.data["entity_id"] for c in setup.services.calls] == [
        "update.demo_b", "update.demo_a_nova"]
