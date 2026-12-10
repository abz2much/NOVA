"""The phone tap rule for conversation turns in policy.py (8.31.0, 9.8.0).

Every conversation turn runs inside policy.chat_turn(). A Chat tab turn has a
conversation id that starts nova_chat_. Any other turn that is not voice is a
typed turn: Home Assistant's own Assist dialog, the companion app, or
conversation.process. For unlock, open (cover, garage, door), disarm and
standing down an intrusion, the gate asks for a tap on the requesting user's
own phone in both, whatever voice confirmation is set to. A typed turn with no
user to ask is refused. Voice keeps its own rule (every admin's phone), and
automatic actions and calls outside a turn are unchanged.
"""
import types

import pytest

from conftest import readable_devices
from fakes import FakeHass as _BareHass


def FakeHass():
    """A fake hass whose lock, cover and alarm read a state that is not
    already secure, so the live check (8.46.0) lets the policy decide."""
    h = _BareHass()
    readable_devices(h, "lock.front_door", "lock.front", "cover.garage_door",
                     "cover.garage", "alarm_control_panel.home")
    return h


@pytest.fixture
def pol(load):
    return load("policy")


@pytest.fixture
def vc(load):
    return load("voice_confirm")


def _no_protection(vc, monkeypatch):
    """voice_confirm_enabled off: nothing is protected by the general opt in."""
    monkeypatch.setattr(vc, "action_is_protected", lambda hass, d, s, e="": False)
    monkeypatch.setattr(vc, "is_voice_satellite_device", lambda hass, did, **k: False)


def _phones(vc, monkeypatch, phones):
    asked = []

    def lookup(hass, user_id):
        asked.append(user_id)
        return list(phones.get(user_id, []))
    monkeypatch.setattr(vc, "phone_services_for_user", lookup)
    return asked


def _tap(vc, monkeypatch, result):
    sent = []

    async def phone(hass, question, timeout=None, services=None):
        sent.append({"question": question, "services": services})
        return result

    async def not_phone(*a, **k):
        raise AssertionError("a spoken confirmation must never run for a chat turn")
    monkeypatch.setattr(vc, "confirm_via_phone_only_typed", phone)
    monkeypatch.setattr(vc, "confirm", not_phone)
    monkeypatch.setattr(vc, "confirm_typed", not_phone)
    return sent


# A Chat tab turn and a typed turn from Home Assistant's own Assist dialog.
CHAT_ID = "nova_chat_u1"
TYPED_ID = "01JTYPEDASSIST000000000000"
TURNS = [CHAT_ID, TYPED_ID]

OPENING = [
    ("lock", "unlock", "lock.front_door"),
    ("cover", "open_cover", "cover.garage_door"),
    ("cover", "open", "cover.back_door"),
    ("alarm_control_panel", "alarm_disarm", "alarm_control_panel.home"),
    ("nova", "dismiss_intrusion", ""),
]


# ── the context ─────────────────────────────────────────────────────────────

def test_chat_id_names_the_user(pol):
    assert pol.chat_conversation_id("abc") == "nova_chat_abc"
    assert pol.CHAT_ID_PREFIX == "nova_chat_"


def test_chat_turn_is_marked_only_for_a_chat_id_and_resets(pol):
    assert pol._chat_user() is None
    with pol.chat_turn("nova_chat_u1", "u1") as active:
        assert active is True and pol._chat_user() == "u1"
    assert pol._chat_user() is None
    with pol.chat_turn("default", "u1") as active:
        assert active is False and pol._chat_user() is None
    with pol.chat_turn(None, "u1") as active:
        assert active is False and pol._chat_user() is None


def test_a_typed_turn_is_marked_with_its_user_and_resets(pol):
    assert pol._typed_user() is None
    with pol.chat_turn(TYPED_ID, "u1") as active:
        assert active is False
        assert pol._typed_user() == "u1" and pol._chat_user() is None
    assert pol._typed_user() is None
    with pol.chat_turn(None, None):
        assert pol._typed_user() == ""
    with pol.chat_turn(CHAT_ID, "u1"):
        assert pol._typed_user() is None


def test_chat_turn_without_a_user_is_still_a_chat_turn(pol):
    with pol.chat_turn("nova_chat_", None):
        assert pol._chat_user() == ""


async def test_chat_turn_follows_awaits_and_tasks(pol):
    import asyncio
    seen = []

    async def inner():
        await asyncio.sleep(0)
        seen.append(pol._chat_user())

    with pol.chat_turn("nova_chat_u1", "u1"):
        await inner()
        await asyncio.create_task(inner())
    assert seen == ["u1", "u1"]


# ── requires_confirmation (used by authorize_now) ───────────────────────────

@pytest.mark.parametrize("domain,service,entity", OPENING[:4])
def test_without_a_chat_turn_the_opening_actions_are_unchanged(pol, vc, monkeypatch, domain, service, entity):
    _no_protection(vc, monkeypatch)
    assert pol.requires_confirmation(FakeHass(), domain, service, entity) is False


@pytest.mark.parametrize("conversation_id,user", [(CHAT_ID, "u1"), (TYPED_ID, "u1"), (TYPED_ID, None)])
@pytest.mark.parametrize("domain,service,entity", OPENING)
def test_in_a_conversation_turn_the_opening_actions_are_held(pol, vc, monkeypatch, domain, service,
                                                             entity, conversation_id, user):
    _no_protection(vc, monkeypatch)
    with pol.chat_turn(conversation_id, user):
        assert pol.requires_confirmation(FakeHass(), domain, service, entity) is True


@pytest.mark.parametrize("conversation_id", TURNS)
def test_in_a_conversation_turn_authorize_now_defers_an_unlock(pol, vc, monkeypatch, conversation_id):
    _no_protection(vc, monkeypatch)
    req = pol.AuthorityRequest("lock", "unlock", "lock.front_door")
    assert pol.authorize_now(FakeHass(), req).allowed is True
    with pol.chat_turn(conversation_id, "u1"):
        dec = pol.authorize_now(FakeHass(), req)
    assert (dec.allowed, dec.approval) == (False, "deferred")


@pytest.mark.parametrize("domain,service,entity", [
    ("lock", "lock", "lock.front_door"),
    ("light", "turn_on", "light.kitchen"),
    ("cover", "close_cover", "cover.garage_door"),
    ("alarm_control_panel", "alarm_arm_away", "alarm_control_panel.home"),
])
@pytest.mark.parametrize("conversation_id", TURNS)
def test_a_turn_adds_no_friction_to_everything_else(pol, vc, monkeypatch, domain, service, entity,
                                                    conversation_id):
    _no_protection(vc, monkeypatch)
    with pol.chat_turn(conversation_id, "u1"):
        assert pol.requires_confirmation(FakeHass(), domain, service, entity) is False


# ── confirm_gate: the phone tap ─────────────────────────────────────────────

@pytest.mark.parametrize("conversation_id,said", [
    (CHAT_ID, "was requested from Nova chat"),
    (TYPED_ID, "was requested by text"),
])
@pytest.mark.parametrize("domain,service,entity", OPENING)
async def test_a_turn_action_needs_the_users_phone_tap(pol, vc, monkeypatch, domain, service, entity,
                                                       conversation_id, said):
    _no_protection(vc, monkeypatch)
    asked = _phones(vc, monkeypatch, {"u1": ["mobile_app_pixel"], "u2": ["mobile_app_iphone"]})
    sent = _tap(vc, monkeypatch, "approved")
    with pol.chat_turn(conversation_id, "u1"):
        ok, note, approval = await pol.confirm_gate(FakeHass(), domain, service, entity, service)
    assert (ok, note, approval) == (True, "", "approved")
    assert asked == ["u1"]
    assert [s["services"] for s in sent] == [["mobile_app_pixel"]]
    assert said in sent[0]["question"]


async def test_the_typed_question_reads_as_agreed(pol, vc, monkeypatch):
    _no_protection(vc, monkeypatch)
    _phones(vc, monkeypatch, {"u1": ["mobile_app_pixel"]})
    sent = _tap(vc, monkeypatch, "approved")
    with pol.chat_turn(TYPED_ID, "u1"):
        await pol.confirm_gate(FakeHass(), "lock", "unlock", "lock.front_door", "unlock",
                               target_name="front door")
    assert sent[0]["question"] == ("Unlock front door was requested by text. "
                                   "Confirm on your phone to proceed.")


@pytest.mark.parametrize("domain,service,entity", OPENING)
async def test_a_typed_turn_taps_the_phone_even_with_voice_confirmation_on(pol, vc, monkeypatch,
                                                                         domain, service, entity):
    monkeypatch.setattr(vc, "action_is_protected", lambda hass, d, s, e="": True)
    monkeypatch.setattr(vc, "is_voice_satellite_device", lambda hass, did, **k: False)
    _phones(vc, monkeypatch, {"u1": ["mobile_app_pixel"]})
    sent = _tap(vc, monkeypatch, "approved")       # a spoken yes or confirm_typed would raise
    with pol.chat_turn(TYPED_ID, "u1"):
        ok, _, approval = await pol.confirm_gate(FakeHass(), domain, service, entity, service)
    assert (ok, approval) == (True, "approved")
    assert [s["services"] for s in sent] == [["mobile_app_pixel"]]


@pytest.mark.parametrize("domain,service,entity", OPENING)
async def test_a_typed_turn_with_no_user_is_refused(pol, vc, monkeypatch, domain, service, entity):
    _no_protection(vc, monkeypatch)
    asked = _phones(vc, monkeypatch, {"u1": ["mobile_app_pixel"]})

    async def must_not_ask(*a, **k):
        raise AssertionError("there is no user to ask")
    monkeypatch.setattr(vc, "confirm_via_phone_only_typed", must_not_ask)
    monkeypatch.setattr(vc, "confirm_typed", must_not_ask)
    with pol.chat_turn(TYPED_ID, None):
        ok, note, approval = await pol.confirm_gate(FakeHass(), domain, service, entity, service)
    assert (ok, approval) == (False, "denied")
    assert asked == []
    assert "has no user to ask, so it was not done" in note
    assert "An automation should call the" in note


async def test_the_no_user_refusal_reads_as_agreed(pol, vc, monkeypatch):
    _no_protection(vc, monkeypatch)
    with pol.chat_turn(TYPED_ID, None):
        _, note, _ = await pol.confirm_gate(FakeHass(), "lock", "unlock", "lock.front_door",
                                            "unlock", target_name="front door")
    assert note == ("Unlock front door needs a phone tap, and this request has no user to ask, "
                    "so it was not done. An automation should call the lock service directly.")


@pytest.mark.parametrize("conversation_id", TURNS)
@pytest.mark.parametrize("result", ["rejected", "expired", "error", "deferred"])
async def test_a_refused_unanswered_or_failed_tap_denies(pol, vc, monkeypatch, result, conversation_id):
    _no_protection(vc, monkeypatch)
    _phones(vc, monkeypatch, {"u1": ["mobile_app_pixel"]})
    _tap(vc, monkeypatch, result)
    with pol.chat_turn(conversation_id, "u1"):
        ok, note, approval = await pol.confirm_gate(
            FakeHass(), "lock", "unlock", "lock.front_door", "unlock")
    assert ok is False and approval == result
    assert "phone" in note and "not done" in note


@pytest.mark.parametrize("user", ["u1", "", "someone_without_a_phone"])
async def test_no_phone_for_the_user_refuses_with_a_reason(pol, vc, monkeypatch, user):
    _no_protection(vc, monkeypatch)
    _phones(vc, monkeypatch, {"u2": ["mobile_app_iphone"]})

    async def must_not_ask(*a, **k):
        raise AssertionError("no tap can be asked when there is no phone")
    monkeypatch.setattr(vc, "confirm_via_phone_only_typed", must_not_ask)
    with pol.chat_turn("nova_chat_x", user):
        ok, note, approval = await pol.confirm_gate(
            FakeHass(), "lock", "unlock", "lock.front_door", "unlock")
    assert ok is False and approval == "denied"
    assert "no phone is registered" in note


@pytest.mark.parametrize("conversation_id", TURNS)
async def test_a_lookup_failure_denies(pol, vc, monkeypatch, conversation_id):
    _no_protection(vc, monkeypatch)

    def boom(hass, user_id):
        raise RuntimeError("registry gone")
    monkeypatch.setattr(vc, "phone_services_for_user", boom)
    with pol.chat_turn(conversation_id, "u1"):
        ok, note, approval = await pol.confirm_gate(
            FakeHass(), "alarm_control_panel", "alarm_disarm", "alarm_control_panel.home", "disarm")
    assert (ok, approval) == (False, "error")


@pytest.mark.parametrize("conversation_id", TURNS)
async def test_a_tap_that_raises_denies(pol, vc, monkeypatch, conversation_id):
    _no_protection(vc, monkeypatch)
    _phones(vc, monkeypatch, {"u1": ["mobile_app_pixel"]})

    async def boom(*a, **k):
        raise RuntimeError("push failed")
    monkeypatch.setattr(vc, "confirm_via_phone_only_typed", boom)
    with pol.chat_turn(conversation_id, "u1"):
        ok, _, approval = await pol.confirm_gate(
            FakeHass(), "lock", "unlock", "lock.front_door", "unlock")
    assert (ok, approval) == (False, "error")


@pytest.mark.parametrize("conversation_id", TURNS)
async def test_authorize_is_still_the_one_authority_in_a_turn(pol, vc, monkeypatch, conversation_id):
    _no_protection(vc, monkeypatch)
    _phones(vc, monkeypatch, {"u1": ["mobile_app_pixel"]})
    _tap(vc, monkeypatch, "rejected")
    with pol.chat_turn(conversation_id, "u1"):
        dec = await pol.authorize(FakeHass(), pol.AuthorityRequest(
            "lock", "unlock", "lock.front_door", user_id="u1"))
    assert (dec.allowed, dec.approval, dec.risk) == (False, "rejected", "high")


# ── nothing else changes ────────────────────────────────────────────────────

# A satellite turn has no user, so voice must be decided before the typed
# turn's "no user" refusal.
@pytest.mark.parametrize("in_turn", [False, True])
async def test_voice_still_taps_every_phone(pol, vc, monkeypatch, in_turn):
    import contextlib
    monkeypatch.setattr(vc, "is_voice_satellite_device", lambda hass, did, **k: True)
    sent = []

    async def phone(hass, question, timeout=None, services=None):
        sent.append(services)
        return "approved"
    monkeypatch.setattr(vc, "confirm_via_phone_only_typed", phone)
    turn = pol.chat_turn(TYPED_ID, None) if in_turn else contextlib.nullcontext()
    with turn:
        ok, _, approval = await pol.confirm_gate(
            FakeHass(), "lock", "unlock", "lock.front_door", "unlock", device_id="dev-sat-1")
    assert (ok, approval) == (True, "approved") and sent == [None]


@pytest.mark.parametrize("in_turn", [False, True])
def test_automatic_behaviour_is_unchanged(pol, vc, monkeypatch, in_turn):
    import contextlib
    _no_protection(vc, monkeypatch)
    turn = pol.chat_turn(TYPED_ID, "u1") if in_turn else contextlib.nullcontext()
    with turn:
        low = pol.authorize_now(FakeHass(), pol.AuthorityRequest(
            "light", "turn_on", "light.kitchen", source=pol.SOURCE_AUTOMATIC))
        high = pol.authorize_now(FakeHass(), pol.AuthorityRequest(
            "lock", "unlock", "lock.front_door", source=pol.SOURCE_AUTOMATIC))
    assert low.allowed is True
    assert (high.allowed, high.approval) == (False, "denied")


async def test_a_typed_turn_leaves_specialists_as_they_were(pol, vc, monkeypatch):
    """Fix 1 covers guard lowering only: a specialist typed outside Chat is
    still asked through confirm_typed, never the requester's phone."""
    _no_protection(vc, monkeypatch)
    asked = []

    async def typed(hass, question, entity_id=""):
        asked.append(question)
        return "approved"

    async def must_not_tap(*a, **k):
        raise AssertionError("a specialist outside Chat is not a phone tap")
    monkeypatch.setattr(vc, "confirm_typed", typed)
    monkeypatch.setattr(vc, "confirm_via_phone_only_typed", must_not_tap)
    with pol.chat_turn(TYPED_ID, "u1"):
        ok, _, approval = await pol.confirm_gate(
            FakeHass(), "nova", "ask_executive_assistant", "", "ask the executive assistant")
    assert (ok, approval) == (True, "approved") and len(asked) == 1


# ── the whole path: the agent's control tool with the real gate ─────────────

@pytest.mark.parametrize("answer,unlocked", [("rejected", False), ("approved", True)])
async def test_a_typed_unlock_through_control_device_waits_for_the_phone(
        load, pol, vc, monkeypatch, answer, unlocked):
    import json
    agent = load("agent")
    _no_protection(vc, monkeypatch)
    _phones(vc, monkeypatch, {"u1": ["mobile_app_pixel"]})
    sent = _tap(vc, monkeypatch, answer)
    hass = FakeHass()
    with pol.chat_turn(TYPED_ID, "u1"):
        out = json.loads(await agent._exec_control_device(
            hass, {"entity_id": "lock.front_door", "action": "unlock"}, user_id="u1"))
    hass.close_pending()
    assert len(sent) == 1
    calls = [c for c in hass.service_calls if c[:2] == ("lock", "unlock")]
    assert bool(calls) is unlocked, out


# ── voice_confirm: which phones belong to a user ────────────────────────────

class _State:
    def __init__(self, entity_id, attributes):
        self.entity_id, self.attributes = entity_id, attributes


class _Hass:
    pass


def _hass_with_people(people, services, entries, tracker_platform="mobile_app"):
    hass = _Hass()
    hass.states = types.SimpleNamespace(async_all=lambda domain=None: [
        _State(f"person.{n}", a) for n, a in people.items()] if domain == "person" else [])
    hass.services = types.SimpleNamespace(async_services=lambda: {"notify": {s: None for s in services}})
    hass.config_entries = types.SimpleNamespace(
        async_get_entry=lambda eid: (types.SimpleNamespace(data=entries[eid]) if eid in entries else None))
    return hass


def _registry(monkeypatch, trackers):
    import sys
    er_mod = sys.modules["homeassistant.helpers.entity_registry"]
    reg = types.SimpleNamespace(async_get=lambda eid: trackers.get(eid))
    monkeypatch.setattr(er_mod, "async_get", lambda hass: reg)


def _slugify(monkeypatch):
    import sys
    util = sys.modules.get("homeassistant.util")
    if util is None or not hasattr(util, "slugify"):
        util = types.ModuleType("homeassistant.util")
        monkeypatch.setitem(sys.modules, "homeassistant.util", util)
    monkeypatch.setattr(util, "slugify",
                        lambda s: "_".join(str(s).lower().replace("-", " ").split()), raising=False)


def test_phone_services_are_the_users_own_mobile_app_trackers(vc, monkeypatch):
    _slugify(monkeypatch)
    _registry(monkeypatch, {
        "device_tracker.abi_phone": types.SimpleNamespace(platform="mobile_app", config_entry_id="e1"),
        "device_tracker.sam_phone": types.SimpleNamespace(platform="mobile_app", config_entry_id="e2"),
        "device_tracker.abi_router": types.SimpleNamespace(platform="unifi", config_entry_id="e3"),
    })
    hass = _hass_with_people(
        {"abi": {"user_id": "u1", "device_trackers": ["device_tracker.abi_phone", "device_tracker.abi_router"]},
         "sam": {"user_id": "u2", "device_trackers": ["device_tracker.sam_phone"]}},
        ["mobile_app_abi_pixel", "mobile_app_sam_iphone", "other"],
        {"e1": {"device_name": "Abi Pixel"}, "e2": {"device_name": "Sam iPhone"}})
    assert vc.phone_services_for_user(hass, "u1") == ["mobile_app_abi_pixel"]
    assert vc.phone_services_for_user(hass, "u2") == ["mobile_app_sam_iphone"]


def test_no_phones_when_the_user_has_no_person_or_no_phone(vc, monkeypatch):
    _slugify(monkeypatch)
    _registry(monkeypatch, {})
    hass = _hass_with_people(
        {"abi": {"user_id": "u1", "device_trackers": []}}, ["mobile_app_abi_pixel"], {})
    assert vc.phone_services_for_user(hass, "u1") == []
    assert vc.phone_services_for_user(hass, "u9") == []
    assert vc.phone_services_for_user(hass, "") == []
    assert vc.phone_services_for_user(hass, None) == []


def test_a_phone_with_no_notify_service_is_not_counted(vc, monkeypatch):
    _slugify(monkeypatch)
    _registry(monkeypatch, {"device_tracker.p": types.SimpleNamespace(platform="mobile_app", config_entry_id="e1")})
    hass = _hass_with_people(
        {"abi": {"user_id": "u1", "device_trackers": ["device_tracker.p"]}},
        ["mobile_app_someone_else"], {"e1": {"device_name": "Abi Pixel"}})
    assert vc.phone_services_for_user(hass, "u1") == []


async def test_the_push_goes_only_to_the_named_services(vc):
    calls = []

    class Services:
        def async_services(self):
            return {"notify": {"mobile_app_a": None, "mobile_app_b": None, "mobile_app_c": None}}

        async def async_call(self, domain, service, data=None, blocking=False, **kw):
            calls.append(service)

    class Bus:
        def async_listen(self, name, cb):
            return lambda: None

    hass = _Hass()
    hass.services, hass.bus = Services(), Bus()
    assert await vc.confirm_via_phone_only_typed(
        hass, "ok?", timeout=0.01, services=["mobile_app_b"]) == "expired"
    assert calls == ["mobile_app_b"]
    calls.clear()
    assert await vc.confirm_via_phone_only_typed(hass, "ok?", timeout=0.01) == "expired"
    assert sorted(calls) == ["mobile_app_a", "mobile_app_b", "mobile_app_c"]
    calls.clear()
    assert await vc.confirm_via_phone_only_typed(hass, "ok?", timeout=0.01, services=[]) == "error"
    assert calls == []
