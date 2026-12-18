"""Update approvals: which updates count, when Nova tells, the one message
per batch, what an administrator's tap may do, and the restart question.
Off until switched on; integration updates from the Marketplace and HACS
only; installs and restarts only as the administrator who tapped."""
import types

import pytest

T0 = 1_000_000.0
ADMIN, KID = "u-admin", "u-kid"


def state(eid, on=True, installed="1.0.0", latest="1.1.0", name=None, url=None):
    return types.SimpleNamespace(
        entity_id=eid, state="on" if on else "off",
        attributes={"friendly_name": name or eid.split(".")[1].replace("_", " ").title(),
                    "installed_version": installed, "latest_version": latest,
                    "release_url": url})


class Reg:
    def __init__(self, rows):
        self.rows = rows

    def async_get(self, key):
        return self.rows.get(key)


def registries(*specs):
    """specs: (entity_id, platform, model, unique_id)."""
    entities, devices = {}, {}
    for eid, platform, model, uid in specs:
        entities[eid] = types.SimpleNamespace(platform=platform, device_id=f"d-{eid}",
                                              unique_id=uid)
        devices[f"d-{eid}"] = types.SimpleNamespace(model=model)
    return Reg(entities), Reg(devices)


@pytest.fixture
def w(load):
    return load("updates.watch")


def test_only_integration_updates_from_the_two_stores_count(w):
    ents, devs = registries(
        ("update.demo_lights", "marketplace", "integration", "11"),
        ("update.demo_hacs", "hacs", "integration", "4242"),
        ("update.demo_card", "marketplace", "plugin", "12"),
        ("update.demo_theme", "hacs", "theme", "13"),
        ("update.demo_other", "some_other", "integration", "14"),
        ("update.demo_off", "marketplace", "integration", "15"))
    states = [state("update.demo_lights"), state("update.demo_hacs", installed="2.0.0", latest="2.1.0"),
              state("update.demo_card"), state("update.demo_theme"), state("update.demo_other"),
              state("update.demo_off", on=False)]
    got = w.find_candidates(None, states=states, entities=ents, devices=devs)
    assert [c.entity_id for c in got] == ["update.demo_hacs", "update.demo_lights"]


def test_candidate_key_is_entity_and_latest_version(w):
    ents, devs = registries(("update.demo_hacs", "hacs", "integration", "4242"))
    c = w.find_candidates(None, states=[state("update.demo_hacs", installed="2.0.0", latest="2.1.0",
                                              url="https://example.invalid/r")],
                          entities=ents, devices=devs)[0]
    assert c.key == "update.demo_hacs|2.1.0"
    assert (c.installed, c.latest, c.unique_id, c.platform) == ("2.0.0", "2.1.0", "4242", "hacs")
    assert (c.name, c.release_url) == ("Demo Hacs", "https://example.invalid/r")


def test_an_entity_with_no_registry_entry_or_no_device_is_skipped(w):
    ents, devs = registries(("update.demo_lights", "marketplace", "integration", "11"))
    devs.rows.clear()
    orphan = state("update.demo_orphan")
    assert w.find_candidates(None, states=[orphan, state("update.demo_lights")],
                             entities=ents, devices=devs) == []


def test_setting_is_off_by_default(load):
    assert load("settings_schema").default("update_approvals_enabled") is False
