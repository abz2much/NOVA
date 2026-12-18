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


def test_describe_uses_home_assistant_s_time_zone(r, store, monkeypatch):
    import datetime as _dt
    import sys
    plus12 = _dt.timezone(_dt.timedelta(hours=12))
    monkeypatch.setattr(sys.modules["homeassistant.util.dt"], "as_local",
                        lambda value: value.astimezone(plus12))
    at = _dt.datetime(2026, 12, 18, 13, 0, tzinfo=_dt.timezone.utc).timestamp()
    store.record("sensor.a", "sensor.b", at)
    assert r.describe("sensor.a", store, at) == "renamed to sensor.b on 19 Dec"


def test_renames_arriving_together_are_all_kept(store):
    # Renaming a device renames its entities: one executor job each, at once.
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda i: store.record(f"light.old_{i}", f"light.new_{i}", T0),
                      range(12)))
    assert all(store.lookup(f"light.old_{i}", T0) for i in range(12))
