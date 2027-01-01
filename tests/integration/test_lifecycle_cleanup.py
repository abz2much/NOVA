"""Phase 0B lifecycle cleanup against a real Home Assistant (PHACC).

What survives unload or reload is only provable with the real setup and
unload path, so these drive async_setup_entry / async_unload_entry for real:

* the lockdown alarm listener (cognitive_core.ensure_lockdown runs even with
  the observer off) is removed on unload, and cognitive_core.stop() runs
  exactly once whether or not the observer is running,
* the voice-recognition provider is cleared on unload, and a reload leaves
  exactly the new one,
* nova.test_routing stays registered after unload (Phase 4: services live
  for the process lifetime) and a call then fails with not_loaded,
* the bootstrap task is cancelled on unload and a reload doesn't stack a
  second one,
* repeated unload and a failed observer start leave nothing behind,
* Home Assistant shutting down, which unloads nothing, stops Nova too.

No device is touched: there are no lock, alarm or cover entities here, and
nothing arms, disarms, unlocks or opens anything.
"""
import asyncio
import sys
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EVENT_HOMEASSISTANT_FINAL_WRITE
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util

from .ha_test_common import async_fire_time_changed
from .test_wiring_smoke import DOMAIN, _make_entry
from homeassistant.core import CoreState


@pytest.fixture(autouse=True)
def _restore_nova_config(hass):
    """Setup writes the entry's options into <config dir>/nova/config.json,
    and PHACC's testing_config dir is shared by every test in the run. Put
    the file back afterwards so observer_enabled here can't leak into other
    tests, and drop nova_config's cached copy."""
    import os
    from custom_components.nova import nova_config
    path = hass.config.path("nova", "config.json")
    before = None
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            before = fh.read()
    yield
    if before is None:
        if os.path.exists(path):
            os.remove(path)
    else:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(before)
    nova_config._cache = {}
    nova_config._loaded = False


def _live_bootstrap_tasks() -> list:
    return [t for t in asyncio.all_tasks()
            if t.get_name() == "nova_bootstrap" and not t.done()]


@pytest.fixture
def stop_calls(monkeypatch):
    """Count cognitive_core.stop() calls while still running the real one."""
    from custom_components.nova import cognitive_core
    real_stop = cognitive_core.stop
    calls = []

    async def _counting_stop():
        calls.append(1)
        await real_stop()

    monkeypatch.setattr(cognitive_core, "stop", _counting_stop)
    return calls


async def _setup(hass, **options):
    assert await async_setup_component(hass, "homeassistant", {})
    entry = _make_entry()
    if options:
        entry = type(entry)(domain=entry.domain, data=dict(entry.data), options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_observer_disabled_unload_removes_lockdown_listener(hass, stop_calls):
    from custom_components.nova import cognitive_core
    entry = await _setup(hass)
    assert entry.runtime_data.observer_running is False
    assert DOMAIN not in hass.data
    assert cognitive_core._CORE.alarm_unsub is not None
    listeners_loaded = hass.bus.async_listeners().get("state_changed", 0)

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()

    assert cognitive_core._CORE.alarm_unsub is None
    assert hass.bus.async_listeners().get("state_changed", 0) < listeners_loaded
    assert len(stop_calls) == 1


async def test_observer_enabled_unload_stops_core_once(hass, stop_calls):
    from custom_components.nova import observer

    async def _fake_start(hass_, config, entry=None):
        observer._STATE.running = True

    with patch.object(observer, "start", _fake_start):
        entry = await _setup(hass, observer_enabled=True)
    assert entry.runtime_data.observer_running is True
    assert DOMAIN not in hass.data

    with patch.object(observer, "stop", wraps=observer.stop) as obs_stop:
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
    assert obs_stop.await_count == 1
    assert len(stop_calls) == 1   # observer.stop owned it; unload didn't repeat it


async def test_reload_rebuilds_lockdown_with_new_config(hass, stop_calls):
    """Observer disabled. The alarm entity named here doesn't exist, so the
    startup alarm sync finds nothing to act on; no lockdown action runs."""
    from custom_components.nova import cognitive_core
    entry = await _setup(hass, security_alarm_entity="alarm_control_panel.first")
    mgr_first = cognitive_core._CORE.lockdown_mgr
    assert mgr_first.config.get("security_alarm_entity") == "alarm_control_panel.first"

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert cognitive_core._CORE.lockdown_mgr is None
    assert cognitive_core._CORE.hass is None
    listeners_unloaded = hass.bus.async_listeners().get("state_changed", 0)

    # Changed the way the panel changes it: config.json is Nova's source of
    # truth and wins over entry options (nova_config.py).
    from custom_components.nova import nova_config
    await hass.async_add_executor_job(
        nova_config.set, "security_alarm_entity", "alarm_control_panel.second")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    mgr_second = cognitive_core._CORE.lockdown_mgr
    assert mgr_second is not mgr_first
    assert mgr_second.hass is hass and cognitive_core._CORE.hass is hass
    assert mgr_second.config.get("security_alarm_entity") == "alarm_control_panel.second"
    assert cognitive_core._CORE.alarm_unsub is not None

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.bus.async_listeners().get("state_changed", 0) == listeners_unloaded
    assert cognitive_core._CORE.lockdown_mgr is None
    assert len(stop_calls) == 2   # once per unload


async def test_repeated_unload_is_safe(hass, stop_calls):
    from custom_components.nova import async_unload_entry, cognitive_core
    entry = await _setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    # A second direct unload of the same entry must not raise.
    await async_unload_entry(hass, entry)
    assert cognitive_core._CORE.alarm_unsub is None
    # Phase 4: unload never removes Nova's services.
    assert hass.services.has_service(DOMAIN, "test_routing")


async def test_failed_observer_start_leaves_nothing_behind(hass, stop_calls):
    from custom_components.nova import identity, observer

    async def _boom(hass_, config, entry=None):
        raise RuntimeError("observer failed to start")

    assert await async_setup_component(hass, "homeassistant", {})
    base = _make_entry()
    entry = type(base)(domain=base.domain, data=dict(base.data),
                       options={"observer_enabled": True})
    entry.add_to_hass(hass)
    with patch.object(observer, "start", _boom):
        result = await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert result is False
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert not hasattr(entry, "runtime_data")
    assert DOMAIN not in hass.data
    # Phase 4: the services outlive a failed setup; calls are rejected.
    assert hass.services.has_service(DOMAIN, "test_routing")
    assert hass.services.has_service(DOMAIN, "analyze_camera")
    assert not identity.has_voice_provider()
    assert _live_bootstrap_tasks() == []


async def test_voice_provider_cleared_on_unload_and_single_after_reload(hass):
    from custom_components.nova import identity
    entry = await _setup(hass)
    assert identity.has_voice_provider()
    first = identity._VOICE_PROVIDER

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not identity.has_voice_provider()

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert identity.has_voice_provider()
    assert identity._VOICE_PROVIDER is not first   # the new one, not a stale one

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert not identity.has_voice_provider()


async def test_test_routing_stays_registered_after_unload(hass):
    from homeassistant.exceptions import ServiceValidationError
    entry = await _setup(hass)
    assert hass.services.has_service(DOMAIN, "test_routing")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.services.has_service(DOMAIN, "test_routing")
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(DOMAIN, "test_routing", {}, blocking=True)
    assert err.value.translation_key == "not_loaded"


async def test_bootstrap_task_cancelled_on_unload_and_not_stacked(hass):
    """The pipeline-agent repair normally returns at once under PHACC, so it's
    held open here to stand in for the real 60-second agent wait (or a
    Supervisor voice download) still running when Nova unloads."""
    from custom_components.nova import bootstrap
    started = []

    async def _slow_repair(hass_):
        started.append(1)
        await asyncio.Event().wait()

    with patch.object(bootstrap, "async_ensure_pipeline_agent", _slow_repair):
        entry = await _setup(hass)
        assert len(_live_bootstrap_tasks()) == 1

        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert len(started) == 2
        assert len(_live_bootstrap_tasks()) == 1   # reload cancelled the first

        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        assert _live_bootstrap_tasks() == []


# ── Home Assistant shutting down ──────────────────────────────────────────────

def _called_by_nova(target) -> bool:
    """Whether Nova asked for this worker thread job, itself or as a listener
    Home Assistant runs in a worker thread."""
    frame = sys._getframe(2)
    while frame:
        if "custom_components/nova/" in frame.f_code.co_filename:
            return True
        frame = frame.f_back
    return "custom_components.nova" in (getattr(target, "__module__", None) or "")


async def test_nova_needs_no_worker_thread_once_home_assistant_has_closed(
        hass, monkeypatch, tmp_path):
    """Home Assistant ends its worker threads right after its close event, but
    timers and listeners run on until it exits. Every feature with one is on
    here. The state listener must stay until then: it announces smoke, leaks
    and the alarm."""
    from custom_components.nova import core_runtime, eufy, output_gate, recognition

    async def _loop_forever():
        await asyncio.Event().wait()

    monkeypatch.setattr(core_runtime, "_loop", _loop_forever)
    monkeypatch.setattr(eufy, "all_camera_roles", lambda _hass: {
        "camera.example_porch": {"ringing": "binary_sensor.example_ring"}})
    monkeypatch.setattr(recognition, "_write_log", lambda rows: None)
    monkeypatch.setattr(output_gate, "_mutes_path", lambda: str(tmp_path / "mutes.json"))
    sensors = {"binary_sensor.example_ring": "occupancy",
               "binary_sensor.example_porch_motion": "motion",
               "binary_sensor.example_mailbox": "opening",
               "binary_sensor.example_front_door": "door"}
    for entity_id, kind in sensors.items():
        hass.states.async_set(entity_id, "off", {"device_class": kind})
    hass.states.async_set("sensor.example_washer_power", "900", {"device_class": "power"})
    await _setup(hass, observer_enabled=True, package_detection=True)
    output_gate.shush(category="comfort", minutes=5)
    output_gate.reschedule_expiry()
    recognition._schedule_save()
    await hass.async_block_till_done()
    core = core_runtime._core()
    assert core.task and not core.task.done() and recognition._SAVE_HANDLE

    listening = []
    hass.bus.async_listen_once(EVENT_HOMEASSISTANT_FINAL_WRITE,
                               lambda _event: listening.append(core.unsub is not None))
    await hass.async_stop(force=True)
    assert listening == [True]
    assert core.task is None or core.task.done()

    late = []
    run = hass.loop.run_in_executor

    def _spy(executor, target, *args):
        if _called_by_nova(target):
            late.append(getattr(target, "__qualname__", repr(target)))
        return run(executor, target, *args)

    monkeypatch.setattr(hass.loop, "run_in_executor", _spy)
    for minutes in (1, 16, 61, 24 * 60 + 1):
        async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=minutes),
                                fire_all=True)
        await hass.async_block_till_done()
    for entity_id, kind in sensors.items():
        hass.states.async_set(entity_id, "on", {"device_class": kind})
    for event, data in (
            ("automation_triggered", {"entity_id": "automation.example", "name": "Example"}),
            ("automation_reloaded", {}), ("nest_event", {}), ("frigate_event", {}),
            ("entity_registry_updated", {"action": "update", "entity_id": "light.new",
                                         "old_entity_id": "light.old",
                                         "changes": {"entity_id": "light.old"}})):
        hass.bus.async_fire(event, data)
    await hass.async_block_till_done()
    assert sorted(set(late)) == []


# ── the platform question and provider holds ──────────────────────────────────

PLATFORM_QUESTION = "Can you reach Home Assistant?"


async def _ask(hass, text=PLATFORM_QUESTION):
    from custom_components.nova import local_engine
    return await local_engine.try_local(hass, text)


async def test_a_real_running_instance_is_reported_healthy(hass):
    assert hass.state is CoreState.running
    hass.states.async_set("sensor.test_temperature", "21")
    res = await _ask(hass)
    assert res is not None and res.success
    assert "is running and responding" in res.text
    assert "can see 1 entity." in res.text
    assert "right now" not in res.text


@pytest.mark.parametrize(("state", "word"), [
    (CoreState.not_running, "not running"),
    (CoreState.starting, "starting"),
    (CoreState.stopping, "stopping"),
    (CoreState.final_write, "shutting down"),
    (CoreState.stopped, "stopped"),
])
async def test_a_real_non_running_state_is_reported_as_such(hass, state, word):
    from custom_components.nova import local_engine
    hass.set_state(state)
    try:
        text = local_engine._platform_status(hass, "")
    finally:
        hass.set_state(CoreState.running)
    assert f"is {word} right now" in text
    assert "running and responding" not in text


async def test_a_presence_question_still_answers_presence(hass):
    res = await _ask(hass, "Who is home?")
    assert res is not None
    assert "Home Assistant" not in res.text


async def test_holds_are_owned_by_the_runtime_and_reset_by_reload(hass):
    from custom_components.nova.cognitive.coordinator import _provider_holds
    from custom_components.nova.runtime import clear_runtime

    entry = await _setup(hass)
    first = entry.runtime_data.provider_holds
    assert _provider_holds(hass) is first and len(first) == 0
    first.hold("sig-a")
    assert _provider_holds(hass).held("sig-a")          # same loaded runtime

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    second = entry.runtime_data.provider_holds
    assert second is not first
    assert len(first) == 0                               # unload cleared the old one
    assert not second.held("sig-a") and _provider_holds(hass) is second

    second.hold("sig-b")
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(second) == 0 and not hasattr(entry, "runtime_data")
    assert _provider_holds(hass) is None                 # nothing module-level remains
    clear_runtime(entry)                                 # idempotent
