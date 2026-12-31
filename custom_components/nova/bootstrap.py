"""Nova's voice setup, run inside Home Assistant after install.

Once the user has a speech-to-text and a text-to-speech engine, this creates
or repairs an Assist pipeline named "Nova" on HA OS or Supervised. Nova never
installs or starts an app (12.0.0): the panel and the Repair notice link to
them instead. It runs once per Nova version, guarded by a marker file, and
again on each start until the pipeline works. A failure is logged and reported
through a Repair notice, never raised.

Each start also points the pipeline Nova created (its id is in the marker file)
at Nova's own conversation entity, since a pipeline answered by another agent
never reaches Nova's reply routing. Nova never changes a pipeline it did not
create: the setup check (setup_health.py) says what to change instead.
"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Optional

from homeassistant.core import HomeAssistant, callback

from . import paths

_LOGGER = logging.getLogger(__name__)

PIPER_DIR = Path("/share/piper")
# Tests point this elsewhere; left as None it resolves under Nova's folder.
MARKER_PATH: Optional[Path] = None

# Older releases shipped their own Piper voice under this name.
LEGACY_VOICE_PREFIX = "en_GB-nova-"

_PREFIX = "Nova bootstrap:"


def _marker_file() -> Path:
    if MARKER_PATH:
        return MARKER_PATH
    return Path(paths.nova_path(".bootstrap_done"))


def is_supervised(hass: HomeAssistant) -> bool:
    """Whether Home Assistant runs under the Supervisor. Home Assistant loads
    its hassio integration there, in its first setup stage."""
    return "hassio" in getattr(hass.config, "components", ())


def _legacy_voice_present(voice: str) -> bool:
    """Whether an old release's Nova voice model is still on disk."""
    return PIPER_DIR.joinpath(voice + ".onnx").exists()


# ── Home Assistant side ─────────────────────────────────────────────────────

def _registered_agent(hass: HomeAssistant) -> Optional[str]:
    try:
        from homeassistant.helpers import entity_registry as er
        for item in er.async_get(hass).entities.values():
            if item.platform == "nova" and item.domain == "conversation":
                return item.entity_id
    except Exception:
        return None
    return None


def _find_nova_agent(hass: HomeAssistant) -> Optional[str]:
    """Nova's conversation entity id: the registry entry first, else any
    conversation entity whose id mentions nova."""
    found = _registered_agent(hass)
    if found:
        return found
    named = [s.entity_id for s in hass.states.async_all("conversation")
             if "nova" in s.entity_id.lower()]
    return named[0] if named else None


def _find_engine(hass: HomeAssistant, domain: str, hint: str) -> Optional[str]:
    """An engine in `domain`, preferring one whose id contains `hint`, else
    the first one there is."""
    candidates = [s.entity_id for s in hass.states.async_all(domain)]
    preferred = [eid for eid in candidates if hint in eid.lower()]
    if preferred:
        return preferred[0]
    return candidates[0] if candidates else None


async def _wait_for_agent(hass: HomeAssistant, tries: int = 40,
                          delay: float = 3.0) -> Optional[str]:
    """Give Nova's conversation entity time to register."""
    for _ in range(tries):
        found = _find_nova_agent(hass)
        if found:
            return found
        await asyncio.sleep(delay)
    return None


def _log_manual_steps() -> None:
    _LOGGER.info(
        "%s set the pipeline up manually under Settings → Voice Assistants — "
        "Conversation: Nova, STT: faster-whisper, TTS: piper, Wake word: "
        "openWakeWord.", _PREFIX)


def _assist_component() -> Any:
    """Home Assistant's assist_pipeline component, or None when it cannot be
    imported."""
    try:
        from homeassistant.components import assist_pipeline
    except Exception:
        return None
    return assist_pipeline


def _name_of(pipeline: Any) -> str:
    return getattr(pipeline, "name", "?")


def _all_pipelines(component: Any, hass: HomeAssistant) -> list:
    try:
        return list(component.async_get_pipelines(hass))
    except Exception:
        return []


def _created_pipeline(component: Any, hass: HomeAssistant, pipeline_id: Any) -> Any:
    """The pipeline Nova created, by the id the marker holds, or None."""
    return next((p for p in _all_pipelines(component, hass)
                 if pipeline_id and getattr(p, "id", None) == pipeline_id), None)


async def _repair_existing(hass: HomeAssistant, component: Any, pipeline: Any,
                           agent: str) -> None:
    """Bring an existing Nova pipeline into line: Nova's own agent (another
    agent would skip Nova's reply routing), and no leftover Nova voice whose
    model file has gone (it would fail with VoiceNotFound). Never raises."""
    try:
        changes: dict[str, Any] = {}
        if getattr(pipeline, "conversation_engine", None) != agent:
            changes["conversation_engine"] = agent
        voice = getattr(pipeline, "tts_voice", "") or ""
        if voice.startswith(LEGACY_VOICE_PREFIX):
            on_disk = await hass.async_add_executor_job(_legacy_voice_present, voice)
            if not on_disk:
                changes["tts_voice"] = None
                _LOGGER.info("%s pipeline voice '%s' is gone; using the Home "
                             "Assistant default voice", _PREFIX, voice)
        if not changes:
            _LOGGER.info("%s Nova pipeline already correct (agent=%s)", _PREFIX, agent)
            return
        await component.async_update_pipeline(hass, pipeline, **changes)
        _LOGGER.info("%s updated pipeline '%s' (%s)", _PREFIX, _name_of(pipeline),
                     ", ".join(changes))
    except Exception as exc:
        _LOGGER.warning("%s couldn't update existing pipeline: %s", _PREFIX, exc)


async def _build_new(hass: HomeAssistant, component: Any, agent: str,
                     stt: str, tts: str, status: dict) -> bool:
    made = await component.async_create_default_pipeline(
        hass, stt_engine_id=stt, tts_engine_id=tts, pipeline_name="Nova")
    if made is None:
        _LOGGER.warning("%s default pipeline creation returned nothing", _PREFIX)
        _log_manual_steps()
        return False
    status["pipeline_id"] = getattr(made, "id", None)
    # The default pipeline takes Home Assistant's default agent, which may
    # not be Nova, so the agent is set straight afterwards.
    try:
        await component.async_update_pipeline(hass, made, conversation_engine=agent)
    except Exception as exc:
        _LOGGER.warning("%s created pipeline but couldn't set the agent (%s) — "
                        "select Nova under Voice assistants", _PREFIX, exc)
    _LOGGER.info("%s created Nova pipeline (agent=%s stt=%s tts=%s)",
                 _PREFIX, agent, stt, tts)
    return True


async def _create_pipeline(hass: HomeAssistant, status: dict) -> bool:
    """Create the Nova Assist pipeline, or repair the one Nova created before.
    ``status["pipeline_id"]`` is that one's id, and is set for a new one. A
    pipeline somebody else made is left alone: enough when it uses Nova, and
    reported when it is named Nova and does not.
    The assist_pipeline API shifts between Home Assistant versions, so any
    failure logs the manual steps and returns False rather than raising."""
    assist_pipeline = _assist_component()
    if assist_pipeline is None:
        _log_manual_steps()
        return False

    agent = _find_nova_agent(hass)
    stt = _find_engine(hass, "stt", "whisper")
    tts = _find_engine(hass, "tts", "piper")
    if not (agent and stt and tts):
        _LOGGER.warning("%s agent=%s stt=%s tts=%s — can't build pipeline yet",
                        _PREFIX, agent, stt, tts)
        _log_manual_steps()
        return False

    try:
        current = _created_pipeline(assist_pipeline, hass, status.get("pipeline_id"))
        if current is not None:
            await _repair_existing(hass, assist_pipeline, current, agent)
            return True
        others = _all_pipelines(assist_pipeline, hass)
        if any(getattr(p, "conversation_engine", None) == agent for p in others):
            return True
        named = next((p for p in others if "nova" in _name_of(p).lower()), None)
        if named is not None:
            _LOGGER.warning("%s pipeline '%s' does not use Nova; select Nova as its "
                            "conversation agent under Settings → Voice Assistants",
                            _PREFIX, _name_of(named))
            return False
        return await _build_new(hass, assist_pipeline, agent, stt, tts, status)
    except Exception as exc:
        _LOGGER.warning("%s pipeline creation failed (%s)", _PREFIX, exc)
        _log_manual_steps()
        return False


# ── Once-per-version marker ─────────────────────────────────────────────────

def _read_marker() -> dict:
    """The last run's status, or {} when there is none or it is unreadable."""
    try:
        target = _marker_file()
        if not target.exists():
            return {}
        found = json.loads(target.read_text())
    except Exception:
        return {}
    return found if isinstance(found, dict) else {}


def _write_marker(version: str, status: dict) -> None:
    record = {"version": version, **status}
    try:
        target = _marker_file()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(record))
    except Exception as exc:
        _LOGGER.debug("%s could not write marker: %s", _PREFIX, exc)


def _current_version() -> str:
    """This package's version from its manifest, or "0"."""
    try:
        text = Path(__file__).with_name("manifest.json").read_text()
        return json.loads(text).get("version", "0")
    except Exception:
        return "0"


# ── The run ─────────────────────────────────────────────────────────────────

async def async_run_bootstrap(hass: HomeAssistant, *, force: bool = False) -> dict:
    """Build the Nova pipeline. Safe to call on every setup: it does nothing
    unless switched on, under the Supervisor, and not yet done for this
    version (force ignores the last condition). Returns the run's status."""
    from . import nova_config, repair_notices

    status: dict[str, Any] = {"supervised": False, "pipeline_ok": False, "skipped": None}
    # A fresh install leaves this off (8.41.0) until it is switched on in
    # Settings.
    for key, default in (("auto_bootstrap", False), ("auto_pipeline", True)):
        if not nova_config.get(key, default):
            status["skipped"] = f"{key} disabled"
            return status
    if not is_supervised(hass):
        status["skipped"] = "no Supervisor — voice auto-setup needs HA OS/Supervised"
        _LOGGER.info("%s %s; skipping voice pipeline setup", _PREFIX, status["skipped"])
        return status
    status["supervised"] = True

    version = await hass.async_add_executor_job(_current_version)
    marker = await hass.async_add_executor_job(_read_marker)
    if not force and marker.get("version") == version and marker.get("pipeline_ok"):
        status["skipped"] = "already bootstrapped this version"
        return status

    if marker.get("pipeline_id"):
        status["pipeline_id"] = marker["pipeline_id"]
    _LOGGER.info("%s starting (version=%s)", _PREFIX, version)
    if await _wait_for_agent(hass):
        status["pipeline_ok"] = await _create_pipeline(hass, status)
    else:
        _LOGGER.warning("%s conversation agent didn't register in time", _PREFIX)
        _log_manual_steps()

    await hass.async_add_executor_job(_write_marker, version, status)
    if status["pipeline_ok"]:
        repair_notices.clear_voice_setup(hass)
    else:
        repair_notices.note_voice_setup_incomplete(hass, ["Assist pipeline"])
    _LOGGER.info("%s complete — %s", _PREFIX, status)
    return status


async def async_ensure_pipeline_agent(hass: HomeAssistant) -> None:
    """Point the pipeline Nova created at Nova's own conversation entity.

    With another agent, that agent answers the turn: Nova logs nothing and its
    reply never reaches the paired room or Cast speaker. A pipeline Nova did
    not create is never changed, whatever its name or voice (OpenAI has a
    voice called nova). Runs on every start, outside the Supervisor and marker
    gates; does nothing when all is already right, and never raises.
    """
    assist_pipeline = _assist_component()
    if assist_pipeline is None:
        return
    marker = await hass.async_add_executor_job(_read_marker)
    if not marker.get("pipeline_id"):
        return
    agent = await _wait_for_agent(hass, tries=20, delay=3.0)
    pipe = _created_pipeline(assist_pipeline, hass, marker["pipeline_id"])
    was = getattr(pipe, "conversation_engine", None)
    if not agent or pipe is None or was == agent:
        return
    title = _name_of(pipe)
    try:
        await assist_pipeline.async_update_pipeline(hass, pipe, conversation_engine=agent)
        _LOGGER.info("Nova: set pipeline '%s' conversation agent -> %s (was %s)",
                     title, agent, was)
    except Exception as exc:
        _LOGGER.warning("Nova: couldn't set pipeline '%s' conversation agent: %s",
                        title, exc)


# ── Scheduling ──────────────────────────────────────────────────────────────

class BootstrapHandle:
    """Holds the start listener and the background task, so unloading Nova
    can stop whichever is pending. shutdown() may be called any number of
    times and never raises; once it has run, a late start event schedules
    nothing."""

    def __init__(self) -> None:
        self.unsub_start: Any = None   # remover for the start listener, until it fires
        self.task: Any = None          # the background task, once it exists
        self.closed = False

    def shutdown(self) -> None:
        self.closed = True
        remover = self.unsub_start
        self.unsub_start = None
        if remover is not None:
            try:
                remover()
            except Exception as exc:
                _LOGGER.debug("%s start listener removal: %s", _PREFIX, exc)
        running = self.task
        self.task = None
        if running is not None and not running.done():
            running.cancel()


def schedule_bootstrap(hass: HomeAssistant) -> BootstrapHandle:
    """Start the voice setup in the background once Home Assistant is up.
    async_setup_entry registers the returned handle so an unload stops it."""
    handle = BootstrapHandle()

    async def _background() -> None:
        # The agent repair comes first and is never gated, so the once-per-
        # version run below cannot race it or skip it.
        try:
            await async_ensure_pipeline_agent(hass)
        except Exception as exc:
            _LOGGER.debug("Nova: pipeline-agent repair error: %s", exc)
        if is_supervised(hass):
            try:
                await async_run_bootstrap(hass)
            except Exception as exc:
                _LOGGER.warning("%s unexpected error: %s", _PREFIX, exc)
        # Last, with voice settled: the one-off "Nova is ready" notice on a
        # fresh install (welcome.py decides whether it is due).
        try:
            from . import welcome
            await welcome.async_maybe_show(hass)
        except Exception as exc:
            _LOGGER.debug("Nova: welcome notification error: %s", exc)

    def _launch() -> None:
        if handle.closed:
            return
        handle.task = hass.async_create_background_task(_background(), "nova_bootstrap")

    @callback
    def _ha_started(_event: Any) -> None:
        # listen_once has already dropped the listener by now.
        handle.unsub_start = None
        _launch()

    if not hass.is_running:
        from homeassistant.const import EVENT_HOMEASSISTANT_STARTED
        handle.unsub_start = hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STARTED, _ha_started)
    else:
        _launch()
    return handle
