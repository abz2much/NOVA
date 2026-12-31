"""Following Assist's exposed entities (9.10.0).

With the setting on, the assistant's tools that read or change entities by
name, the home context in its prompt, and the local engine's name, room and
whole-kind lookups see only what Assist may see. Every other tool, the
security audit and voice phrases among them, sees everything. How exposure
itself is read is checked against a real Home Assistant in
tests/integration/test_exposure.py; here it is a fake that hides one lock."""
import json

import pytest

from fakes import FakeHass

HIDDEN = "lock.shed"
SHOWN = "light.kitchen"

# The tools that follow exposure, written out so a tool added to the set by
# mistake (or dropped from it) fails here.
FOLLOWING = {
    "get_entity_state", "search_entities", "get_area_devices", "get_home_summary",
    "activity_history", "control_device", "bulk_control", "execute_plan",
    "run_scene_or_script",
}


@pytest.fixture
def ex(load, monkeypatch):
    ex = load("exposure")
    monkeypatch.setattr(ex, "_shown", lambda hass: {
        s.entity_id for s in hass.states.async_all() if s.entity_id != HIDDEN})
    return ex


@pytest.fixture
def follow(ex, monkeypatch):
    """Turn the setting on or off."""
    def set_to(on: bool):
        monkeypatch.setattr(ex, "following", lambda hass: on)
    set_to(True)
    return set_to


def _hass() -> FakeHass:
    hass = FakeHass()
    hass.states.set(HIDDEN, "unlocked", friendly_name="Shed lock")
    hass.states.set(SHOWN, "on", friendly_name="Kitchen light")
    return hass


# ── the view ────────────────────────────────────────────────────────────────

def test_the_view_leaves_out_what_assist_may_not_see(ex, follow):
    hass = _hass()
    seen = ex.assistant_view(hass)
    assert seen.states.get(HIDDEN) is None
    assert seen.states.get(SHOWN) is hass.states.get(SHOWN)
    assert [s.entity_id for s in seen.states.async_all()] == [SHOWN]
    assert seen.states.async_all("lock") == []
    assert seen.states.async_entity_ids() == [SHOWN]
    assert seen.service_calls is hass.service_calls     # everything else is Home Assistant's


@pytest.mark.parametrize("why", ["setting off", "exposure unreadable"])
def test_the_view_is_home_assistant_itself_when_not_following(ex, follow, monkeypatch, why):
    hass = _hass()
    if why == "setting off":
        follow(False)
    else:
        monkeypatch.setattr(ex, "_shown", lambda hass: None)
    assert ex.assistant_view(hass) is hass


@pytest.mark.parametrize("live, saved, expected", [
    ({}, None, True),                     # a new install: on
    ({}, False, False),                   # pinned off by the 9.10.0 migration
    ({"assist_exposure": False}, True, False),   # the panel's live value wins
    ({}, "false", False),
    ({}, "on", True),
])
def test_the_setting_reads_live_then_saved_then_on(load, monkeypatch, live, saved, expected):
    ex = load("exposure")
    nc = load("nova_config")
    monkeypatch.setattr(nc, "_live", lambda hass: live)
    monkeypatch.setattr(nc, "get", lambda key, default=None: default if saved is None else saved)
    assert ex.following(object()) is expected


# ── which tools follow it ───────────────────────────────────────────────────

@pytest.fixture
def dp(load):
    return load("agent_runtime.dispatcher")


@pytest.fixture
def md(load):
    return load("agent_runtime.models")


@pytest.mark.parametrize("on", [True, False])
async def test_each_tool_sees_what_the_setting_says(ex, follow, dp, md, monkeypatch, on):
    follow(on)
    saw_hidden = {}

    def spy(name):
        async def tool(hass, args):
            saw_hidden[name] = hass.states.get(HIDDEN) is not None
            return "{}"
        return tool

    for name in list(dp._TOOL_MAP):
        monkeypatch.setitem(dp._TOOL_MAP, name, spy(name))
    for name in dp._TOOL_MAP:
        await dp._execute_tool(_hass(), name, {}, ctx=md.ToolExecutionContext())
    hidden_from = {name for name, saw in saw_hidden.items() if not saw}
    assert hidden_from == (FOLLOWING if on else set())


async def test_asking_for_a_hidden_entity_finds_nothing(ex, follow, dp, md):
    out = json.loads(await dp._execute_tool(
        _hass(), "get_entity_state", {"entity_ids": [HIDDEN, SHOWN]},
        ctx=md.ToolExecutionContext()))
    assert out[0] == {"entity_id": HIDDEN, "error": "not found"}
    assert out[1]["state"] == "on"


async def test_controlling_a_hidden_entity_calls_nothing(ex, follow, dp, md):
    hass = _hass()
    out = json.loads(await dp._execute_tool(
        hass, "control_device", {"entity_id": HIDDEN, "action": "unlock"},
        ctx=md.ToolExecutionContext()))
    assert "not found" in out["error"]
    assert hass.service_calls == []


async def test_the_security_audit_still_reports_a_hidden_lock(ex, follow, dp, md):
    hass = _hass()
    hass.states.set("person.alex", "not_home", friendly_name="Alex")   # so locks are judged
    out = await dp._execute_tool(hass, "security_audit", {},
                                 ctx=md.ToolExecutionContext())
    assert "Shed lock" in out


# ── the prompt and the local engine ─────────────────────────────────────────

@pytest.mark.parametrize("on", [True, False])
def test_the_prompt_names_only_what_assist_may_see(ex, follow, load, monkeypatch, on):
    follow(on)
    ctx = load("agent_runtime.context")
    monkeypatch.setattr(ctx._memory, "_load_learned", lambda: {})
    text = ctx._build_home_context(ex.assistant_view(_hass()))
    assert "Kitchen light" in text
    assert ("Shed lock" in text) is not on


async def test_a_turn_builds_its_prompt_from_the_assistants_view(ex, follow, load, monkeypatch):
    agent, loop = load("agent"), load("agent_runtime.loop")
    given = []
    monkeypatch.setattr(loop._context, "_build_home_context",
                        lambda hass: given.append(hass) or "")

    class Client:
        name, model = "fake", "m"

        def chat(self, messages, **kw):
            return {"text": "done", "tool_calls": []}

    async def provider(*a, **k):
        return Client()
    monkeypatch.setattr(agent, "_create_provider_with_fallback", provider)
    hass = _hass()
    await agent.run_agent(hass, messages=[{"role": "user", "content": "go"}], persona="P",
                          provider_name="fake", api_key="", model="m", config={})
    hass.close_pending()
    assert [s.entity_id for s in given[0].states.async_all()] == [SHOWN]


@pytest.mark.parametrize("on", [True, False])
def test_the_local_engine_finds_a_hidden_device_only_when_not_following(ex, follow, load, on):
    follow(on)
    le = load("local_engine")
    found = le._find_entity(_hass(), "shed lock")
    assert (found is None) is on


# ── upgrades ────────────────────────────────────────────────────────────────

def test_an_upgrade_keeps_the_assistant_seeing_everything(load, monkeypatch):
    mig = load("migrations")
    monkeypatch.setattr(mig, "_saved_setting", lambda key: None)
    _, options = mig.migrate_9_to_10({}, {})
    assert options == {"assist_exposure": False}


@pytest.mark.parametrize("where", ["saved", "options", "data"])
def test_an_upgrade_keeps_a_choice_already_made(load, monkeypatch, where):
    mig = load("migrations")
    monkeypatch.setattr(mig, "_saved_setting",
                        lambda key: True if where == "saved" else None)
    data = {"assist_exposure": True} if where == "data" else {}
    options = {"assist_exposure": True} if where == "options" else {}
    _, out = mig.migrate_9_to_10(data, options)
    assert out == options


def test_a_new_install_follows_assist(load):
    schema = load("settings_schema")
    setting = schema.SETTINGS["assist_exposure"]
    assert (setting.kind, setting.default) == ("bool", True)


# ── securing in bulk sees everything ────────────────────────────────────────
# "Lock all doors" must not leave an unexposed lock unlocked while saying it
# is done, so locking and closing in bulk cover every device. Unlocking,
# opening and everything else follow the setting.

@pytest.mark.parametrize("action, touches_hidden", [("lock", True), ("unlock", False)])
async def test_bulk_control_secures_every_lock(ex, follow, dp, md, load, monkeypatch,
                                               action, touches_hidden):
    pol = load("policy")

    async def allow(hass, domain, service, entity_id="", action_label="", device_id="",
                    target_name=""):
        return True, "", "not_required"
    monkeypatch.setattr(pol, "confirm_gate", allow)
    hass = _hass()
    hass.states.set("lock.front", "locked" if action == "unlock" else "unlocked",
                    friendly_name="Front door")
    if action == "unlock":
        hass.states.set(HIDDEN, "locked", friendly_name="Shed lock")
    await dp._execute_tool(hass, "bulk_control", {"domain": "lock", "action": action},
                           ctx=md.ToolExecutionContext())
    touched = {data.get("entity_id") for _d, _s, data in hass.service_calls}
    assert (HIDDEN in touched) is touches_hidden
    assert "lock.front" in touched


@pytest.mark.parametrize("words, touches_hidden", [("lock all doors", True),
                                                   ("unlock all doors", False)])
async def test_the_local_engine_secures_every_lock(ex, follow, load, monkeypatch,
                                                   words, touches_hidden):
    le = load("local_engine")
    monkeypatch.setattr(le, "_needs_confirmation", lambda *a, **k: False)
    hass = _hass()
    if words.startswith("unlock"):
        hass.states.set(HIDDEN, "locked", friendly_name="Shed lock")
    await le._bulk(hass, words, "", None)
    touched = {data.get("entity_id") for _d, _s, data in hass.service_calls}
    assert (HIDDEN in touched) is touches_hidden
