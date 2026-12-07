"""Security watch: quiet hours. A low
finding waits for quiet hours to end; so does a daily repeat of a problem
already reported. A new medium or high finding is sent at once."""
import pytest

DAY = 86400.0
T0 = 1_000_000.0
SETTINGS = {"security_watch_enabled": True, "security_watch_ha": True,
            "security_watch_radio": True, "security_watch_network": True}
ADMIN = {"id": "u1", "name": "Alex", "is_admin": True, "active": True, "system": False}


class FakeDeliver:
    def __init__(self):
        self.requests = []

    async def __call__(self, hass, req, push=None):
        self.requests.append(req)
        return type("Outcome", (), {"pushed": ["phone"]})()


@pytest.fixture
def make(load, tmp_path):
    w = load("security.watch")
    inv_mod = load("security.inventory")

    def build(facts, deliver, clock):
        async def collect(hass, salt):
            return dict(facts)
        watch = w.SecurityWatch(object(), inv_mod.Inventory(tmp_path / "s.db"), deliver=deliver,
                                collectors={"ha": collect}, run_in_executor=None,
                                has_phone=lambda req: True)
        watch._context = lambda hass: {"away": False, "night": clock["night"],
                                       "people_tracked": 1}
        return watch
    return build


async def test_a_daily_repeat_waits_for_quiet_hours_to_end(make):
    facts = {"auth_users": [ADMIN], "auth_tokens": [], "cloud_remote_ui": False}
    clock, deliver = {"night": False}, FakeDeliver()
    watch = make(facts, deliver, clock)
    await watch.run_once(SETTINGS, T0)                     # summary
    facts["cloud_remote_ui"] = True
    await watch.run_once(SETTINGS, T0 + 300)               # reported
    assert len(deliver.requests) == 2
    clock["night"] = True
    await watch.run_once(SETTINGS, T0 + DAY + 600)         # repeat due, at night
    assert len(deliver.requests) == 2
    clock["night"] = False
    await watch.run_once(SETTINGS, T0 + DAY + 900)         # morning
    assert len(deliver.requests) == 3
    assert "Home Assistant Cloud" in deliver.requests[-1].message


async def test_a_new_low_finding_waits_for_quiet_hours_to_end(make):
    facts = {"auth_users": [ADMIN], "auth_tokens": [], "cloud_remote_ui": False}
    clock, deliver = {"night": False}, FakeDeliver()
    watch = make(facts, deliver, clock)
    await watch.run_once(SETTINGS, T0)
    clock["night"] = True
    facts["cloud_remote_ui"] = True                        # low
    await watch.run_once(SETTINGS, T0 + 300)
    assert len(deliver.requests) == 1
    clock["night"] = False
    await watch.run_once(SETTINGS, T0 + 600)
    assert len(deliver.requests) == 2


async def test_a_new_medium_finding_is_sent_at_night(make):
    facts = {"auth_users": [ADMIN], "auth_tokens": []}
    clock, deliver = {"night": False}, FakeDeliver()
    watch = make(facts, deliver, clock)
    await watch.run_once(SETTINGS, T0)
    clock["night"] = True
    facts["auth_users"] = [ADMIN, dict(ADMIN, id="u9", name="Intruder")]
    await watch.run_once(SETTINGS, T0 + 300)
    assert len(deliver.requests) == 2 and "Intruder" in deliver.requests[-1].message
