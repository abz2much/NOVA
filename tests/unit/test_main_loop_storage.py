"""No database call, file access, picture work or time zone load on Home
Assistant's main loop.

Another writer can hold a store for seconds. A store call made on the event
loop then freezes all of Home Assistant for that long, so every one belongs
in a worker thread. So does decoding or resizing a picture, and ZoneInfo(),
which reads the time zone file. The guard reads the source: it follows each
plain function that does one of these up to its callers, and fails when a
coroutine or a callback calls it directly."""
from __future__ import annotations

import ast
import asyncio
import json
import pathlib
import threading
from collections import defaultdict

import pytest

COMP = pathlib.Path(__file__).resolve().parents[2] / "custom_components" / "nova"

# These pass the write to a worker thread themselves when called on the loop,
# or never reach the store from the loop. Each needs its reason here.
_PRELOADED = "read once, in a worker thread, by _prewarm_persisted_state at setup"
SAFE = {
    ("habituation", "_load"): _PRELOADED,
    ("intrusion", "_load_log"): _PRELOADED,
    ("modes", "_load"): _PRELOADED,
    ("reasoning_cache", "load"): _PRELOADED,
    ("nova_config", "_ensure_loaded"): "async_setup_entry loads it first, in a worker thread",
    ("ha_secrets", "get_secret_sync"): "called directly only without Home Assistant",
    ("situations", "start"): "async_start reads the file in a worker thread and passes it in",
    ("cognition", "_log_decision"): "hands back the write for async_record_decisions",
    ("energy_outlook", "_tz"): "Home Assistant's own loaded time zone comes first",
    ("habituation", "_save"): "hands the write to the executor on the loop",
    ("reasoning_cache", "_save_off_the_loop"): "hands the write to the executor on the loop",
    ("situations", "_save"): "hands the write to the executor on the loop",
    ("output_gate", "_budget_multiplier"): "async_refresh_budget fills its cache first",
    ("ws_panel_stats", "_get_observer_stats"): "the panel passes the counts in",
}
_WRITERS = {"write_text", "write_bytes", "write_json_atomic", "read_text", "read_bytes"}


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    return ".".join([node.id, *reversed(parts)]) if isinstance(node, ast.Name) else ""


def _touches_storage(name):
    return (name in ("sqlite3.connect", "_store.connect", "stores.connect",
                     "Image.open", "ZoneInfo", "open", "os.path.isfile", "os.path.isdir",
                     "os.path.exists", "os.listdir")
            or name.split(".")[-1] in _WRITERS)


def _calls(func):
    """The calls a function makes itself, not those inside nested functions
    and lambdas (that is how work is handed to the executor)."""
    waiting = list(ast.iter_child_nodes(func))
    while waiting:
        node = waiting.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            continue
        if isinstance(node, ast.Call):
            yield node.lineno, _dotted(node.func)
        # "for check in (one, two): check()" calls each of them.
        if isinstance(node, (ast.For, ast.AsyncFor)) and isinstance(node.iter, (ast.Tuple, ast.List)):
            for item in node.iter.elts:
                if _dotted(item):
                    yield item.lineno, _dotted(item)
        waiting.extend(ast.iter_child_nodes(node))


def _imports(tree, module, is_package):
    names = {}
    here = module.split(".") if module else []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.level:
            up = node.level - (1 if is_package else 0)
            base = here[:len(here) - up] if up else here
            target = base + (node.module.split(".") if node.module else [])
            for alias in node.names:
                names[alias.asname or alias.name] = (".".join(target), alias.name)
    return names


def loop_storage_calls(root):
    """"file:line function -> callee" for every direct call that reaches
    storage from a coroutine or a callback."""
    functions, imports, methods = defaultdict(list), {}, defaultdict(list)
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parts = path.relative_to(root).with_suffix("").parts
        package = parts[-1] == "__init__"
        module = ".".join(parts[:-1] if package else parts)
        imports[module] = _imports(tree, module, package)
        owners = {child: cls.name for cls in ast.walk(tree) if isinstance(cls, ast.ClassDef)
                  for child in cls.body}
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            on_loop = isinstance(node, ast.AsyncFunctionDef) or any(
                "callback" in ast.unparse(d) for d in node.decorator_list)
            entry = {"module": module, "name": node.name, "class": owners.get(node),
                     "on_loop": on_loop, "calls": list(_calls(node)),
                     "path": path.relative_to(root)}
            functions[module, node.name].append(entry)
            if entry["class"]:
                methods[node.name].append(entry)

    def find(module, name, hops=4):
        found = [f for f in functions[module, name] if not f["class"]]
        onward = imports.get(module, {}).get(name)
        return found or (find(*onward, hops - 1) if onward and hops else [])

    def resolve(caller, name):
        head, *rest = name.split(".")
        if not rest:
            return find(caller["module"], head)
        if head == "self" and len(rest) == 1:
            return [f for f in functions[caller["module"], rest[0]]
                    if f["class"] == caller["class"]]
        onward = imports[caller["module"]].get(head)
        if onward and len(rest) == 1:
            return find(".".join(filter(None, onward)), rest[0])
        # An object's method: followed when only one class has that name, and
        # it is not also a list, dict or set method.
        named = methods[rest[-1]]
        plain = any(hasattr(kind, rest[-1]) for kind in (list, dict, set))
        return named if len(named) == 1 and not plain else []

    everything = [f for group in functions.values() for f in group]
    stores = {id(f) for f in everything if any(_touches_storage(n) for _, n in f["calls"])
              and not f["on_loop"] and (f["module"], f["name"]) not in SAFE}
    grew = True
    while grew:
        grew = False
        for f in everything:
            if f["on_loop"] or id(f) in stores or (f["module"], f["name"]) in SAFE:
                continue
            if any(id(g) in stores for _, n in f["calls"] for g in resolve(f, n)):
                stores.add(id(f))
                grew = True
    return sorted(
        f"{f['path']}:{line} {f['name']} -> {name}"
        for f in everything if f["on_loop"] for line, name in f["calls"]
        if _touches_storage(name) or any(id(g) in stores for g in resolve(f, name)))


def test_no_coroutine_or_callback_reaches_a_store_directly():
    assert loop_storage_calls(COMP) == []


def test_the_guard_sees_direct_reexported_and_method_calls(tmp_path):
    (tmp_path / "store.py").write_text(
        "import sqlite3\ndef save():\n    sqlite3.connect('x')\n"
        "class Log:\n    def keep(self):\n        save()\n")
    (tmp_path / "front.py").write_text("from .store import save\n")
    (tmp_path / "use.py").write_text(
        "from . import front\n"
        "async def one():\n    front.save()\n"
        "async def two(core):\n    core.log.keep()\n"
        "async def fine(hass):\n    await hass.async_add_executor_job(lambda: front.save())\n")
    assert loop_storage_calls(tmp_path) == ["use.py:3 one -> front.save",
                                            "use.py:5 two -> core.log.keep"]


# ── The shared helpers ──────────────────────────────────────────────────────

async def _settled():
    """Wait for everything handed to the default executor."""
    await asyncio.get_running_loop().shutdown_default_executor()


async def test_on_the_loop_a_write_runs_on_another_thread(load):
    seen = []
    load("offload").run_off_loop(lambda: seen.append(threading.current_thread()))
    await _settled()
    assert len(seen) == 1 and seen[0] is not threading.current_thread()


def test_off_the_loop_a_write_runs_at_once(load):
    seen = []
    load("offload").run_off_loop(seen.append, 1)
    assert seen == [1]


def test_an_older_save_never_replaces_a_newer_one(load, monkeypatch):
    offload = load("offload")
    held, saved = [], []
    monkeypatch.setattr(offload, "run_off_loop", lambda func, *args: held.append((func, args)))
    saver = offload.LatestSave(saved.append)
    saver.save("old")
    saver.save("new")
    for func, args in reversed(held):
        func(*args)
    assert saved == ["new"]


# ── What is saved, and from which thread ────────────────────────────────────

@pytest.fixture
def off_loop(monkeypatch):
    """Wraps a function so it records whether it ran on the test's thread."""
    ran = []

    def watch(owner, name):
        original = getattr(owner, name)

        def spy(*args, **kwargs):
            ran.append(threading.current_thread() is not threading.main_thread())
            return original(*args, **kwargs)
        monkeypatch.setattr(owner, name, spy)
        return ran
    return watch


async def test_the_activity_log_is_written_in_the_background(load, tmp_path, monkeypatch, off_loop):
    db = load("database")
    monkeypatch.setattr(db, "_db_path", lambda: tmp_path / "conversations.db")
    ran = off_loop(db, "_session")
    db.save_activity(entity_id="light.hall", message="Hall light on")
    db.save_sentinel_event("cover.garage", "left_open", "Garage open")
    await _settled()
    assert ran == [True, True]
    with db._session() as conn:
        assert conn.execute("SELECT message FROM activity_log").fetchone()[0] == "Hall light on"
        assert conn.execute("SELECT detail FROM sentinel_events").fetchone()[0] == "Garage open"


async def test_calling_off_an_intrusion_judges_it_in_the_background(
        load, tmp_path, monkeypatch):
    intr, dr = load("intrusion"), load("decision_record")
    monkeypatch.setattr(intr, "LOG_PATH", tmp_path / "log.json")
    monkeypatch.setattr(intr, "_log", [])
    monkeypatch.setattr(intr, "_log_loaded", True)
    monkeypatch.setattr(intr, "_false_alarms", [])
    monkeypatch.setattr(intr, "_called_off_until", 0.0)
    monkeypatch.setattr(intr, "_last_decision_id", 7)
    judged = []
    monkeypatch.setattr(dr, "set_outcome", lambda rid, *a, **k: judged.append(
        (rid, threading.current_thread() is not threading.main_thread())) or True)
    intr.record_event("investigating", decision_id=7)
    intr.dismiss_intrusion("cat")
    assert intr.is_called_off()            # standing down never waits for a file
    await _settled()
    assert judged == [(7, True)]
    assert intr._last_decision_id is None
    saved = json.loads((tmp_path / "log.json").read_text())
    assert [ev["label"] for ev in saved] == ["false"]


async def test_a_new_intrusion_is_not_forgotten_by_an_older_verdict(load, monkeypatch):
    intr, dr = load("intrusion"), load("decision_record")
    monkeypatch.setattr(intr, "_last_decision_id", 7)

    def judge(*_args, **_kwargs):
        intr.set_last_decision_id(8)       # a new alert opens meanwhile
        return True
    monkeypatch.setattr(dr, "set_outcome", judge)
    intr._judge_false_alarm(7)
    assert intr._last_decision_id == 8


async def test_ignore_rules_and_offer_counts_are_saved_in_the_background(
        load, tmp_path, monkeypatch, off_loop):
    common, ignore, autonomy = load("core_common"), load("core_ignore"), load("core_autonomy")
    monkeypatch.setattr(ignore, "_ignore_file", lambda: str(tmp_path / "ignore.json"))
    monkeypatch.setattr(autonomy, "_autonomy_file", lambda: str(tmp_path / "autonomy.json"))
    ran = off_loop(common, "write_json_atomic")
    ignore.IgnoreManager().add("light.hall", 30, "testing")
    autonomy.AutonomyManager().record_acceptance("lights:hall")
    await _settled()
    assert ran == [True, True]
    assert json.loads((tmp_path / "ignore.json").read_text())[0]["entity_pattern"] == "light.hall"
    assert json.loads((tmp_path / "autonomy.json").read_text())["lights:hall"]["approvals"] == 1


async def test_a_prediction_gets_its_record_id_from_the_background(load, monkeypatch):
    cognition, dr = load("cognition"), load("decision_record")
    ran = []
    monkeypatch.setattr(dr, "record", lambda *a, **k: ran.append(
        threading.current_thread() is not threading.main_thread()) or 41)

    class Hass:
        async def async_add_executor_job(self, func, *args):
            return await asyncio.get_running_loop().run_in_executor(None, func, *args)

    found = [{"decision_id": cognition._log_decision("anticipation_overdue", {}, {}, "x", "y")},
             {"message": "no record"}]
    assert ran == []
    await cognition.async_record_decisions(Hass(), found)
    assert found == [{"decision_id": 41}, {"message": "no record"}]
    assert ran == [True]


async def test_the_house_mode_is_saved_in_the_background(load, tmp_path, monkeypatch, off_loop):
    modes = load("modes")
    monkeypatch.setattr(modes, "_mode_state_path", lambda: str(tmp_path / "mode.json"))
    monkeypatch.setattr(modes, "_load", lambda: None)
    monkeypatch.setattr(modes, "_state", {"mode": "normal"})
    ran = off_loop(modes, "write_json_atomic")
    modes.set_mode("away", "test")
    assert modes._state["mode"] == "away"
    await _settled()
    assert ran == [True]
    assert json.loads((tmp_path / "mode.json").read_text())["mode"] == "away"


async def test_the_adaptive_budget_is_read_in_the_background_before_the_gate(load, monkeypatch):
    gate, dr, config = load("output_gate"), load("decision_record"), load("nova_config")
    ran = []
    monkeypatch.setattr(config, "get", lambda key, default=None: True)
    monkeypatch.setattr(dr, "interruption_budget", lambda: ran.append(
        threading.current_thread() is not threading.main_thread()) or {"multiplier": 0.5})
    monkeypatch.setattr(gate, "_BUDGET_CACHE", {"ts": 0.0, "mult": 1.0})

    class Hass:
        async def async_add_executor_job(self, func, *args):
            return await asyncio.get_running_loop().run_in_executor(None, func, *args)

    await gate.async_refresh_budget(Hass())
    assert gate._budget_multiplier() == 0.5
    assert ran == [True]                   # the gate itself used the cached value
