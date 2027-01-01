"""Structural boundaries of Nova's cognitive architecture (Phase 8).

Static checks over the source, so a change that breaks a boundary fails
here even when no behaviour test happens to cover it:

  * the pure cognitive modules import nothing effectful (no Home Assistant,
    no database, no provider, no persona, no cache) and never write module
    state, call a service, speak, notify, schedule or sleep;
  * the reasoning cache is written from exactly one place, the coordinator,
    and only through cache_policy.may_cache;
  * the coordinator itself never speaks, notifies or calls a service —
    delivery stays behind the observer's existing output gate;
  * no new module gains a direct speech, notification or service-call path;
  * observer delivery routes every proactive announcement through
    output_gate.can_announce before it speaks;
  * pattern analysis stays out of the state-change hot path.

Focused run:
    python -m pytest tests/unit/test_cognitive_structure.py -q
"""
import ast
import pathlib

import pytest
from core_sources import core_tree, core_unit

ROOT = pathlib.Path(__file__).resolve().parents[2] / "custom_components" / "nova"
COG = ROOT / "cognitive"

PURE = ["models.py", "evaluators.py", "arbitration.py", "provider.py", "cache_policy.py",
        "patterns.py", "naming.py", "routines.py", "presence_routines.py"]
ALLOWED_STDLIB = {"__future__", "re", "json", "math", "typing", "dataclasses",
                  "collections", "itertools", "functools", "statistics", "enum"}
ALLOWED_RELATIVE = {(1, "models"), (1, "evaluators"), (2, "const"), (1, ""), (1, "naming")}
FORBIDDEN_ATTRS = {
    "async_call", "async_add_executor_job", "async_create_task",
    "async_create_background_task", "async_track_time_interval", "remember", "note_hit",
    "note_cloud_call", "save", "execute_chat", "chat", "record", "save_activity",
    "record_announcement", "async_announce", "states", "services", "bus", "sleep",
    "connect", "execute", "commit", "write_text", "write_bytes", "mkdir",
}
FORBIDDEN_NAMES = {"hass", "open", "print", "exec", "eval", "__import__"}


def _tree(path):
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def _module_level_names(tree):
    names = set()
    for node in tree.body:
        targets = []
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, (ast.AnnAssign, ast.AugAssign)):
            targets = [node.target]
        for t in targets:
            if isinstance(t, ast.Name):
                names.add(t.id)
    return names


def pure_violations(path) -> list:
    tree = _tree(path)
    bad = []
    module_names = _module_level_names(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in ALLOWED_STDLIB:
                    bad.append(f"import {a.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                if (node.level, node.module or "") not in ALLOWED_RELATIVE:
                    bad.append(f"from {'.' * node.level}{node.module or ''} import")
            elif (node.module or "").split(".")[0] not in ALLOWED_STDLIB:
                bad.append(f"from {node.module} import")
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            bad.append(f"{type(node).__name__.lower()} {node.names}")
        elif isinstance(node, ast.Attribute) and node.attr in FORBIDDEN_ATTRS:
            bad.append(f".{node.attr}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            bad.append(node.id)
        elif isinstance(node, (ast.AsyncFunctionDef, ast.Await)):
            bad.append("async code")
        elif isinstance(node, (ast.FunctionDef,)):
            for inner in ast.walk(node):
                targets = []
                if isinstance(inner, (ast.Assign,)):
                    targets = inner.targets
                elif isinstance(inner, (ast.AugAssign, ast.AnnAssign)):
                    targets = [inner.target]
                for t in targets:
                    base = t
                    while isinstance(base, (ast.Subscript, ast.Attribute)):
                        base = base.value
                    if isinstance(base, ast.Name) and base.id in module_names and t is not base:
                        bad.append(f"writes module state {base.id}")
                if isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute) \
                        and inner.func.attr in ("append", "add", "update", "pop", "clear",
                                                "setdefault", "extend", "remove") \
                        and isinstance(inner.func.value, ast.Name) \
                        and inner.func.value.id in module_names:
                    bad.append(f"mutates module state {inner.func.value.id}")
    return sorted(set(bad))


@pytest.mark.parametrize("name", PURE)
def test_pure_cognitive_modules_have_no_effects(name):
    path = COG / name
    assert path.exists(), name
    assert pure_violations(path) == []


def _calls(tree, attr):
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            f = n.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
            if name == attr:
                out.append(n)
    return out


def test_reasoning_cache_is_written_only_by_the_coordinator():
    writers = set()
    for p in sorted(ROOT.rglob("*.py")):
        tree = _tree(p)
        for call in _calls(tree, "remember"):
            f = call.func
            if isinstance(f, ast.Attribute) and getattr(f.value, "id", None) == "reasoning_cache":
                writers.add(str(p.relative_to(ROOT)))
    assert writers == {"cognitive/coordinator.py"}


def test_the_coordinator_learns_only_through_the_cache_policy():
    tree = _tree(COG / "coordinator.py")
    learners = [f for f in ast.walk(tree)
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
                and _calls(f, "remember")]
    assert [f.name for f in learners] == ["_learn"]
    body = ast.unparse(learners[0])
    assert "cache_policy.may_cache(decision)" in body
    assert body.index("may_cache") < body.index("remember")


def test_the_coordinator_never_speaks_notifies_or_calls_a_service():
    tree = _tree(COG / "coordinator.py")
    for attr in ("async_call", "async_announce", "can_announce", "record_announcement",
                 "async_send_configured_notifications", "confirm_gate"):
        assert _calls(tree, attr) == [], attr


# Modules with a direct Home Assistant service call or TTS announcement at
# v7.119.0. A module outside this set gaining one is a new delivery or
# actuator path and must be reviewed against policy and the output gate.
SERVICE_CALLERS = {
    # 9.3.0: notify.mobile_app_* of administrators' own phones, for a
    # suggestion's Open and Reject buttons. Never a device action.
    "automation/phone_approvals.py",
    # 9.13.0: the repairs watcher, the same notify.mobile_app_* push to
    # administrators' own phones for a repair's Approve/Keep buttons.
    "repairs/watch.py",
    # 9.15.0: update approvals. The same admin-phone push, plus update.install
    # and homeassistant.restart, each only on an administrator's tap and run
    # as that administrator (Home Assistant checks the config before a restart).
    "updates/watch.py",
    # Energy control: the one place Nova changes an energy device (charger,
    # hot water, heat pump), every call through policy.authorize_now.
    "energy_act.py",
    "__init__.py", "agent_runtime/capabilities/control.py",
    "agent_runtime/capabilities/environment.py",
    "cognitive_core.py", "continued_conversation.py",
    "local_engine.py", "mode_scene.py", "notify_targets.py",
    "proactive_audio.py", "services.py", "tts_helper.py",
    "voice_confirm.py",
    # v8.3.0: one persistent_notification.create for the first run welcome.
    # Admin UI notice only: nothing spoken, no device actuated.
    "welcome.py",
    # 8.9.0: google_travel_time.get_travel_times and get_transit_times, read only
    # lookups that return route times for leave alerts. Nothing is actuated.
    "google_travel.py",
    # 8.85.12: calendar.get_events, a read only lookup that returns the events
    # in the next few hours for leave alerts. Nothing is actuated.
    "comms.py",
    # 8.12.0: forecast_solar.get_forecast, a read only lookup that returns the
    # hourly solar forecast for the energy outlook. Nothing is actuated.
    "energy_outlook.py",
    # 8.32.0: voice phrases. Runs the one action a person linked to their own
    # words, after policy.authorize/authorize_now for every target, with an
    # action log row for each (tests/unit/test_authority.py).
    "voice_phrase_runner.py",
    # 13.1.0: timed actions. Sends one light, switch, fan or climate action a
    # person asked for at a set time, after policy.authorize_now, with an
    # action log row for each (tests/unit/test_timed_actions.py).
    "timed_actions.py",
    # 8.36.0: assist_satellite.announce of a recording prompt on the
    # satellite the user picked in the panel. Never a device action.
    "voice_enrol.py",
}
ANNOUNCERS = {
    "camera.py", "cognitive_core.py", "conversation.py",
    "reminders.py",
    "services.py", "summary.py", "voice_confirm.py",
    # 8.7.18: ws_repeat_spoken, the panel's Repeat button and the only
    # announcer in the websocket layer, moved from websocket.py.
    "ws_voice.py",
    # 8.44.0: the one delivery path for proactive messages (design D3).
    # Senders leave this list as they move onto it.
    "delivery.py",
}


def _modules_calling(attr):
    out = set()
    for p in sorted(ROOT.rglob("*.py")):
        if _calls(_tree(p), attr):
            out.add(core_unit(str(p.relative_to(ROOT))))
    return out


def test_no_new_service_call_path():
    assert _modules_calling("async_call") == SERVICE_CALLERS


def test_no_new_announcement_path():
    assert _modules_calling("async_announce") == ANNOUNCERS


def test_observer_speaks_only_after_the_output_gate():
    """In _process_event the decision comes from reasoning_loop.decide (the
    coordinator), then one delivery request. Since 8.45.0 delivery.py
    consults the output gate (output_gate.can_announce) before anything is
    spoken."""
    tree = _tree(ROOT / "observer.py")
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.AsyncFunctionDef) and n.name == "_process_event")
    src = ast.unparse(fn)
    assert src.index("reasoning_loop.decide(") < src.index("delivery.async_deliver(")
    assert src.count("delivery.async_deliver(") == 1
    assert "async_announce" not in ast.unparse(tree)
    cond = next(n for n in ast.walk(_tree(ROOT / "delivery.py"))
                if isinstance(n, ast.FunctionDef) and n.name == "conditions")
    assert "output_gate.can_announce(" in ast.unparse(cond)


def test_reasoning_loop_decide_delegates_to_the_coordinator():
    tree = _tree(ROOT / "reasoning_loop.py")
    fn = next(n for n in ast.walk(tree)
              if isinstance(n, ast.AsyncFunctionDef) and n.name == "decide")
    assert "_coordinator.decide(" in ast.unparse(fn)
    assert _calls(tree, "execute_chat") == []


def test_pattern_analysis_is_not_on_the_state_change_hot_path():
    """Scoring and analysis run from the analyzer, never from a
    state-changed listener in the observer or the cognitive core."""
    for mod in ("observer.py", "cognitive_core.py"):
        tree = core_tree() if mod == "cognitive_core.py" else _tree(ROOT / mod)
        for fn in ast.walk(tree):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                    and fn.name == "_on_state_changed":
                src = ast.unparse(fn)
                for forbidden in ("analyze", "score_time_routine", "routine_evidence",
                                  "cognitive.patterns", "_find_time_routines"):
                    assert forbidden not in src, (mod, forbidden)


def test_display_names_never_reach_a_service_call():
    """Friendly names and areas are for people; a service call's target is
    always the entity_id. No value produced by the presentation helpers is
    passed to hass.services.async_call."""
    helpers = {"display_name", "display_names"}
    checked = 0
    for p in sorted(ROOT.rglob("*.py")):
        tree = _tree(p)
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            tainted = set()
            for node in ast.walk(fn):
                if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                    f = node.value.func
                    name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)
                    if name in helpers:
                        tainted |= {t.id for t in node.targets if isinstance(t, ast.Name)}
            for call in _calls(fn, "async_call"):
                checked += 1
                used = {n.id for n in ast.walk(call) if isinstance(n, ast.Name)}
                src = ast.unparse(call)
                assert not (used & tainted), (str(p.relative_to(ROOT)), fn.name)
                assert not any(h + "(" in src for h in helpers), (str(p.relative_to(ROOT)),
                                                                  fn.name)
    assert checked > 20
