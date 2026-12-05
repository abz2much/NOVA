"""Home Assistant's test helpers, from whichever test package is installed.

The newest Home Assistant is tested with pytest-homeassistant, which Home
Assistant publishes itself. The minimum Home Assistant (2026.10.0) predates
it, so that job keeps the retired PHACC (pytest-homeassistant-custom-component)
release that pins it. The two must never share a venv. Test modules import
these helpers from here, not from either package.
"""
try:
    from pytest_homeassistant.common import (  # noqa: F401
        MockConfigEntry,
        async_fire_time_changed,
        async_mock_service,
    )
except ImportError:
    from pytest_homeassistant_custom_component.common import (  # noqa: F401
        MockConfigEntry,
        async_fire_time_changed,
        async_mock_service,
    )
