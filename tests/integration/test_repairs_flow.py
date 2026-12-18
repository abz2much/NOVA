"""The fix runner against Home Assistant's real repairs flow manager: an
allow-listed menu fix runs end to end, and a kind whose fix is now another
class is refused before that fix's first step runs."""
import types

from homeassistant.components.repairs import RepairsFlow
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.nova.repairs import flows
from custom_components.nova.repairs.kinds import AllowEntry

from .ha_test_common import MockModule, mock_integration, mock_platform

STEPS = []


class FakeMenuFlow(RepairsFlow):
    async def async_step_init(self, user_input=None):
        STEPS.append("init")
        return self.async_show_menu(step_id="init", menu_options=["remove", "ignore"])

    async def async_step_remove(self, user_input=None):
        STEPS.append("remove")
        return self.async_create_entry(data={})

    async def async_step_ignore(self, user_input=None):
        # As Spook's: ignore the issue, then abort so the ignore sticks.
        ir.async_ignore_issue(self.hass, "fake_cleanup", self.issue_id, True)
        return self.async_abort(reason="issue_ignored")


async def _setup(hass, flow_class):
    STEPS.clear()
    mock_integration(hass, MockModule("fake_cleanup"))

    async def async_create_fix_flow(hass_, issue_id, data):
        STEPS.append("built")
        return flow_class()
    mock_platform(hass, "fake_cleanup.repairs",
                  types.SimpleNamespace(async_create_fix_flow=async_create_fix_flow))
    assert await async_setup_component(hass, "fake_cleanup", {})
    assert await async_setup_component(hass, "repairs", {})
    ir.async_create_issue(hass, "fake_cleanup", "i1", is_fixable=True,
                          severity=ir.IssueSeverity.WARNING, translation_key="unused_thing")
    return types.SimpleNamespace(domain="fake_cleanup", issue_id="i1")


ENTRY = AllowEntry(FakeMenuFlow.__module__, "FakeMenuFlow", ("remove", "ignore"))


async def test_allow_listed_menu_fix_runs(hass):
    issue = await _setup(hass, FakeMenuFlow)
    assert await flows.run(hass, issue, ENTRY, "remove") == "fixed"
    assert STEPS == ["built", "init", "remove"]
    assert ir.async_get(hass).async_get_issue("fake_cleanup", "i1") is None


async def test_changed_class_is_refused_before_first_step(hass):
    class OtherFlow(FakeMenuFlow):
        pass
    issue = await _setup(hass, OtherFlow)
    assert await flows.run(hass, issue, ENTRY, "remove") == "refused"
    assert STEPS == ["built"]      # the fake's fix was built, its first step never ran
    assert ir.async_get(hass).async_get_issue("fake_cleanup", "i1") is not None


async def test_keep_it_that_ignores_reports_ignored(hass):
    issue = await _setup(hass, FakeMenuFlow)
    assert await flows.run(hass, issue, ENTRY, "ignore") == "ignored"
    assert ir.async_get(hass).async_get_issue("fake_cleanup", "i1").dismissed_version is not None
