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
        MockModule,
        async_fire_time_changed,
        async_mock_service,
        mock_config_flow,
        mock_integration,
        mock_platform,
    )
except ImportError:
    from pytest_homeassistant_custom_component.common import (  # noqa: F401
        MockConfigEntry,
        MockModule,
        async_fire_time_changed,
        async_mock_service,
        mock_config_flow,
        mock_integration,
        mock_platform,
    )


class _HarmlessScripts:
    """Stands in for the script component when a test registers fake script
    services: every script it is asked about only turns a light on, so the
    gate (indirect_guard, 9.11.0) reads it and finds no guard lowered."""

    def get_entity(self, entity_id):
        import types
        light = [{"action": "light.turn_on", "target": {"entity_id": "light.hall"}}]
        return types.SimpleNamespace(script=types.SimpleNamespace(sequence=light))


def harmless_scripts(hass):
    """For tests that fake the script services: make each script readable and
    harmless, as a real one that turns on the heating would be."""
    hass.data["script"] = _HarmlessScripts()
