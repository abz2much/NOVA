"""Integration-layer conftest.

The unit suite (tests/unit/) uses hand-rolled fakes for speed. This layer is for
the small number of tests that need a REAL Home Assistant instance — config-flow
validation, actual entity/service registration, the setup path — where a fake
can't credibly prove the integration loads.

It relies on Home Assistant's test package for the real `hass` fixture:
`pytest-homeassistant` for the newest Home Assistant, and the retired
`pytest-homeassistant-custom-component` (PHACC) release that pins the minimum
Home Assistant, which predates the new package. Never install both in one
venv. The package is heavy and version-pinned, so it is NOT required for the
unit suite; these tests skip cleanly when neither is present.

    pip install pytest-homeassistant

Must run in its OWN venv, never the one used for tests/unit/ — the package pulls in
the real `homeassistant` package, which collides with tests/unit/'s
hand-rolled fakes and sys.modules stubs (confirmed live: installing PHACC
into the shared dev venv took 1634 passing unit tests to 1465 errors).
"""

# The hass fixture uses one shared config folder: tests/testing_config in this
# repo with pytest-homeassistant (ignored by git), or testing_config inside the
# installed PHACC package. Nova's setup writes config.json, secrets.yaml and
# nova.db there. It is not reset
# between runs, so a test that reads keys or config must isolate them (see
# test_new_choices_beat_a_leftover_config_json_after_real_setup).

import importlib.util
import os
import sys

import pytest

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Skip this entire directory unless a Home Assistant test package is installed.
if not any(importlib.util.find_spec(name) for name in
           ("pytest_homeassistant", "pytest_homeassistant_custom_component")):
    pytest.skip("install pytest-homeassistant to run integration tests",
                allow_module_level=True)

from .ha_test_common import MockConfigEntry  # noqa: E402,F401  (re-exported for test modules)
from .loop_guard import watch  # noqa: E402


def _enable_custom_components() -> None:
    """Make `custom_components/nova` importable by `hass`.

    PHACC ships its OWN dummy `custom_components/__init__.py` package (under
    testing_config/) for its own example tests, and — confirmed live —
    something in PHACC's plugin bootstrap imports it before any conftest or
    test code runs, caching it in sys.modules. Because it's a real (non-
    namespace) package, ITS __path__ is what Home Assistant's loader scans;
    sys.path order is irrelevant once a module is already cached, so fixing
    sys.path here (tried first; kept as a no-op-if-already-there safety net)
    doesn't help on its own. __path__ is a plain mutable list even on a
    regular package, though, so appending this repo's custom_components
    directory to the ALREADY-CACHED module's __path__ makes HA's loader
    (which iterates every entry in __path__, not just the first) see
    custom_components/nova too. Without this, loader.
    async_get_custom_components(hass) returns {} and HA logs a generic
    "Integration not found" with no hint why.
    """
    if sys.path[0] != _REPO_ROOT:
        sys.path.insert(0, _REPO_ROOT)
    import custom_components
    real_dir = os.path.join(_REPO_ROOT, "custom_components")
    if real_dir not in list(custom_components.__path__):
        custom_components.__path__.append(real_dir)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """PHACC gate: makes `custom_components/nova` importable by `hass`.
    See :func:`_enable_custom_components` for why this mutation is needed."""
    _enable_custom_components()
    yield


@pytest.fixture(scope="session", autouse=True)
def _prestart_nova_log_writer():
    """Start Nova's persistent-log background thread once per session, before
    any test's PHACC thread-leak snapshot is taken.

    ws_log.py's _ensure_writer() (re-exported by websocket.py) lazily starts a daemon thread ("nova-log-
    writer") the first time anything logs through nova_log() during setup.
    It's an intentional once-per-process thread with no shutdown path — it's
    meant to outlive every config entry and die only with the process, same
    as a logging handler would. PHACC's per-test cleanup fixture snapshots
    threading.enumerate() before each test and fails the test if a new thread
    is still alive after — so whichever test happened to trigger it first
    would fail teardown for a thread that was never a leak. Starting it here,
    at session scope, makes it part of every test's "before" snapshot instead.
    """
    _enable_custom_components()
    from custom_components.nova import websocket as _ws
    _ws._ensure_writer()


@pytest.fixture(autouse=True)
def _isolated_situations(tmp_path, monkeypatch):
    """Each test gets its own situations.json and starts with no remembered
    parcels (8.29.0).

    Since 8.24.0 Nova saves open situations, a delivered parcel among them
    for 24 hours, and restores them at setup. In the shared testing_config
    folder above, a parcel one run saved was restored by the next run, so a
    test that delivers a parcel saw no new delivery and failed for 24 hours
    after any earlier local run. That looked like a time of day problem; it
    was leftover state. CI always starts clean, which is why it passed there.
    """
    _enable_custom_components()
    from custom_components.nova import package_monitor, situations
    monkeypatch.setattr(situations, "STATE_FILE", str(tmp_path / "situations.json"))
    for remembered in (package_monitor._STATE, package_monitor._LAST_SPOKEN,
                       package_monitor._TRIGGER_LAST):
        remembered.clear()
    yield
    for remembered in (package_monitor._STATE, package_monitor._LAST_SPOKEN,
                       package_monitor._TRIGGER_LAST):
        remembered.clear()


@pytest.fixture(autouse=True)
def _no_ollama_network(monkeypatch):
    """Nova's default provider is a local Ollama server. A test that runs the
    agent without its own fake provider would try a real connection; newer
    Home Assistant test runs fail any test that opens a socket. The call
    fails here at once, as it did when the socket was refused."""
    _enable_custom_components()
    from custom_components.nova.providers import ollama

    def _no_network(request, timeout):
        raise ConnectionRefusedError("no network in tests")
    monkeypatch.setattr(ollama, "_urlopen", _no_network)
    yield


@pytest.fixture(autouse=True)
def _no_cognitive_loop(monkeypatch):
    """The cognitive core starts on every install since 8.41.0, and its
    30 second loop never returns. A test that waits for background tasks
    (async_block_till_done(wait_background_tasks=True)) would wait on it
    forever. Here the loop returns at once; the core's state listener, hazard
    alarms and start/stop still run, and a test that needs a tick calls
    core_runtime._tick() itself."""
    _enable_custom_components()
    from custom_components.nova import core_runtime

    async def _no_loop():
        return None
    monkeypatch.setattr(core_runtime, "_loop", _no_loop)
    yield


@pytest.fixture(autouse=True)
def slow_work_on_the_loop(monkeypatch):
    """Fails a test in which Nova did slow work on the main loop."""
    seen = watch(monkeypatch)
    yield seen
    assert not seen, "slow work on Home Assistant's main loop:\n" + "\n".join(sorted(set(seen)))
