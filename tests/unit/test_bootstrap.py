"""The in-process voice setup (bootstrap.py, v6.28.0).

What this file pins: the gates that keep a real Home Assistant safe (switched
off by default, Supervisor only, once per version unless forced), the run-once
marker, how the Nova Assist pipeline is built or repaired, and engine
discovery. test_bootstrap_spec.py covers the remaining failure paths and the
Repair notices a run raises.
"""
import sys
from pathlib import Path

import pytest


AGENT = "conversation.nova"
OLD_NOVA_VOICE = "en_GB-nova-high"


@pytest.fixture
def boot(load, tmp_path, monkeypatch):
    module = load("bootstrap")
    monkeypatch.setattr(module, "MARKER_PATH", Path(tmp_path) / ".bootstrap_done")
    monkeypatch.setattr(module, "PIPER_DIR", Path(tmp_path) / "piper")
    return module


@pytest.fixture
def settings(load, monkeypatch):
    """A dict standing in for nova_config; tests fill it in."""
    values: dict = {}
    monkeypatch.setattr(load("nova_config"), "get",
                        lambda key, default=None: values.get(key, default))
    return values


@pytest.fixture
def supervised(fake_hass):
    """Home Assistant under the Supervisor: its hassio integration is loaded."""
    fake_hass.config.components = {"hassio"}


def _returning(value):
    async def _answer(*args, **kwargs):
        return value
    return _answer


def _fake_phases(boot, monkeypatch, *, pipeline=True, agent=AGENT):
    """Replace every live phase; returns a list that grows with each build."""
    built = []

    async def _create(hass, status):
        built.append(status)
        return pipeline
    monkeypatch.setattr(boot, "_wait_for_agent", _returning(agent))
    monkeypatch.setattr(boot, "_create_pipeline", _create)
    return built


# ── is this a Supervisor install? ───────────────────────────────────────────

def test_supervised_only_with_the_hassio_integration(boot, fake_hass):
    assert boot.is_supervised(fake_hass) is False
    fake_hass.config.components = {"hassio"}
    assert boot.is_supervised(fake_hass) is True


# ── the marker that makes it run once per version ───────────────────────────

def test_marker_written_then_read_back(boot):
    assert boot._read_marker() == {}
    boot._write_marker("6.28.0", {"pipeline_ok": True})
    assert boot._read_marker() == {"version": "6.28.0", "pipeline_ok": True}


@pytest.mark.parametrize("name", ["HF_BASE", "HF_REVISION", "EXPECTED_SHA256",
                                  "_download_voice", "_download_file",
                                  "resolve_installed_quality"])
def test_no_voice_is_downloaded(boot, name):
    """Nova uses Home Assistant's default voice: nothing is fetched and no
    voice file is written, so none of the old download machinery remains."""
    assert not hasattr(boot, name)


# ── the gates in front of a run ─────────────────────────────────────────────

@pytest.mark.parametrize("switch", [None, False], ids=["fresh-install", "switched-off"])
async def test_off_unless_switched_on(boot, settings, supervised, fake_hass, monkeypatch, switch):
    """A new install leaves the voice setup off until it is set up
    (8.41.0), and switching it off keeps it off."""
    if switch is not None:
        settings["auto_bootstrap"] = switch
    built = _fake_phases(boot, monkeypatch)
    status = await boot.async_run_bootstrap(fake_hass)
    assert status["skipped"] == "auto_bootstrap disabled"
    assert status["pipeline_ok"] is False and status["supervised"] is False
    assert built == []
    assert boot._read_marker() == {}


async def test_needs_the_supervisor(boot, settings, fake_hass, monkeypatch):
    settings["auto_bootstrap"] = True
    built = _fake_phases(boot, monkeypatch)
    status = await boot.async_run_bootstrap(fake_hass)
    assert status["supervised"] is False
    assert "Supervisor" in status["skipped"]
    assert built == []


async def test_same_version_runs_only_once(boot, settings, supervised, fake_hass, monkeypatch):
    settings["auto_bootstrap"] = True
    boot._write_marker(boot._current_version(), {"pipeline_ok": True})
    built = _fake_phases(boot, monkeypatch)
    status = await boot.async_run_bootstrap(fake_hass)
    assert status["skipped"] == "already bootstrapped this version"
    assert status["supervised"] is True
    assert built == []


async def test_force_runs_past_the_marker(boot, settings, supervised, fake_hass, monkeypatch):
    settings["auto_bootstrap"] = True
    version = boot._current_version()
    boot._write_marker(version, {"pipeline_ok": True})
    built = _fake_phases(boot, monkeypatch, pipeline=False)
    status = await boot.async_run_bootstrap(fake_hass, force=True)
    assert status["skipped"] is None                 # the marker did not stop it
    assert len(built) == 1                           # the build really ran
    rewritten = boot._read_marker()
    assert rewritten["version"] == version and rewritten["pipeline_ok"] is False


# ── engine discovery ────────────────────────────────────────────────────────

@pytest.mark.parametrize("present, domain, hint, expected", [
    (["stt.faster_whisper", "stt.something_else"], "stt", "whisper", "stt.faster_whisper"),
    (["stt.something_else", "stt.faster_whisper"], "stt", "whisper", "stt.faster_whisper"),
    (["tts.piper"], "tts", "piper", "tts.piper"),
    (["tts.piper"], "tts", "nope", "tts.piper"),       # no match: the first there is
])
def test_engine_choice(boot, fake_hass, present, domain, hint, expected):
    for entity_id in present:
        fake_hass.states.set(entity_id, "idle")
    assert boot._find_engine(fake_hass, domain, hint) == expected


# ── building or repairing the Nova pipeline ─────────────────────────────────

class _Pipeline:
    def __init__(self, conversation_engine=None, tts_voice=None, name="Nova"):
        self.id = "p1"
        self.name = name
        self.conversation_engine = conversation_engine
        self.tts_voice = tts_voice


class _AssistComponent:
    """Just enough of homeassistant.components.assist_pipeline."""

    def __init__(self, existing=(), made=None):
        self.existing = list(existing)
        self.made = made
        self.updates = []

    def async_get_pipelines(self, hass):
        return list(self.existing)

    async def async_create_default_pipeline(self, hass, stt_engine_id, tts_engine_id,
                                            pipeline_name):
        return self.made

    async def async_update_pipeline(self, hass, pipeline, **changes):
        self.updates.append(changes)
        for field, value in changes.items():
            setattr(pipeline, field, value)


@pytest.fixture
def assist(monkeypatch, fake_hass):
    """Installs a fake assist_pipeline component and the agent plus engines a
    pipeline needs; returns a function that sets the component up."""
    for entity_id in (AGENT, "stt.faster_whisper", "tts.piper"):
        fake_hass.states.set(entity_id, "idle")

    def _install(**kwargs):
        component = _AssistComponent(**kwargs)
        monkeypatch.setitem(sys.modules, "homeassistant.components.assist_pipeline", component)
        monkeypatch.setattr(sys.modules["homeassistant.components"], "assist_pipeline",
                            component, raising=False)
        return component
    return _install


async def test_new_pipeline_gets_nova_as_agent_and_the_default_voice(boot, assist, fake_hass):
    made = _Pipeline()
    component = assist(made=made)
    assert await boot._create_pipeline(fake_hass, {}) is True
    assert component.updates == [{"conversation_engine": AGENT}]
    assert made.conversation_engine == AGENT
    assert made.tts_voice is None                    # Home Assistant's default voice


@pytest.mark.parametrize("agent, voice, on_disk, updates, voice_after", [
    # The old Nova voice whose model file has gone falls back to the default.
    (AGENT, OLD_NOVA_VOICE, False, [{"tts_voice": None}], None),
    # Still on disk: left as it is.
    (AGENT, OLD_NOVA_VOICE, True, [], OLD_NOVA_VOICE),
    # Somebody else's chosen voice is never touched.
    (AGENT, "en_GB-alba-medium", None, [], "en_GB-alba-medium"),
    # Another agent answering is put right.
    ("conversation.other", None, None, [{"conversation_engine": AGENT}], None),
], ids=["old-voice-gone", "old-voice-present", "other-voice", "wrong-agent"])
async def test_existing_pipeline_is_repaired_only_where_needed(
        boot, assist, fake_hass, monkeypatch, agent, voice, on_disk, updates, voice_after):
    existing = _Pipeline(conversation_engine=agent, tts_voice=voice)
    component = assist(existing=[existing])
    if on_disk is not None:
        monkeypatch.setattr(boot, "_legacy_voice_present", lambda v: on_disk)
    assert await boot._create_pipeline(fake_hass, {"pipeline_id": "p1"}) is True
    assert component.updates == updates
    assert existing.tts_voice == voice_after
    assert existing.conversation_engine == AGENT
