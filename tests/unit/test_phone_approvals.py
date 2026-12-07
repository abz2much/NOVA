"""Phone approvals (9.3.0): the Approve, Always, Reject and Undo buttons on a
suggestion's phone notification. Only this install's buttons and only an
administrator's taps act; a suggestion already handled is left alone."""
import pytest

HOUR = 3600.0
T0 = 1_000_000.0
TOKEN = "ab12cd34"


class FakeStore:
    """The suggestions the handler reads and changes, by id."""
    def __init__(self):
        self.rows = {7: {"id": 7, "status": "pending", "description": "Porch light at dusk",
                         "automation_yaml": "OLD YAML"}}
        self.installs = {}        # sid -> (automation_id, installed_at)
        self.always, self.undone = [], []
        self.updates, self.previous = {}, {}

    def get(self, sid):
        return self.rows.get(sid)

    def set_always(self, sid):
        self.always.append(sid)

    def installed(self, sid):
        return self.installs.get(sid)

    def undo(self, sid):
        self.undone.append(sid)
        self.rows[sid]["status"] = "dismissed"

    # Always swaps: sid -> newer yaml; sid -> the version it replaced.

    def always_updates(self):
        return [dict(self.rows[sid], always_update=y) for sid, y in self.updates.items()]

    def previous_version(self, sid):
        return self.previous.get(sid)

    def swapped(self, sid, new_id, new_yaml, old_id, old_yaml, installed_at):
        self.updates.pop(sid, None)
        self.previous[sid] = old_yaml
        self.installs[sid] = (new_id, installed_at)

    def unswapped(self, sid, restored_id, installed_at):
        self.previous.pop(sid, None)
        self.always.remove(sid) if sid in self.always else None
        self.installs[sid] = (restored_id, installed_at)

    def unphoned(self):
        return [r for r in self.rows.values()
                if r["status"] == "pending" and not r.get("phoned")]

    def mark_phoned(self, sids):
        for sid in sids:
            self.rows[sid]["phoned"] = True


@pytest.fixture
def phone(load):
    mod = load("automation.phone_approvals")
    store, acts, removed, sent = FakeStore(), [], [], []
    admins = {"admin"}
    clock = {"now": T0}

    async def act(sid, action):
        acts.append((sid, action))
        if action == "approve":
            store.rows[sid]["status"] = "installed"
            store.installs[sid] = ("nova_auto_porch_1", clock["now"])
            return {"ok": True, "installed": True, "alias": "Nova · Porch light",
                    "automation_id": "nova_auto_porch_1"}
        store.rows[sid]["status"] = "dismissed"
        return {"ok": True}

    remove_result = {"removed": True}

    async def remove(automation_id):
        removed.append(automation_id)
        return dict(remove_result)

    reach = {"phones": ["mobile_app_alex"]}

    async def send(payload):
        sent.append(payload)
        return list(reach["phones"])

    swaps = []

    async def swap(old_id, new_yaml):
        swaps.append((old_id, new_yaml))
        return {"swapped": True, "automation_id": f"nova_auto_v{len(swaps)}",
                "alias": "Nova · Porch light"}

    async def is_admin(user_id):
        return user_id in admins

    handler = mod.PhoneApprovals(token=TOKEN, store=store, act=act, remove=remove,
                                 send=send, is_admin=is_admin, io=None, swap=swap,
                                 now=lambda: clock["now"])
    return type("P", (), dict(mod=mod, h=handler, store=store, acts=acts, removed=removed,
                              sent=sent, clock=clock, remove_result=remove_result,
                              swaps=swaps, reach=reach))


def _tap(p, kind, sid=7, token=TOKEN):
    return f"{p.mod.PREFIX}{kind}_{token}_{sid}"


def _button_ids(payload):
    return [a["action"] for a in payload["data"].get("actions", [])]


def test_a_suggestion_gets_approve_always_reject(phone):
    buttons = phone.mod.suggestion_buttons(TOKEN, 7)
    assert [b["title"] for b in buttons] == ["Approve", "Always", "Reject"]
    assert [b["action"] for b in buttons] == [
        _tap(phone, k) for k in ("APPROVE", "ALWAYS", "REJECT")]


@pytest.mark.parametrize("action, user", [
    ("NOVA_SUGGEST_APPROVE_ffffffff_7", "admin"),   # another install's button
    ("NOVA_SEC_TRUST_ab12cd34_x", "admin"),          # another feature's button
    ("NOVA_SUGGEST_APPROVE_ab12cd34_seven", "admin"),
    ("NOVA_SUGGEST_APPROVE_ab12cd34_7", "guest"),    # not an administrator
    ("NOVA_SUGGEST_APPROVE_ab12cd34_7", None),
])
async def test_only_this_installs_buttons_from_an_admin_act(phone, action, user):
    assert await phone.h.handle_action(action, user) is False
    assert phone.acts == [] and phone.sent == []


async def test_approve_installs_and_offers_undo(phone):
    assert await phone.h.handle_action(_tap(phone, "APPROVE"), "admin") is True
    assert phone.acts == [(7, "approve")] and phone.store.always == []
    reply = phone.sent[-1]
    assert "Porch light" in reply["message"] and "24 hours" in reply["message"]
    assert _button_ids(reply) == [_tap(phone, "UNDO")]
    assert reply["data"]["tag"] == "nova_suggestion_7"


async def test_always_installs_and_remembers(phone):
    await phone.h.handle_action(_tap(phone, "ALWAYS"), "admin")
    assert phone.acts == [(7, "approve")] and phone.store.always == [7]
    assert _button_ids(phone.sent[-1]) == [_tap(phone, "UNDO")]


async def test_an_approval_that_installs_nothing_says_why(phone):
    async def advisory(sid, action):
        phone.acts.append((sid, action))
        return {"ok": True, "installed": False, "reason": "kept as advice"}
    phone.h._act = advisory
    await phone.h.handle_action(_tap(phone, "ALWAYS"), "admin")
    assert "kept as advice" in phone.sent[-1]["message"]
    assert _button_ids(phone.sent[-1]) == [] and phone.store.always == []


async def test_reject_dismisses(phone):
    await phone.h.handle_action(_tap(phone, "REJECT"), "admin")
    assert phone.acts == [(7, "dismiss")]
    assert _button_ids(phone.sent[-1]) == []


@pytest.mark.parametrize("kind", ["APPROVE", "ALWAYS", "REJECT"])
async def test_a_suggestion_handled_elsewhere_is_left_alone(phone, kind):
    phone.store.rows[7]["status"] = "dismissed"     # handled in the panel
    assert await phone.h.handle_action(_tap(phone, kind), "admin") is True
    assert phone.acts == [] and "already" in phone.sent[-1]["message"]


async def test_undo_within_a_day_removes_the_automation(phone):
    await phone.h.handle_action(_tap(phone, "ALWAYS"), "admin")
    phone.clock["now"] += 23 * HOUR
    await phone.h.handle_action(_tap(phone, "UNDO"), "admin")
    assert phone.removed == ["nova_auto_porch_1"] and phone.store.undone == [7]
    assert "removed" in phone.sent[-1]["message"]


async def test_undo_after_a_day_is_refused(phone):
    await phone.h.handle_action(_tap(phone, "APPROVE"), "admin")
    phone.clock["now"] += 25 * HOUR
    await phone.h.handle_action(_tap(phone, "UNDO"), "admin")
    assert phone.removed == [] and phone.store.undone == []
    assert "panel" in phone.sent[-1]["message"]


async def test_undo_that_cannot_remove_keeps_the_suggestion_installed(phone):
    await phone.h.handle_action(_tap(phone, "APPROVE"), "admin")
    phone.remove_result.update(removed=False, reason="it is still loaded")
    await phone.h.handle_action(_tap(phone, "UNDO"), "admin")
    assert phone.store.undone == [] and phone.store.rows[7]["status"] == "installed"
    assert "still loaded" in phone.sent[-1]["message"]


async def test_one_message_for_new_suggestions_with_the_best_first(phone):
    phone.store.rows[8] = {"id": 8, "status": "pending", "description": "Hall light"}
    phone.store.rows[9] = {"id": 9, "status": "pending", "description": "Old",
                           "phoned": True}
    await phone.h.send_new()
    assert len(phone.sent) == 1
    msg = phone.sent[0]
    assert "Porch light at dusk" in msg["message"] and "1 more" in msg["message"]
    assert _button_ids(msg) == [_tap(phone, k) for k in ("APPROVE", "ALWAYS", "REJECT")]
    await phone.h.send_new()                     # nothing new: nothing sent
    assert len(phone.sent) == 1


async def test_always_swaps_in_the_newer_version_with_undo(phone):
    await phone.h.handle_action(_tap(phone, "ALWAYS"), "admin")
    phone.store.updates[7] = "NEW YAML"
    await phone.h.run_updates()
    assert phone.swaps == [("nova_auto_porch_1", "NEW YAML")]
    assert phone.store.installs[7][0] == "nova_auto_v1" and phone.store.updates == {}
    assert "updated" in phone.sent[-1]["message"]
    assert _button_ids(phone.sent[-1]) == [_tap(phone, "UNDO")]


async def test_undo_of_a_swap_puts_the_old_version_back_and_stops_always(phone):
    await phone.h.handle_action(_tap(phone, "ALWAYS"), "admin")
    phone.store.updates[7] = "NEW YAML"
    await phone.h.run_updates()
    await phone.h.handle_action(_tap(phone, "UNDO"), "admin")
    assert phone.swaps[-1] == ("nova_auto_v1", "OLD YAML") and phone.store.always == []
    assert phone.store.undone == [] and phone.removed == []
    assert "previous version" in phone.sent[-1]["message"]


# ── Wiring: who gets it, and when a pass sends nothing ──

class _User:
    def __init__(self, uid, admin, active=True, system=False):
        self.id, self.is_admin, self.is_active, self.system_generated = uid, admin, active, system


class _Hass:
    def __init__(self):
        self.calls = []
        users = [_User("a1", True), _User("g1", False), _User("s1", True, system=True),
                 _User("a2", True, active=False)]
        async def get_users():
            return users
        self.auth = type("Auth", (), {"async_get_users": staticmethod(get_users)})()

        async def call(domain, service, data=None, blocking=False):
            self.calls.append((domain, service, data))
        self.services = type("S", (), {"async_call": staticmethod(call)})()


async def test_only_active_admins_phones_get_it(load, monkeypatch):
    mod = load("automation.phone_approvals")
    phones = {"a1": ["mobile_app_alex"], "g1": ["mobile_app_guest"],
              "s1": ["mobile_app_sys"], "a2": ["mobile_app_old"]}
    monkeypatch.setattr(mod, "_phones_for", lambda hass, uid: phones[uid])
    hass = _Hass()
    sent = await mod.send_to_admins(hass, {"message": "hi"})
    assert sent == ["mobile_app_alex"]
    assert hass.calls == [("notify", "mobile_app_alex", {"message": "hi"})]


@pytest.mark.parametrize("enabled, quiet, sends", [
    (True, False, True), (False, False, False), (True, True, False)])
async def test_a_pass_sends_only_when_on_and_not_in_quiet_hours(
        load, monkeypatch, enabled, quiet, sends):
    mod = load("automation.phone_approvals")
    done = []

    class Handler:
        async def run_updates(self):
            done.append("updates")

        async def send_new(self):
            done.append("new")
    monkeypatch.setattr(mod, "build", lambda hass: Handler())
    monkeypatch.setattr(mod, "_enabled", lambda hass: enabled)
    monkeypatch.setattr(mod, "_quiet", lambda hass: quiet)
    await mod.async_after_analysis(object())
    assert done == (["updates", "new"] if sends else [])


async def test_the_message_links_to_needs_you(phone):
    await phone.h.send_new()
    data = phone.sent[0]["data"]
    assert data["url"] == data["clickAction"] == "/nova/needs-you"


async def test_a_message_no_phone_took_is_sent_after_the_next_pass(phone):
    phone.reach["phones"] = []                 # no admin has a linked phone yet
    await phone.h.send_new()
    phone.reach["phones"] = ["mobile_app_alex"]
    await phone.h.send_new()
    assert len(phone.sent) == 2
    await phone.h.send_new()
    assert len(phone.sent) == 2


async def test_a_second_tap_that_lost_the_race_sends_nothing(phone):
    async def raced(sid, action):              # the first tap installed it meanwhile
        phone.store.rows[sid]["status"] = "installed"
        return {"ok": False, "error": "suggestion #7 is installed and cannot be installed"}
    phone.h._act = raced
    await phone.h.handle_action(_tap(phone, "APPROVE"), "admin")
    assert phone.sent == []
