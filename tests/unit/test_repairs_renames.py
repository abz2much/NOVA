"""Entity renames, remembered for 90 days so a repair or Setup Doctor can say
"renamed to X" instead of "missing"."""
import types

import pytest

DAY = 86400.0
T0 = 1_000_000.0


@pytest.fixture
def r(load):
    return load("repairs.renames")


@pytest.fixture
def store(r, tmp_path):
    return r.RenameStore(tmp_path / "renames.json")


def test_lookup_follows_chain(store):
    store.record("sensor.a", "sensor.b", T0)
    store.record("sensor.b", "sensor.c", T0 + DAY)
    assert store.lookup("sensor.a", T0 + 2 * DAY) == ("sensor.c", T0 + DAY)
    assert store.lookup("sensor.zzz", T0) is None


def test_renamed_back_is_not_called_renamed(store):
    store.record("sensor.a", "sensor.b", T0)
    store.record("sensor.b", "sensor.a", T0 + DAY)
    assert store.lookup("sensor.a", T0 + 2 * DAY) is None
    assert store.lookup("sensor.b", T0 + 2 * DAY) == ("sensor.a", T0 + DAY)


def test_entry_older_than_90_days_is_dropped(r, tmp_path):
    first = r.RenameStore(tmp_path / "renames.json")
    first.record("sensor.a", "sensor.b", T0)
    again = r.RenameStore(tmp_path / "renames.json")
    assert again.lookup("sensor.a", T0 + 89 * DAY) == ("sensor.b", T0)
    assert again.lookup("sensor.a", T0 + 91 * DAY) is None


def test_listener_records_only_renames(r, store):
    seen = {}

    class Bus:
        def async_listen(self, event_type, cb):
            seen["cb"] = cb
            return lambda: None

    hass = types.SimpleNamespace(bus=Bus(), async_add_executor_job=None,
                                 async_create_task=lambda coro: coro.close())
    calls = []
    r.async_listen(hass, store, write=lambda *a: calls.append(a))
    seen["cb"](types.SimpleNamespace(data={"action": "update", "entity_id": "light.x"}))
    seen["cb"](types.SimpleNamespace(data={"action": "update", "entity_id": "light.new",
                                           "old_entity_id": "light.old"}))
    assert [c[:2] for c in calls] == [("light.old", "light.new")]


def test_describe_says_when(r, store):
    store.record("sensor.a", "sensor.b", T0)
    assert r.describe("sensor.a", store, T0).startswith("renamed to sensor.b on ")
