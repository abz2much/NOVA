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
        self.rows = {7: {"id": 7, "status": "pending", "description": "Porch light at dusk"}}
        self.installs = {}        # sid -> (automation_id, installed_at)
        self.always, self.undone = [], []

    def get(self, sid):
        return self.rows.get(sid)

    def set_always(self, sid):
        self.always.append(sid)

    def installed(self, sid):
        return self.installs.get(sid)

    def undo(self, sid):
        self.undone.append(sid)
        self.rows[sid]["status"] = "dismissed"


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

    async def send(payload):
        sent.append(payload)

    async def is_admin(user_id):
        return user_id in admins

    handler = mod.PhoneApprovals(token=TOKEN, store=store, act=act, remove=remove,
                                 send=send, is_admin=is_admin, io=None,
                                 now=lambda: clock["now"])
    return type("P", (), dict(mod=mod, h=handler, store=store, acts=acts, removed=removed,
                              sent=sent, clock=clock, remove_result=remove_result))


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
