"""Suggestions on the phone: Open and Reject buttons on the notification. Only
this install's buttons and only an administrator's taps act; a suggestion
already handled is left alone, and buttons from before 10.0.0 only explain."""
import pytest

TOKEN = "ab12cd34"


class FakeStore:
    """The suggestions the handler reads and changes, by id."""
    def __init__(self):
        self.rows = {7: {"id": 7, "status": "pending", "description": "Porch light at dusk"}}

    def get(self, sid):
        return self.rows.get(sid)

    def unphoned(self):
        return [r for r in self.rows.values()
                if r["status"] == "pending" and not r.get("phoned")]

    def mark_phoned(self, sids):
        for sid in sids:
            self.rows[sid]["phoned"] = True


@pytest.fixture
def phone(load):
    mod = load("automation.phone_approvals")
    store, acts, sent = FakeStore(), [], []

    async def act(sid, action):
        acts.append((sid, action))
        store.rows[sid]["status"] = "dismissed"
        return {"ok": True}

    reach = {"phones": ["mobile_app_alex"]}

    async def send(payload):
        sent.append(payload)
        return list(reach["phones"])

    async def is_admin(user_id):
        return user_id == "admin"

    handler = mod.PhoneApprovals(token=TOKEN, store=store, act=act, send=send, is_admin=is_admin)
    return type("P", (), dict(mod=mod, h=handler, store=store, acts=acts, sent=sent, reach=reach))


def _tap(p, kind, sid=7, token=TOKEN):
    return f"{p.mod.PREFIX}{kind}_{token}_{sid}"


def _button_ids(payload):
    return [a["action"] for a in payload["data"].get("actions", [])]


def test_a_new_suggestion_has_open_and_reject(phone):
    assert phone.mod.suggestion_buttons(TOKEN, 7) == [
        {"action": "URI", "title": "Open", "uri": "/nova/needs-you"},
        {"action": _tap(phone, "REJECT"), "title": "Reject"}]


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


async def test_reject_dismisses(phone):
    await phone.h.handle_action(_tap(phone, "REJECT"), "admin")
    assert phone.acts == [(7, "dismiss")]
    assert _button_ids(phone.sent[-1]) == []


@pytest.mark.parametrize("status", ["pending", "installed"])
@pytest.mark.parametrize("kind", ["APPROVE", "ALWAYS", "UNDO"])
async def test_old_buttons_explain(phone, kind, status):
    phone.store.rows[7]["status"] = status
    assert await phone.h.handle_action(_tap(phone, kind), "admin") is True
    assert phone.acts == [] and phone.store.rows[7]["status"] == status
    assert phone.sent[-1]["message"] == ("Nova no longer changes automations itself. "
                                         "Open Needs you to add it.")


async def test_a_suggestion_handled_elsewhere_is_left_alone(phone):
    phone.store.rows[7]["status"] = "dismissed"     # handled in the panel
    assert await phone.h.handle_action(_tap(phone, "REJECT"), "admin") is True
    assert phone.acts == [] and "already" in phone.sent[-1]["message"]


async def test_one_message_for_new_suggestions_with_the_best_first(phone):
    phone.store.rows[8] = {"id": 8, "status": "pending", "description": "Hall light"}
    phone.store.rows[9] = {"id": 9, "status": "pending", "description": "Old",
                           "phoned": True}
    await phone.h.send_new()
    assert len(phone.sent) == 1
    msg = phone.sent[0]
    assert "Porch light at dusk" in msg["message"] and "1 more" in msg["message"]
    assert _button_ids(msg) == ["URI", _tap(phone, "REJECT")]
    await phone.h.send_new()                     # nothing new: nothing sent
    assert len(phone.sent) == 1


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
        async def send_new(self):
            done.append("new")
    monkeypatch.setattr(mod, "build", lambda hass: Handler())
    monkeypatch.setattr(mod, "_enabled", lambda hass: enabled)
    monkeypatch.setattr(mod, "_quiet", lambda hass: quiet)
    await mod.async_after_analysis(object())
    assert done == (["new"] if sends else [])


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
