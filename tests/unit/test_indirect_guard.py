"""Scripts, scenes and automations that lower a guard inside them (9.11.0).

The gate used to rate a script, scene or automation by its domain alone, so
one that unlocks a door, opens a garage or disarms the alarm inside itself ran
from voice or a conversation turn without the phone tap the same action needs
asked directly. Now the gate reads what it would do first. If it would lower a
guard, or its contents cannot be read, it is treated like the unlock itself.
"""
import types

import pytest

from fakes import FakeHass

CHAT_ID = "nova_chat_u1"
TYPED_ID = "01JTYPEDASSIST000000000000"
TURNS = [CHAT_ID, TYPED_ID]


@pytest.fixture
def pol(load):
    return load("policy")


@pytest.fixture
def vc(load):
    return load("voice_confirm")


@pytest.fixture
def ig(load):
    return load("indirect_guard")


def _no_protection(vc, monkeypatch):
    monkeypatch.setattr(vc, "action_is_protected", lambda hass, d, s, e="": False)
    monkeypatch.setattr(vc, "is_voice_satellite_device", lambda hass, did, **k: False)


class _Component:
    def __init__(self):
        self.entities = {}

    def get_entity(self, entity_id):
        return self.entities.get(entity_id)


def _home(scripts=None, scenes=None, automations=None):
    """A fake hass holding these scripts and automations (name: sequence)
    and scenes (name: {entity_id: state})."""
    h = FakeHass()
    for domain in ("script", "scene", "automation"):
        h.data[domain] = _Component()
    for name, seq in (scripts or {}).items():
        h.states.set(f"script.{name}", "off")
        h.data["script"].entities[f"script.{name}"] = types.SimpleNamespace(
            script=types.SimpleNamespace(sequence=seq))
    for name, states in (scenes or {}).items():
        h.states.set(f"scene.{name}", "unknown")
        h.data["scene"].entities[f"scene.{name}"] = types.SimpleNamespace(
            scene_config=types.SimpleNamespace(states={
                eid: types.SimpleNamespace(state=st, attributes={})
                for eid, st in states.items()}))
    for name, seq in (automations or {}).items():
        h.states.set(f"automation.{name}", "on")
        h.data["automation"].entities[f"automation.{name}"] = types.SimpleNamespace(
            action_script=types.SimpleNamespace(sequence=seq))
    return h


def _act(action, entity_id="", **extra):
    step = {"action": action, **extra}
    if entity_id:
        step["target"] = {"entity_id": entity_id}
    return step


UNLOCK = _act("lock.unlock", "lock.front_door")
LIGHTS = _act("light.turn_on", "light.hall")
LOCK = _act("lock.lock", "lock.front_door")


# ── what lowers a guard ─────────────────────────────────────────────────────

@pytest.mark.parametrize("step", [
    UNLOCK,
    _act("lock.open", "lock.front_door"),
    _act("cover.open_cover", "cover.garage_door"),
    _act("cover.set_cover_position", "cover.garage_door", data={"position": 50}),
    _act("alarm_control_panel.alarm_disarm", "alarm_control_panel.home"),
    {"service": "lock.unlock", "entity_id": "lock.front_door"},       # the old key
    {"device_id": "abc", "domain": "lock", "type": "unlock"},         # a device action
    {"device_id": "abc", "domain": "cover", "type": "open"},
    {"device_id": "abc", "domain": "alarm_control_panel", "type": "disarm"},
    _act("homeassistant.toggle", "lock.front_door"),
    _act("homeassistant.turn_on", "cover.garage_door"),
    _act("{{ 'lock.unlock' }}", "lock.front_door"),                   # a template: unknown
])
def test_a_script_that_lowers_a_guard_is_seen(ig, step):
    h = _home(scripts={"let_in": [LIGHTS, step]})
    assert ig.lowers_guard(h, "script", "turn_on", "script.let_in") is True
    assert ig.lowers_guard(h, "script", "let_in", "") is True


@pytest.mark.parametrize("wrap", [
    lambda s: {"choose": [{"conditions": [], "sequence": [s]}]},
    lambda s: {"choose": [], "default": [s]},
    lambda s: {"if": [], "then": [LIGHTS], "else": [s]},
    lambda s: {"parallel": [LIGHTS, {"sequence": [s]}]},
    lambda s: {"repeat": {"count": 2, "sequence": [s]}},
    lambda s: {"sequence": [s]},
])
def test_a_guard_lowered_deep_inside_is_seen(ig, wrap):
    h = _home(scripts={"let_in": [wrap(UNLOCK)]})
    assert ig.lowers_guard(h, "script", "turn_on", "script.let_in") is True


def test_a_script_calling_one_that_unlocks_is_seen(ig):
    h = _home(scripts={"outer": [_act("script.inner")], "inner": [UNLOCK],
                       "outer2": [_act("script.turn_on", "script.inner")]})
    assert ig.lowers_guard(h, "script", "outer", "") is True
    assert ig.lowers_guard(h, "script", "outer2", "") is True


def test_a_script_setting_a_scene_that_unlocks_is_seen(ig):
    h = _home(scripts={"arrive": [{"scene": "scene.welcome"}],
                       "arrive2": [_act("scene.turn_on", "scene.welcome")]},
              scenes={"welcome": {"lock.front_door": "unlocked", "light.hall": "on"}})
    assert ig.lowers_guard(h, "script", "arrive", "") is True
    assert ig.lowers_guard(h, "script", "arrive2", "") is True


@pytest.mark.parametrize("entity,state", [
    ("lock.front_door", "unlocked"),
    ("lock.front_door", "open"),
    ("cover.garage_door", "open"),
    ("alarm_control_panel.home", "disarmed"),
])
def test_a_scene_that_lowers_a_guard_is_seen(ig, entity, state):
    h = _home(scenes={"welcome": {entity: state, "light.hall": "on"}})
    assert ig.lowers_guard(h, "scene", "turn_on", "scene.welcome") is True


def test_an_automation_that_unlocks_is_seen(ig):
    h = _home(automations={"let_in": [UNLOCK]})
    assert ig.lowers_guard(h, "automation", "trigger", "automation.let_in") is True


@pytest.mark.parametrize("why", ["state_but_no_entity", "no_component"])
def test_contents_that_cannot_be_read_count_as_lowering(ig, why):
    h = _home(scripts={"let_in": [LIGHTS]})
    if why == "no_component":
        del h.data["script"]
    else:
        h.data["script"].entities.clear()
    assert ig.lowers_guard(h, "script", "turn_on", "script.let_in") is True


def test_a_call_naming_no_script_counts_as_lowering(ig):
    assert ig.lowers_guard(_home(), "script", "turn_on", "") is True


# ── what does not ───────────────────────────────────────────────────────────

def test_a_harmless_script_or_scene_is_not_lowering(ig):
    h = _home(scripts={"night": [LIGHTS, LOCK, _act("cover.close_cover", "cover.garage_door"),
                                 _act("alarm_control_panel.alarm_arm_night",
                                      "alarm_control_panel.home"),
                                 {"delay": {"seconds": 1}}, {"wait_template": "{{ true }}"},
                                 _act("homeassistant.turn_off", "lock.front_door")]},
              scenes={"evening": {"light.hall": "on", "lock.front_door": "locked",
                                  "cover.garage_door": "closed",
                                  "alarm_control_panel.home": "armed_night"}},
              automations={"lights": [LIGHTS]})
    assert ig.lowers_guard(h, "script", "turn_on", "script.night") is False
    assert ig.lowers_guard(h, "script", "night", "") is False
    assert ig.lowers_guard(h, "scene", "turn_on", "scene.evening") is False
    assert ig.lowers_guard(h, "automation", "trigger", "automation.lights") is False


def test_another_integrations_scene_is_not_lowering(ig):
    h = _home()
    h.states.set("scene.hue_relax", "unknown")
    h.data["scene"].entities["scene.hue_relax"] = types.SimpleNamespace(name="Relax")
    assert ig.lowers_guard(h, "scene", "turn_on", "scene.hue_relax") is False


def test_a_script_that_calls_itself_ends(ig):
    h = _home(scripts={"loop": [LIGHTS, _act("script.loop")]})
    assert ig.lowers_guard(h, "script", "loop", "") is False


@pytest.mark.parametrize("service", ["turn_off", "reload", "stop"])
def test_stopping_or_reloading_reads_nothing(ig, service):
    h = _home(scripts={"let_in": [UNLOCK]})
    assert ig.lowers_guard(h, "script", service, "script.let_in") is False


def test_other_domains_are_not_its_business(ig):
    assert ig.lowers_guard(_home(), "light", "turn_on", "light.hall") is False


# ── the gate ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("conversation_id", TURNS)
def test_in_a_turn_a_script_that_unlocks_is_held(pol, vc, monkeypatch, conversation_id):
    _no_protection(vc, monkeypatch)
    h = _home(scripts={"let_in": [UNLOCK], "night": [LIGHTS, LOCK]})
    with pol.chat_turn(conversation_id, "u1"):
        assert pol.requires_confirmation(h, "script", "turn_on", "script.let_in") is True
        assert pol.requires_confirmation(h, "script", "night", "") is False
        dec = pol.authorize_now(h, pol.AuthorityRequest("script", "let_in", ""))
    assert (dec.allowed, dec.approval) == (False, "deferred")


def test_outside_a_turn_nothing_changes(pol, vc, monkeypatch):
    _no_protection(vc, monkeypatch)
    h = _home(scripts={"let_in": [UNLOCK]})
    assert pol.requires_confirmation(h, "script", "turn_on", "script.let_in") is False


@pytest.mark.parametrize("conversation_id", TURNS)
async def test_in_a_turn_it_waits_for_the_users_phone(pol, vc, monkeypatch, conversation_id):
    _no_protection(vc, monkeypatch)
    monkeypatch.setattr(vc, "phone_services_for_user", lambda hass, uid: ["mobile_app_pixel"])
    sent = []

    async def phone(hass, question, timeout=None, services=None):
        sent.append(services)
        return "rejected"
    monkeypatch.setattr(vc, "confirm_via_phone_only_typed", phone)
    h = _home(scenes={"welcome": {"lock.front_door": "unlocked"}})
    with pol.chat_turn(conversation_id, "u1"):
        ok, _, approval = await pol.confirm_gate(h, "scene", "turn_on", "scene.welcome",
                                                 "set", target_name="welcome")
    assert (ok, approval) == (False, "rejected") and sent == [["mobile_app_pixel"]]


async def test_typed_with_no_user_is_refused(pol, vc, monkeypatch):
    _no_protection(vc, monkeypatch)
    h = _home(scripts={"let_in": [UNLOCK]})
    with pol.chat_turn(TYPED_ID, None):
        ok, note, approval = await pol.confirm_gate(h, "script", "turn_on", "script.let_in")
    assert (ok, approval) == (False, "denied") and "no user to ask" in note


async def test_voice_taps_every_phone(pol, vc, monkeypatch):
    monkeypatch.setattr(vc, "is_voice_satellite_device", lambda hass, did, **k: True)
    sent = []

    async def phone(hass, question, timeout=None, services=None):
        sent.append(services)
        return "approved"
    monkeypatch.setattr(vc, "confirm_via_phone_only_typed", phone)
    h = _home(scripts={"let_in": [UNLOCK]})
    ok, _, approval = await pol.confirm_gate(h, "script", "turn_on", "script.let_in",
                                             device_id="dev-sat-1")
    assert (ok, approval) == (True, "approved") and sent == [None]


def test_a_reader_that_breaks_fails_closed(pol, vc, ig, monkeypatch):
    _no_protection(vc, monkeypatch)

    def boom(*a, **k):
        raise RuntimeError("boom")
    monkeypatch.setattr(ig, "lowers_guard", boom)
    with pol.chat_turn(TYPED_ID, "u1"):
        assert pol.requires_confirmation(_home(), "script", "turn_on", "script.x") is True
        assert pol.requires_confirmation(_home(), "light", "turn_on", "light.hall") is False
