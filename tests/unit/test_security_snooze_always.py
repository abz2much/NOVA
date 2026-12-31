"""Security watch: Snooze always (a permanent snooze).
A finding snoozed for good is never sent again and leaves the findings for
a Snoozed list, where an administrator can turn it back on."""
import pytest

DAY = 86400.0
T0 = 1_000_000.0
SETTINGS = {"security_watch_enabled": True, "security_watch_ha": True,
            "security_watch_radio": True, "security_watch_network": True}
ADMIN = {"id": "u1", "name": "Alex", "is_admin": True, "active": True, "system": False}
FID = "cloud_remote_ui_on:remote"


class FakeDeliver:
    def __init__(self):
        self.requests = []

    async def __call__(self, hass, req, push=None):
        self.requests.append(req)
        return type("Outcome", (), {"pushed": ["phone"]})()


@pytest.fixture
def setup(load, tmp_path):
    w = load("security.watch")
    inv = load("security.inventory").Inventory(tmp_path / "s.db")
    facts = {"auth_users": [ADMIN], "auth_tokens": [], "cloud_remote_ui": True}
    deliver = FakeDeliver()

    async def collect(hass, salt):
        return dict(facts)
    watch = w.SecurityWatch(object(), inv, deliver=deliver, collectors={"ha": collect},
                            run_in_executor=None, has_phone=lambda req: True)
    watch._context = lambda hass: {"away": False, "night": False, "people_tracked": 1}
    return w, watch, deliver


async def test_snooze_always_is_never_sent_again(setup):
    w, watch, deliver = setup
    await watch.run_once(SETTINGS, T0)
    await watch.snooze_finding(FID, T0 + 60, days=None)
    for day in range(1, 40, 7):
        await watch.run_once(SETTINGS, T0 + day * DAY)
    assert len(deliver.requests) == 1                      # the summary only


async def test_a_snoozed_finding_moves_to_the_snoozed_list(setup):
    w, watch, deliver = setup
    await watch.run_once(SETTINGS, T0)
    await watch.snooze_finding(FID, T0 + 60, days=None)
    for report in (watch.last_report, await watch.run_once(SETTINGS, T0 + 300)):
        admin = w.report_view(report, admin=True)
        assert FID not in [f["fid"] for f in admin["findings"]]
        (snoozed,) = admin["snoozed"]
        assert snoozed["fid"] == FID and snoozed["always"] is True and snoozed["title"]
        other = w.report_view(report, admin=False)
        assert other["findings"] == [] and "snoozed" not in other


async def test_unsnooze_brings_it_back(setup):
    w, watch, deliver = setup
    await watch.run_once(SETTINGS, T0)
    await watch.snooze_finding(FID, T0 + 60, days=None)
    await watch.snooze_finding(FID, T0 + 120, days=0)
    admin = w.report_view(watch.last_report, admin=True)
    assert [f["fid"] for f in admin["findings"]] == [FID] and admin["snoozed"] == []
    await watch.run_once(SETTINGS, T0 + 2 * DAY)
    assert len(deliver.requests) == 2                      # the daily repeat is back


async def test_a_day_snooze_is_listed_with_its_end(setup):
    w, watch, deliver = setup
    await watch.run_once(SETTINGS, T0)
    await watch.snooze_finding(FID, T0 + 60)
    (snoozed,) = w.report_view(watch.last_report, admin=True)["snoozed"]
    assert snoozed["always"] is False and snoozed["until"] == T0 + 60 + DAY


# ── 7 Dec 2026, owner approved: Snooze always covers what was there ──────────
# A one-off event (a new token) cannot be snoozed for good, and a group
# finding snoozed for good speaks again when what it covers changes.
NEW_TOKEN = "new_admin_or_token:token:t3"
TOKENS = "long_lived_token_old:tokens"


def _token(i, age_days=400):
    return {"id": f"t{i}", "type": "long_lived_access_token", "client_name": f"Script {i}",
            "created": T0 - age_days * DAY}


@pytest.fixture
def group(load, tmp_path):
    w = load("security.watch")
    inv = load("security.inventory").Inventory(tmp_path / "s.db")
    facts = {"auth_users": [ADMIN], "auth_tokens": [_token(1), _token(2, age_days=1)]}
    deliver = FakeDeliver()

    async def collect(hass, salt):
        return dict(facts)
    watch = w.SecurityWatch(object(), inv, deliver=deliver, collectors={"ha": collect},
                            run_in_executor=None, has_phone=lambda req: True)
    watch._context = lambda hass: {"away": False, "night": False, "people_tracked": 1}
    return w, watch, deliver, facts, inv


async def test_a_one_off_event_cannot_be_snoozed_for_good(group):
    w, watch, deliver, facts, inv = group
    await watch.run_once(SETTINGS, T0)
    facts["auth_tokens"].append(_token(3, age_days=0))
    await watch.run_once(SETTINGS, T0 + 300)
    with pytest.raises(ValueError):
        await watch.snooze_finding(NEW_TOKEN, T0 + 360, days=None)
    await watch.snooze_finding(NEW_TOKEN, T0 + 360)             # a day is still fine
    assert [f for f, _ in watch.last_report.snoozed if f.fid == NEW_TOKEN]


async def test_a_group_finding_that_changes_speaks_again(group):
    w, watch, deliver, facts, inv = group
    await watch.run_once(SETTINGS, T0)
    await watch.snooze_finding(TOKENS, T0 + 60, days=None)
    await watch.run_once(SETTINGS, T0 + 2 * DAY)          # unchanged: silent
    sent = len(deliver.requests)
    facts["auth_tokens"] = [_token(1), _token(2)]          # a known token grows old
    report = await watch.run_once(SETTINGS, T0 + 2 * DAY + 300)
    assert len(deliver.requests) == sent + 1
    assert TOKENS in [f.fid for f in report.findings]
    assert TOKENS not in [f.fid for f, _ in report.snoozed]
    assert not (inv.finding_state()[TOKENS].get("snoozed_until") or 0)


async def test_an_older_snooze_always_learns_what_it_covers(group):
    w, watch, deliver, facts, inv = group
    await watch.run_once(SETTINGS, T0)
    inv.snooze(TOKENS, w.ALWAYS_UNTIL)                     # stored before fingerprints
    await watch.run_once(SETTINGS, T0 + 2 * DAY)
    assert TOKENS in [f.fid for f, _ in watch.last_report.snoozed]
    sent = len(deliver.requests)
    facts["auth_tokens"] = [_token(1), _token(2)]
    await watch.run_once(SETTINGS, T0 + 2 * DAY + 300)
    assert len(deliver.requests) == sent + 1


def test_a_security_db_from_before_fingerprints_upgrades(load, tmp_path):
    import sqlite3
    path = tmp_path / "s.db"
    old = sqlite3.connect(path)
    old.execute("CREATE TABLE security_findings (fid TEXT PRIMARY KEY, first_seen REAL, "
                "last_alerted REAL, resolved REAL, snoozed_until REAL)")
    old.execute("INSERT INTO security_findings (fid, snoozed_until) VALUES (?, 1e12)", (FID,))
    old.commit()
    old.close()
    inv = load("security.inventory").Inventory(path)
    assert inv.finding_state()[FID]["snoozed_print"] is None
    inv.snooze(FID, 1e12, "abc")
    assert inv.finding_state()[FID]["snoozed_print"] == "abc"
