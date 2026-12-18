"""The repairs watcher: when it runs, the one message per run, and what an
administrator's tap may do. Off until switched on; admins only; Approve only
for allow-listed fixes; no Ignore on a fixable repair; stale taps do nothing."""
import types

import pytest

T0 = 1_000_000.0
ON = {"repairs_watch_enabled": True}
ADMIN, KID = "u-admin", "u-kid"


def issue(domain="hue", issue_id="i1", fixable=False, key="old_option", data=None,
          placeholders=None):
    return types.SimpleNamespace(
        domain=domain, issue_id=issue_id, is_fixable=fixable, translation_key=key,
        translation_placeholders=placeholders or {"name": "Hall"}, data=data or {},
        dismissed_version=None, active=True, issue_domain=None)


class Registry:
    def __init__(self, *items):
        self.issues = {(i.domain, i.issue_id): i for i in items}

    def async_get_issue(self, domain, issue_id):
        return self.issues.get((domain, issue_id))

    def async_ignore(self, domain, issue_id, ignore):
        self.issues[(domain, issue_id)].dismissed_version = "2026.12" if ignore else None


class Deliver:
    def __init__(self):
        self.requests, self.payloads = [], []

    async def __call__(self, hass, req, push=None):
        self.requests.append(req)
        pushed = await push("r1") if push else []
        return types.SimpleNamespace(pushed=pushed)


class Flows:
    def __init__(self):
        self.calls = []

    async def options(self, hass, issue_, entry, *, manager=None):
        self.calls.append(("options", issue_.issue_id))
        return list(entry.options)

    async def run(self, hass, issue_, entry, option, *, manager=None):
        self.calls.append(("run", issue_.issue_id, option))
        return "fixed"


@pytest.fixture
def setup(load, tmp_path):
    w = load("repairs.watch")
    k = load("repairs.kinds")
    ex = load("repairs.explain")
    rn = load("repairs.renames")
    registry, deliver, flows, sent, researched, logs = Registry(), Deliver(), Flows(), [], [], []

    async def send(payload):
        sent.append(payload)
        return ["notify.mobile_app_admin"]

    async def is_admin(user_id):
        return user_id == ADMIN

    async def research(hass, title_tpl, desc_tpl):
        researched.append(title_tpl)
        return "{name} uses an option that was removed. Remove it from its settings."

    async def templates(hass, domain, key, language):
        return f"{domain} {key} for {{name}}", "Details for {name}."

    watch = w.RepairsWatch(
        None, deliver=deliver, send=send, is_admin=is_admin, registry=registry,
        research=research, templates=templates, store=ex.ExplanationStore(tmp_path / "r.json"),
        renames=rn.RenameStore(tmp_path / "n.json"), state_path=tmp_path / "s.json",
        allow={"spook|unused_label": k.AllowEntry("m", "MenuFlow", ("remove", "ignore"))},
        flows=flows, token="tok00001", log=logs.append, language="en", run_in_executor=None,
        skip=lambda: set())
    watch.started(T0)
    s = types.SimpleNamespace(w=w, watch=watch, registry=registry, deliver=deliver,
                              flows=flows, sent=sent, researched=researched, logs=logs)
    return s


READY = T0 + 301


def actions(payload):
    return payload.get("data", {}).get("actions", [])


async def test_off_runs_nothing(setup):
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once({"repairs_watch_enabled": False}, READY)
    assert setup.deliver.requests == []


async def test_waits_after_start_and_after_change(setup):
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once(ON, T0 + 299)
    assert setup.deliver.requests == []
    setup.watch.note_change(READY)
    await setup.watch.run_once(ON, READY + 59)
    assert setup.deliver.requests == []
    await setup.watch.run_once(ON, READY + 61)
    assert len(setup.deliver.requests) == 1


@pytest.mark.parametrize("item,titles", [
    (issue(domain="spook", key="unused_label", fixable=True), ["Remove", "Keep it", "Open Repairs"]),
    (issue(fixable=False), ["Ignore", "Open Repairs"]),
    (issue(fixable=True), ["Open Repairs"]),
])
async def test_one_new_repair_gets_its_buttons(setup, item, titles):
    setup.registry.issues = Registry(item).issues
    await setup.watch.run_once(ON, READY)
    assert [a["title"] for a in actions(setup.sent[0])] == titles


async def test_burst_sends_one_summary(setup):
    setup.registry.issues = Registry(*[issue(issue_id=f"i{n}") for n in range(7)]).issues
    await setup.watch.run_once(ON, READY)
    assert len(setup.deliver.requests) == 1 and len(setup.sent) == 1
    assert "7 new repairs" in setup.sent[0]["message"] and "and 2 more" in setup.sent[0]["message"]
    assert [a.get("uri") for a in actions(setup.sent[0])] == ["/nova/needs-you"]


async def test_reported_repair_is_not_sent_again(setup):
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once(ON, READY)
    setup.watch.note_change(READY + 100)
    await setup.watch.run_once(ON, READY + 200)
    assert len(setup.deliver.requests) == 1


async def test_repair_open_past_90_days_is_not_sent_again(setup):
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once(ON, READY)
    later = READY + 100 * 86400
    setup.watch.note_change(later - 100)
    await setup.watch.run_once(ON, later)
    assert len(setup.deliver.requests) == 1


async def test_repair_is_sent_again_when_its_data_changes(setup):
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once(ON, READY)
    setup.registry.issues = Registry(issue(placeholders={"name": "Porch"})).issues
    setup.watch.note_change(READY + 100)
    await setup.watch.run_once(ON, READY + 200)
    assert len(setup.deliver.requests) == 2


async def test_reuses_explanation_without_ai(setup):
    setup.registry.issues = Registry(issue(issue_id="a"), issue(issue_id="b")).issues
    await setup.watch.run_once(ON, READY)
    assert len(setup.researched) == 1
    rows = await setup.watch.run_once(ON, READY + 1000)
    assert len(setup.researched) == 1
    assert rows[0]["explanation"].startswith("Hall uses an option")


async def test_message_goes_to_admins_only(setup):
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once(ON, READY)
    req = setup.deliver.requests[0]
    assert req.phone_only is True and setup.sent      # pushed only through send_to_admins


async def _sent_ref(setup, item):
    setup.registry.issues = Registry(item).issues
    await setup.watch.run_once(ON, READY)
    return actions(setup.sent[0])


async def test_approve_tap_runs_the_listed_fix(setup):
    acts = await _sent_ref(setup, issue(domain="spook", key="unused_label", fixable=True))
    assert await setup.watch.handle_action(acts[0]["action"], ADMIN, READY + 10) is True
    assert ("run", "i1", "remove") in setup.flows.calls


async def test_non_admin_tap_is_ignored(setup):
    acts = await _sent_ref(setup, issue(domain="spook", key="unused_label", fixable=True))
    await setup.watch.handle_action(acts[0]["action"], KID, READY + 10)
    assert not [c for c in setup.flows.calls if c[0] == "run"]


async def test_expired_button_does_nothing(setup):
    acts = await _sent_ref(setup, issue(fixable=False))
    await setup.watch.handle_action(acts[0]["action"], ADMIN, READY + 24 * 3600 + 1)
    assert setup.registry.issues[("hue", "i1")].dismissed_version is None


async def test_tap_after_issue_changed_does_nothing(setup):
    acts = await _sent_ref(setup, issue(fixable=False))
    setup.registry.issues[("hue", "i1")].translation_placeholders = {"name": "Porch"}
    await setup.watch.handle_action(acts[0]["action"], ADMIN, READY + 10)
    assert setup.registry.issues[("hue", "i1")].dismissed_version is None
    assert setup.sent[-1]["message"] == "That repair was already handled."


async def test_ignore_tap_ignores_a_repair_with_no_fix(setup):
    acts = await _sent_ref(setup, issue(fixable=False))
    await setup.watch.handle_action(acts[0]["action"], ADMIN, READY + 10)
    assert setup.registry.issues[("hue", "i1")].dismissed_version is not None


async def test_ignore_refused_on_fixable(setup):
    setup.registry.issues = Registry(issue(fixable=True)).issues
    assert await setup.watch.ignore("hue", "i1", ADMIN) == "refused"
    assert setup.registry.issues[("hue", "i1")].dismissed_version is None


async def test_unlisted_flow_is_never_opened(setup):
    setup.registry.issues = Registry(issue(fixable=True)).issues
    await setup.watch.run_once(ON, READY)
    assert await setup.watch.approve("hue", "i1", "remove", ADMIN) == "refused"
    assert setup.flows.calls == []


async def test_restart_is_never_run(setup, load):
    k = load("repairs.kinds")
    setup.watch._allow["spook|restart_required"] = k.AllowEntry(
        "custom_components.spook.repairs", "RestartRequiredFixFlow", ("confirm",))
    setup.registry.issues = Registry(issue(domain="spook", key="restart_required", fixable=True)).issues
    assert await setup.watch.approve("spook", "i1", "confirm", ADMIN) == "refused"
    assert setup.flows.calls == []


async def test_log_has_no_names(setup):
    acts = await _sent_ref(setup, issue(fixable=False, placeholders={"name": "Kids Bedroom"}))
    await setup.watch.handle_action(acts[0]["action"], ADMIN, READY + 10)
    assert setup.logs and not any("Kids Bedroom" in line for line in setup.logs)


async def test_ignored_and_nova_repairs_are_skipped(setup):
    hidden = issue(issue_id="x")
    hidden.dismissed_version = "2026.11"
    setup.registry.issues = Registry(hidden, issue(domain="nova", issue_id="y")).issues
    assert await setup.watch.run_once(ON, READY) == []
    assert setup.deliver.requests == []


async def test_no_admin_phone_waits_for_the_next_change(setup):
    async def no_phones(payload):
        setup.sent.append(payload)
        return []
    setup.watch._send_fn = no_phones
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once(ON, READY)
    await setup.watch.run_once(ON, READY + 7200)
    assert len(setup.deliver.requests) == 1
    setup.watch.note_change(READY + 7300)
    await setup.watch.run_once(ON, READY + 7400)
    assert len(setup.deliver.requests) == 2


async def test_held_message_is_tried_again_after_an_hour(setup):
    async def held(hass, req, push=None):
        setup.deliver.requests.append(req)
        return types.SimpleNamespace(pushed=[])
    setup.watch._deliver = held
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once(ON, READY)
    await setup.watch.run_once(ON, READY + 3601)
    assert len(setup.deliver.requests) == 2


async def test_phone_that_fails_is_tried_again_after_an_hour(setup, load, monkeypatch):
    async def phones(hass):
        return ["mobile_app_admin"]
    monkeypatch.setattr(load("voice_confirm"), "admin_phone_services", phones)

    async def broken(domain, service, data):
        raise RuntimeError("offline")
    setup.watch.hass = types.SimpleNamespace(services=types.SimpleNamespace(async_call=broken))
    setup.watch._send_fn = None
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once(ON, READY)
    await setup.watch.run_once(ON, READY + 3601)
    assert len(setup.deliver.requests) == 2


def test_watch_fits_on_the_real_runtime(load):
    """9.13.0 on a live install: NovaRuntime uses slots, so the watch must be a
    declared field or ensure_watch raises AttributeError on every tick."""
    rt = load("runtime")
    runtime = rt.NovaRuntime(client=object(), llm_provider_name="ollama", sentinel=object(),
                             reminder_watcher=object(), scheduler=object(),
                             resources=object(), automation_contexts=object())
    w = load("repairs.watch")
    watch = w.ensure_watch(None, runtime)
    assert watch is not None and w.ensure_watch(None, runtime) is watch


async def test_fixed_repair_leaves_the_list_at_once(setup):
    setup.registry.issues = Registry(issue(domain="spook", key="unused_label", fixable=True),
                                     issue(issue_id="i2")).issues
    await setup.watch.run_once(ON, READY)
    assert await setup.watch.approve("spook", "i1", "remove", ADMIN) == "fixed"
    assert [r["issue_id"] for r in setup.watch.rows] == ["i2"]


async def test_ignored_repair_leaves_the_list_at_once(setup):
    setup.registry.issues = Registry(issue(), issue(issue_id="i2")).issues
    await setup.watch.run_once(ON, READY)
    assert await setup.watch.ignore("hue", "i1", ADMIN) == "ignored"
    assert [r["issue_id"] for r in setup.watch.rows] == ["i2"]


async def test_refused_repair_stays_on_the_list(setup):
    setup.registry.issues = Registry(issue(fixable=True)).issues
    await setup.watch.run_once(ON, READY)
    assert await setup.watch.ignore("hue", "i1", ADMIN) == "refused"
    assert [r["issue_id"] for r in setup.watch.rows] == ["i1"]


async def test_switching_off_and_on_lists_the_repairs_again(setup):
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once(ON, READY)
    await setup.watch.run_once({"repairs_watch_enabled": False}, READY + 10)
    assert len(await setup.watch.run_once(ON, READY + 20)) == 1


async def test_long_open_repair_that_comes_back_is_not_sent_again(setup):
    setup.registry.issues = Registry(issue()).issues
    await setup.watch.run_once(ON, READY)
    later = READY + 100 * 86400
    setup.watch.note_change(later - 100)
    await setup.watch.run_once(ON, later)                  # still open: its date is kept
    setup.registry.issues = Registry(issue(issue_id="i2")).issues
    setup.watch.note_change(later + 86400 - 100)
    await setup.watch.run_once(ON, later + 86400)          # gone a day; another one is new
    setup.registry.issues = Registry(issue(), issue(issue_id="i2")).issues
    setup.watch.note_change(later + 2 * 86400 - 100)
    await setup.watch.run_once(ON, later + 2 * 86400)      # back again
    assert len(setup.deliver.requests) == 2


async def test_a_run_waiting_on_research_is_not_overlapped(setup):
    import asyncio
    release = asyncio.Event()

    async def slow_research(hass, title_tpl, desc_tpl):
        await release.wait()
        return "{name} uses an option that was removed."

    async def executor(fn, *args):                   # file work yields, as in HA
        await asyncio.sleep(0)
        return fn(*args)

    setup.watch._research = slow_research
    setup.watch._io = executor
    setup.registry.issues = Registry(issue()).issues
    first = asyncio.ensure_future(setup.watch.run_once(ON, READY))
    for _ in range(5):
        await asyncio.sleep(0)
    setup.watch.note_change(READY)                   # another repair change arrives
    second = asyncio.ensure_future(setup.watch.run_once(ON, READY + 61))  # next tick
    for _ in range(5):
        await asyncio.sleep(0)
    release.set()
    await asyncio.wait_for(asyncio.gather(first, second), 5)
    assert len(setup.deliver.requests) == 1


# ── 9.15.0: restart repairs Nova's own update installs caused ───────────────
async def test_a_restart_repair_from_novas_install_is_not_told(setup):
    setup.watch._skip = lambda: {"marketplace|restart_required_4242_x"}
    setup.registry.issues = Registry(issue(domain="marketplace", issue_id="restart_required_4242_x",
                                           key="restart_required")).issues
    rows = await setup.watch.run_once(ON, READY)
    assert rows == [] and setup.deliver.requests == []


async def test_a_restart_repair_from_a_hand_install_is_still_told(setup):
    setup.watch._skip = lambda: {"marketplace|restart_required_4242_x"}
    setup.registry.issues = Registry(issue(domain="marketplace", issue_id="restart_required_77_y",
                                           key="restart_required")).issues
    await setup.watch.run_once(ON, READY)
    assert len(setup.deliver.requests) == 1


def test_without_update_approvals_nothing_is_skipped(load):
    w = load("repairs.watch")
    assert w.RepairsWatch(None)._skipped() == set()


def test_installed_by_nova_reads_the_update_state(load, tmp_path):
    import json
    u = load("updates.watch")
    path = tmp_path / "u.json"
    assert u.installed_by_nova(path) == set()
    path.write_text(json.dumps({"installed": {"hacs|restart_required_1_v2": {"name": "X", "at": 1}}}))
    assert u.installed_by_nova(path) == {"hacs|restart_required_1_v2"}
    path.write_text("[1]")
    assert u.installed_by_nova(path) == set()
