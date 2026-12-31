"""The in-process bootstrap, checked against its spec (7e).

On HA OS / Supervised the bootstrap builds or repairs the Nova Assist
pipeline, once per version, from the speech engines already there. It never
installs or starts an app (12.0.0). On every start, wherever Nova runs, it
points the pipeline Nova created at Nova's own conversation entity and then
hands over to the welcome notice. These pin what test_bootstrap.py leaves
open: agent and engine discovery, every pipeline failure path, the marker
file, the order and gating of the background runner, and the handle's
shutdown. Everything outward is faked: sleeps, the assist_pipeline component,
the registry and the notices.
"""
import contextlib
import json
import logging
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from fakes import FakeHass

@pytest.fixture
def bs(load, tmp_path, monkeypatch):
    mod = sys.modules.get("jc.bootstrap")
    if mod is not None and not hasattr(mod, "schedule_bootstrap"):
        del sys.modules["jc.bootstrap"]
    m = load("bootstrap")
    monkeypatch.setattr(m, "MARKER_PATH", Path(tmp_path / "marker" / ".bootstrap_done"))
    monkeypatch.setattr(m, "PIPER_DIR", Path(tmp_path / "piper"))
    return m


@pytest.fixture
def sleeps(bs, monkeypatch):
    """Sleeps are recorded, never waited."""
    taken = []

    async def _sleep(seconds):
        taken.append(seconds)
    monkeypatch.setattr(bs, "asyncio", SimpleNamespace(sleep=_sleep))
    return taken


def _supervised(hass):
    hass.config.components = {"hassio"}
    return hass


# ── constants and names ─────────────────────────────────────────────────────

def test_piper_dir_and_marker_override_defaults(load):
    import importlib.util
    import sys
    load("bootstrap")
    origin = importlib.util.find_spec("jc.bootstrap").origin
    spec = importlib.util.spec_from_file_location("jc._bootstrap_fresh", origin)
    fresh = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = fresh
    try:
        spec.loader.exec_module(fresh)
    finally:
        sys.modules.pop(spec.name, None)
    assert fresh.PIPER_DIR == Path("/share/piper")
    assert fresh.MARKER_PATH is None


def test_marker_defaults_under_nova_folder(bs, load, tmp_path, monkeypatch):
    paths = load("paths")
    monkeypatch.setattr(paths, "_root", str(tmp_path / "cfg"))
    monkeypatch.setattr(bs, "MARKER_PATH", None)
    bs._write_marker("1.2.3", {"pipeline_ok": True})
    stored = tmp_path / "cfg" / "nova" / ".bootstrap_done"
    assert json.loads(stored.read_text()) == {"version": "1.2.3", "pipeline_ok": True}
    assert bs._read_marker()["version"] == "1.2.3"


def test_storage_contract_names_the_marker():
    import contract_extract
    assert contract_extract.storage_contract()["bootstrap"] == {
        "paths": ["nova/.bootstrap_done"], "tables": []}


@pytest.mark.parametrize("components", [set(), {"http", "frontend"}])
def test_without_the_hassio_integration_it_is_not_supervised(bs, fake_hass, components,
                                                             monkeypatch):
    monkeypatch.setenv("SUPERVISOR_TOKEN", "tok")       # the token decides nothing
    fake_hass.config.components = components
    assert bs.is_supervised(fake_hass) is False


def test_with_the_hassio_integration_it_is_supervised(bs, fake_hass, monkeypatch):
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    assert bs.is_supervised(_supervised(fake_hass)) is True


def test_nova_never_installs_or_starts_an_app():
    """Apps are the user's to install (12.0.0): no Supervisor call remains."""
    src = (Path(__file__).resolve().parents[2] / "custom_components" / "nova"
           / "bootstrap.py").read_text(encoding="utf-8")
    for gone in ("SUPERVISOR_TOKEN", "http://supervisor", "get_supervisor_client",
                 "install_addon", "start_addon", "async_reload"):
        assert gone not in src, gone


# ── legacy voice ────────────────────────────────────────────────────────────

def test_legacy_voice_is_a_file_under_piper_dir(bs):
    assert bs._legacy_voice_present("en_GB-nova-high") is False
    bs.PIPER_DIR.mkdir(parents=True)
    (bs.PIPER_DIR / "en_GB-nova-high.onnx").write_bytes(b"")
    assert bs._legacy_voice_present("en_GB-nova-high") is True


# ── agent and engine discovery ──────────────────────────────────────────────

@pytest.fixture
def registry(monkeypatch):
    er = sys.modules["homeassistant.helpers.entity_registry"]
    reg = SimpleNamespace(entities={})
    monkeypatch.setattr(er, "async_get", lambda hass: reg)
    return reg


def _reg_entry(entity_id, platform):
    return SimpleNamespace(entity_id=entity_id, domain=entity_id.split(".")[0],
                           platform=platform)


def test_agent_comes_from_the_registry_first(bs, registry, fake_hass):
    registry.entities = {
        "a": _reg_entry("conversation.other", "openai"),
        "b": _reg_entry("sensor.nova_x", "nova"),
        "c": _reg_entry("conversation.assistant", "nova")}
    fake_hass.states.set("conversation.nova", "idle")
    assert bs._find_nova_agent(fake_hass) == "conversation.assistant"


def test_agent_falls_back_to_a_state_naming_nova(bs, registry, fake_hass):
    fake_hass.states.set("conversation.home", "idle")
    fake_hass.states.set("conversation.My_NOVA", "idle")
    assert bs._find_nova_agent(fake_hass) == "conversation.My_NOVA"


def test_registry_error_still_falls_back(bs, fake_hass, monkeypatch):
    er = sys.modules["homeassistant.helpers.entity_registry"]

    def _boom(hass):
        raise RuntimeError("no registry")
    monkeypatch.setattr(er, "async_get", _boom)
    fake_hass.states.set("conversation.nova", "idle")
    assert bs._find_nova_agent(fake_hass) == "conversation.nova"


def test_no_agent_is_none(bs, registry, fake_hass):
    fake_hass.states.set("conversation.home", "idle")
    assert bs._find_nova_agent(fake_hass) is None


def test_engine_hint_is_case_insensitive_and_none_when_empty(bs, fake_hass):
    fake_hass.states.set("stt.cloud", "idle")
    fake_hass.states.set("stt.Faster_Whisper", "idle")
    assert bs._find_engine(fake_hass, "stt", "whisper") == "stt.Faster_Whisper"
    assert bs._find_engine(fake_hass, "tts", "piper") is None


async def test_agent_wait_polls_then_gives_up(bs, sleeps, monkeypatch):
    answers = [None, None, "conversation.nova"]
    monkeypatch.setattr(bs, "_find_nova_agent", lambda hass: answers.pop(0))
    assert await bs._wait_for_agent(None, tries=5, delay=1.5) == "conversation.nova"
    assert sleeps == [1.5, 1.5]

    sleeps.clear()
    monkeypatch.setattr(bs, "_find_nova_agent", lambda hass: None)
    assert await bs._wait_for_agent(None) is None
    assert sleeps == [3.0] * 40


# ── assist_pipeline fake ────────────────────────────────────────────────────

class _Pipe:
    def __init__(self, name="Nova", conversation_engine=None, tts_voice=None, id="p1"):
        self.id = id
        self.name = name
        self.conversation_engine = conversation_engine
        self.tts_voice = tts_voice


class _AssistPipeline:
    def __init__(self, pipelines=(), created=None, create_error=None,
                 list_error=None, update_error=None):
        self.pipelines = list(pipelines)
        self.created = created
        self.create_error = create_error
        self.list_error = list_error
        self.update_error = update_error
        self.create_calls = []
        self.updates = []

    def async_get_pipelines(self, hass):
        if self.list_error:
            raise self.list_error
        return iter(self.pipelines)

    async def async_create_default_pipeline(self, hass, stt_engine_id, tts_engine_id,
                                            pipeline_name):
        self.create_calls.append((stt_engine_id, tts_engine_id, pipeline_name))
        if self.create_error:
            raise self.create_error
        return self.created

    async def async_update_pipeline(self, hass, pipeline, **kwargs):
        if self.update_error is not None and self.update_error(pipeline):
            raise RuntimeError("update refused")
        self.updates.append((pipeline.name, kwargs))
        for key, value in kwargs.items():
            setattr(pipeline, key, value)


@contextlib.contextmanager
def _component(fake):
    components = sys.modules["homeassistant.components"]
    sys.modules["homeassistant.components.assist_pipeline"] = fake
    components.assist_pipeline = fake
    try:
        yield fake
    finally:
        del sys.modules["homeassistant.components.assist_pipeline"]
        del components.assist_pipeline


@pytest.fixture
def engines(fake_hass, registry):
    for eid in ("conversation.nova", "stt.faster_whisper", "tts.piper"):
        fake_hass.states.set(eid, "idle")
    return fake_hass


# ── _create_pipeline ────────────────────────────────────────────────────────

async def test_without_the_component_it_logs_the_manual_steps(bs, fake_hass, caplog):
    with caplog.at_level(logging.INFO, logger=bs.__name__):
        assert await bs._create_pipeline(fake_hass, {}) is False
    assert ("Nova bootstrap: set the pipeline up manually under Settings → Voice "
            "Assistants — Conversation: Nova, STT: faster-whisper, TTS: piper, "
            "Wake word: openWakeWord.") in caplog.text


async def test_missing_engine_cannot_build(bs, fake_hass, registry, caplog):
    fake_hass.states.set("conversation.nova", "idle")
    fake_hass.states.set("stt.faster_whisper", "idle")
    fake = _AssistPipeline(created=_Pipe())
    with _component(fake), caplog.at_level(logging.WARNING, logger=bs.__name__):
        assert await bs._create_pipeline(fake_hass, {}) is False
    assert fake.create_calls == []
    assert "can't build pipeline yet" in caplog.text


async def test_new_pipeline_uses_found_engines_and_name(bs, engines):
    created = _Pipe()
    fake = _AssistPipeline(created=created)
    status = {}
    with _component(fake):
        assert await bs._create_pipeline(engines, status) is True
    assert status == {"pipeline_id": "p1"}
    assert fake.create_calls == [("stt.faster_whisper", "tts.piper", "Nova")]
    assert created.conversation_engine == "conversation.nova"


async def test_create_returning_nothing_is_false(bs, engines, caplog):
    with _component(_AssistPipeline(created=None)), \
            caplog.at_level(logging.WARNING, logger=bs.__name__):
        assert await bs._create_pipeline(engines, {}) is False
    assert "default pipeline creation returned nothing" in caplog.text


async def test_create_raising_is_false(bs, engines, caplog):
    fake = _AssistPipeline(create_error=RuntimeError("bad"))
    with _component(fake), caplog.at_level(logging.WARNING, logger=bs.__name__):
        assert await bs._create_pipeline(engines, {}) is False
    assert "pipeline creation failed (bad)" in caplog.text


async def test_agent_set_failure_after_create_still_counts(bs, engines, caplog):
    fake = _AssistPipeline(created=_Pipe(), update_error=lambda p: True)
    with _component(fake), caplog.at_level(logging.WARNING, logger=bs.__name__):
        assert await bs._create_pipeline(engines, {}) is True
    assert "couldn't set the agent" in caplog.text


async def test_listing_error_means_create_new(bs, engines):
    fake = _AssistPipeline(created=_Pipe(), list_error=RuntimeError("x"))
    with _component(fake):
        assert await bs._create_pipeline(engines, {}) is True
    assert len(fake.create_calls) == 1


async def test_a_pipeline_nova_did_not_create_is_never_changed(bs, engines, caplog):
    """Not even one named Nova: the notice says what to change instead."""
    fake = _AssistPipeline(pipelines=[_Pipe(name="My NOVA", conversation_engine="conversation.home",
                                            tts_voice="en_GB-nova-medium")])
    with _component(fake), caplog.at_level(logging.WARNING, logger=bs.__name__):
        assert await bs._create_pipeline(engines, {"pipeline_id": "gone"}) is False
    assert (fake.create_calls, fake.updates) == ([], [])
    assert "pipeline 'My NOVA' does not use Nova" in caplog.text


async def test_any_pipeline_already_using_nova_is_enough(bs, engines):
    fake = _AssistPipeline(pipelines=[_Pipe(name="Home", conversation_engine="conversation.nova")])
    with _component(fake):
        assert await bs._create_pipeline(engines, {}) is True
    assert (fake.create_calls, fake.updates) == ([], [])


async def test_existing_repair_of_agent_and_voice_together(bs, engines, caplog):
    pipe = _Pipe(conversation_engine=None, tts_voice="en_GB-nova-medium")
    fake = _AssistPipeline(pipelines=[pipe])
    with _component(fake), caplog.at_level(logging.INFO, logger=bs.__name__):
        assert await bs._create_pipeline(engines, {"pipeline_id": "p1"}) is True
    assert fake.updates == [("Nova", {"conversation_engine": "conversation.nova",
                                      "tts_voice": None})]
    assert "updated pipeline 'Nova' (conversation_engine, tts_voice)" in caplog.text
    assert "pipeline voice 'en_GB-nova-medium' is gone" in caplog.text


async def test_existing_update_error_still_counts(bs, engines, caplog):
    fake = _AssistPipeline(pipelines=[_Pipe(conversation_engine="conversation.x")],
                           update_error=lambda p: True)
    with _component(fake), caplog.at_level(logging.WARNING, logger=bs.__name__):
        assert await bs._create_pipeline(engines, {"pipeline_id": "p1"}) is True
    assert "couldn't update existing pipeline: update refused" in caplog.text


async def test_existing_correct_pipeline_is_left_alone(bs, engines, caplog):
    fake = _AssistPipeline(pipelines=[_Pipe(conversation_engine="conversation.nova")])
    with _component(fake), caplog.at_level(logging.INFO, logger=bs.__name__):
        assert await bs._create_pipeline(engines, {"pipeline_id": "p1"}) is True
    assert fake.updates == []
    assert "Nova pipeline already correct (agent=conversation.nova)" in caplog.text


# ── marker and version ──────────────────────────────────────────────────────

def test_unreadable_marker_reads_as_empty(bs):
    bs.MARKER_PATH.parent.mkdir(parents=True)
    bs.MARKER_PATH.write_text("{not json")
    assert bs._read_marker() == {}


def test_marker_write_failure_is_swallowed(bs, tmp_path, monkeypatch):
    blocker = tmp_path / "file"
    blocker.write_text("")
    monkeypatch.setattr(bs, "MARKER_PATH", blocker / "sub" / ".bootstrap_done")
    bs._write_marker("1", {})
    assert bs._read_marker() == {}


def test_version_is_the_manifest_version(bs):
    import importlib.util
    manifest = Path(importlib.util.find_spec("jc.bootstrap").origin).parent / "manifest.json"
    assert bs._current_version() == json.loads(manifest.read_text())["version"]


# ── async_run_bootstrap ─────────────────────────────────────────────────────

@pytest.fixture
def run(bs, load, monkeypatch, fake_hass):
    """A supervised run with every phase faked and recorded."""
    _supervised(fake_hass)
    w = SimpleNamespace(cfg={"auto_bootstrap": True}, agent="conversation.nova",
                        pipeline_ok=True, waits=[], created=0, notices=[])
    nc = load("nova_config")
    monkeypatch.setattr(nc, "get", lambda k, d=None: w.cfg.get(k, d))
    rn = load("repair_notices")
    monkeypatch.setattr(rn, "note_voice_setup_incomplete",
                        lambda hass, failed: w.notices.append(("incomplete", list(failed))))
    monkeypatch.setattr(rn, "clear_voice_setup", lambda hass: w.notices.append(("clear",)))

    async def _wait(hass, **kw):
        w.waits.append(kw)
        return w.agent

    async def _create(hass, status):
        w.created += 1
        return w.pipeline_ok
    monkeypatch.setattr(bs, "_wait_for_agent", _wait)
    monkeypatch.setattr(bs, "_create_pipeline", _create)
    return w


async def test_full_run_status_and_marker(bs, run, fake_hass):
    status = await bs.async_run_bootstrap(fake_hass)
    assert status == {"supervised": True, "pipeline_ok": True, "skipped": None}
    assert run.waits == [{}] and run.notices == [("clear",)]
    assert bs._read_marker() == {"version": bs._current_version(), **status}


async def test_the_created_pipeline_is_remembered_across_versions(bs, run, fake_hass):
    bs._write_marker("0", {"pipeline_ok": True, "pipeline_id": "p1"})
    await bs.async_run_bootstrap(fake_hass)
    assert bs._read_marker()["pipeline_id"] == "p1"


async def test_a_failed_pipeline_is_named_and_tried_again_next_start(bs, run, fake_hass):
    """The voice apps may be installed between two starts."""
    run.pipeline_ok = False
    await bs.async_run_bootstrap(fake_hass)
    assert run.notices == [("incomplete", ["Assist pipeline"])]
    run.pipeline_ok = True
    status = await bs.async_run_bootstrap(fake_hass)
    assert status["skipped"] is None and status["pipeline_ok"] is True
    assert run.notices[-1] == ("clear",)


async def test_agent_timeout_logs_and_skips_pipeline(bs, run, fake_hass, caplog):
    run.agent = None
    with caplog.at_level(logging.WARNING, logger=bs.__name__):
        await bs.async_run_bootstrap(fake_hass)
    assert "conversation agent didn't register in time" in caplog.text
    assert run.created == 0 and run.notices == [("incomplete", ["Assist pipeline"])]


async def test_pipeline_off_is_not_tried_or_blamed(bs, run, fake_hass):
    run.cfg["auto_pipeline"] = False
    status = await bs.async_run_bootstrap(fake_hass)
    assert status["skipped"] == "auto_pipeline disabled"
    assert run.waits == [] and run.created == 0 and run.notices == []


async def test_no_supervisor_skip_is_logged(bs, run, fake_hass, monkeypatch, caplog):
    fake_hass.config.components = set()
    with caplog.at_level(logging.INFO, logger=bs.__name__):
        status = await bs.async_run_bootstrap(fake_hass)
    assert status["skipped"] == "no Supervisor — voice auto-setup needs HA OS/Supervised"
    assert "skipping voice pipeline setup" in caplog.text


async def test_marker_of_other_version_reruns(bs, run, fake_hass):
    bs._write_marker("0.0.0", {"pipeline_ok": True})
    status = await bs.async_run_bootstrap(fake_hass)
    assert status["skipped"] is None


async def test_non_object_marker_reads_as_no_marker(bs, run, fake_hass):
    """Fixed (bugs.md #20): a marker file holding valid JSON that is not an
    object reads as no marker, so the run goes ahead."""
    bs.MARKER_PATH.parent.mkdir(parents=True)
    bs.MARKER_PATH.write_text("[1, 2]")
    assert bs._read_marker() == {}
    status = await bs.async_run_bootstrap(fake_hass)
    assert status["pipeline_ok"] is True and not status.get("skipped")


# ── async_ensure_pipeline_agent ─────────────────────────────────────────────

@pytest.fixture
def agent_wait(bs, monkeypatch):
    seen = SimpleNamespace(agent="conversation.nova", kwargs=[])

    async def _wait(hass, **kw):
        seen.kwargs.append(kw)
        return seen.agent
    monkeypatch.setattr(bs, "_wait_for_agent", _wait)
    bs._write_marker("1", {"pipeline_id": "p1"})
    return seen


async def test_repair_without_component_does_nothing(bs, agent_wait, fake_hass):
    assert await bs.async_ensure_pipeline_agent(fake_hass) is None
    assert agent_wait.kwargs == []


async def test_repair_waits_twenty_tries_three_seconds(bs, agent_wait, fake_hass):
    fake = _AssistPipeline()
    with _component(fake):
        await bs.async_ensure_pipeline_agent(fake_hass)
    assert agent_wait.kwargs == [{"tries": 20, "delay": 3.0}]


async def test_repair_without_agent_touches_nothing(bs, agent_wait, fake_hass):
    agent_wait.agent = None
    fake = _AssistPipeline(pipelines=[_Pipe(conversation_engine="conversation.x")])
    with _component(fake):
        await bs.async_ensure_pipeline_agent(fake_hass)
    assert fake.updates == []


async def test_repair_listing_error_is_quiet(bs, agent_wait, fake_hass):
    with _component(_AssistPipeline(list_error=RuntimeError("x"))):
        assert await bs.async_ensure_pipeline_agent(fake_hass) is None


async def test_repair_touches_only_the_pipeline_nova_created(bs, agent_wait, fake_hass, caplog):
    """OpenAI has a voice called nova, and anybody may name a pipeline Nova."""
    pipes = [
        _Pipe(name="Kitchen", conversation_engine="conversation.home", tts_voice="nova", id="a"),
        _Pipe(name="Nova", conversation_engine="conversation.home", id="b"),
        _Pipe(name="Renamed", conversation_engine="conversation.home", id="p1"),
    ]
    fake = _AssistPipeline(pipelines=pipes)
    with _component(fake), caplog.at_level(logging.INFO, logger=bs.__name__):
        await bs.async_ensure_pipeline_agent(fake_hass)
    assert fake.updates == [("Renamed", {"conversation_engine": "conversation.nova"})]
    assert ("Nova: set pipeline 'Renamed' conversation agent -> conversation.nova "
            "(was conversation.home)") in caplog.text   # fixed (bugs.md #21)


async def test_repair_does_nothing_when_nova_created_none(bs, agent_wait, fake_hass):
    bs._write_marker("1", {})
    fake = _AssistPipeline(pipelines=[_Pipe(conversation_engine="conversation.home")])
    with _component(fake):
        await bs.async_ensure_pipeline_agent(fake_hass)
    assert fake.updates == [] and agent_wait.kwargs == []


async def test_repair_error_is_logged_not_raised(bs, agent_wait, fake_hass, caplog):
    fake = _AssistPipeline(pipelines=[_Pipe(name="Nova A")], update_error=lambda p: True)
    with _component(fake), caplog.at_level(logging.WARNING, logger=bs.__name__):
        await bs.async_ensure_pipeline_agent(fake_hass)
    assert "Nova: couldn't set pipeline 'Nova A' conversation agent: update refused" in caplog.text


# ── background runner ───────────────────────────────────────────────────────

@pytest.fixture
def runner(bs, load, monkeypatch):
    """schedule_bootstrap on a running hass; the collected task is awaited
    by the test. Each phase is recorded and can be made to raise."""
    w = SimpleNamespace(order=[], fail=set())

    def _phase(name):
        async def _run(hass, **kw):
            w.order.append(name)
            if name in w.fail:
                raise RuntimeError(name)
        return _run
    monkeypatch.setattr(bs, "async_ensure_pipeline_agent", _phase("repair"))
    monkeypatch.setattr(bs, "async_run_bootstrap", _phase("bootstrap"))
    welcome = load("welcome")
    monkeypatch.setattr(welcome, "async_maybe_show", _phase("welcome"))
    return w


def _scheduled(bs, supervised=True):
    hass = FakeHass()
    hass.config.components = {"hassio"} if supervised else set()
    hass.is_running = True
    handle = bs.schedule_bootstrap(hass)
    assert len(hass._tasks) == 1
    return hass, handle


async def test_runner_order_when_supervised(bs, runner, monkeypatch):
    hass, _ = _scheduled(bs)
    await hass.drain()
    assert runner.order == ["repair", "bootstrap", "welcome"]


async def test_runner_skips_bootstrap_without_supervisor(bs, runner, monkeypatch):
    hass, _ = _scheduled(bs, supervised=False)
    await hass.drain()
    assert runner.order == ["repair", "welcome"]


async def test_runner_survives_every_phase_failing(bs, runner, monkeypatch, caplog):
    runner.fail = {"repair", "bootstrap", "welcome"}
    hass, _ = _scheduled(bs)
    with caplog.at_level(logging.WARNING, logger=bs.__name__):
        await hass.drain()
    assert runner.order == ["repair", "bootstrap", "welcome"]
    assert "Nova bootstrap: unexpected error: bootstrap" in caplog.text


# ── handle ──────────────────────────────────────────────────────────────────

def test_fresh_handle_is_empty_and_shutdown_is_safe(bs):
    handle = bs.BootstrapHandle()
    assert (handle.unsub_start, handle.task, handle.closed) == (None, None, False)
    handle.shutdown()
    assert handle.closed is True


def test_shutdown_swallows_a_failing_remover(bs):
    handle = bs.BootstrapHandle()

    def _boom():
        raise RuntimeError("already gone")
    handle.unsub_start = _boom
    handle.shutdown()
    assert handle.unsub_start is None and handle.closed is True


def test_shutdown_leaves_a_finished_task(bs):
    task = SimpleNamespace(done=lambda: True, cancelled=False)
    task.cancel = lambda: setattr(task, "cancelled", True)
    handle = bs.BootstrapHandle()
    handle.task = task
    handle.shutdown()
    assert task.cancelled is False and handle.task is None
