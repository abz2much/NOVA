"""Nova never writes the user's own YAML files (10.0.0).

Provider keys live in the config entry and suggestions are handed over as text
to paste. This reads every module, so a writer can't come back unnoticed.
"""
from __future__ import annotations

import ast

import pytest

import contract_extract as ce

USER_FILES = ("secrets.yaml", "automations.yaml", "scripts.yaml", "scenes.yaml",
              "groups.yaml", "configuration.yaml")
WRITERS = {"fdopen", "mkstemp", "NamedTemporaryFile", "write_text", "write_bytes",
           "write_utf8_file", "write_utf8_file_atomic", "write_json_atomic",
           "save_yaml", "save_json", "AtomicWriter", "atomic_write", "AtomicFile",
           "copyfile", "copy2", "move", "rename", "unlink"}


def _docstrings(tree: ast.AST) -> set[int]:
    return {id(node.body[0].value) for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef))
            and node.body and isinstance(node.body[0], ast.Expr)}


def _writes(call: ast.Call) -> bool:
    name = getattr(call.func, "attr", getattr(call.func, "id", ""))
    called = ast.unparse(call.func)
    if name == "replace":      # os.replace or Path.replace(target), not str.replace(old, new)
        return called in ("os.replace", "replace") or len(call.args) == 1
    if name in WRITERS or called in ("os.open", "shutil.copy"):
        return True
    if name != "open":
        return False
    # open(path, mode) or path.open(mode); a mode that isn't written out may write.
    first = 1 if isinstance(call.func, ast.Name) else 0
    modes = [*call.args[first:first + 1], *(k.value for k in call.keywords if k.arg == "mode")]
    return any(not isinstance(m, ast.Constant) or set(str(m.value)) & set("wax+") for m in modes)


def writes_user_yaml(source: str) -> bool:
    """The file name and the write can sit in different functions, so the whole
    module counts."""
    tree = ast.parse(source)
    docs = _docstrings(tree)
    names_file = any(isinstance(n, ast.Constant) and isinstance(n.value, str)
                     and id(n) not in docs and any(f in n.value for f in USER_FILES)
                     for n in ast.walk(tree))
    return names_file and any(isinstance(n, ast.Call) and _writes(n)
                              for n in ast.walk(tree))


def test_nova_never_writes_user_yaml():
    found = [str(p.relative_to(ce.COMP)) for p in sorted(ce.COMP.rglob("*.py"))
             if writes_user_yaml(p.read_text(encoding="utf-8"))]
    assert found == []


@pytest.mark.parametrize("write", [
    "os.replace(tmp, path)", "os.fdopen(fd, 'w')", "tempfile.mkstemp()",
    "path.write_text(data)", "path.write_bytes(data)",
    "write_utf8_file_atomic(path, data)", "write_json_atomic(path, data)",
    "open(path, 'w')", "open(path, mode='ab')", "path.open('r+')",
    "open(path, how)", "os.open(path, flags)", "shutil.copy(tmp, path)", "shutil.move(tmp, path)",
    "os.rename(tmp, path)", "tmp.rename(path)", "tmp.replace(path)", "save_yaml(path, data)",
    "write_utf8_file(path, data)", "save_json(path, data)", "AtomicWriter(path)",
    "tempfile.NamedTemporaryFile('w')", "path.unlink()",
])
def test_the_guard_catches_a_writer(write):
    source = ("def _path(hass):\n    return hass.config.path('automations.yaml')\n"
              f"def _save(path, data):\n    {write}\n")
    assert writes_user_yaml(source)


@pytest.mark.parametrize("name", USER_FILES)
def test_the_guard_knows_each_user_file(name):
    assert writes_user_yaml(f"def f(hass, base):\n    open(f'{{base}}/{name}', 'w')\n")


@pytest.mark.parametrize("source", [
    "def f(path):\n    open(path + '/secrets.yaml')\n",               # only reads
    "def f(path):\n    open(path + '/secrets.yaml', 'r').read().replace('a', 'b')\n",
    "def f(path):\n    '''Not automations.yaml.'''\n    open(path, 'w')\n",
    "def f(path):\n    open(path, 'w')\n",                            # another file
])
def test_the_guard_leaves_other_modules_alone(source):
    assert not writes_user_yaml(source)


@pytest.mark.parametrize("name", ["create_automation", "suggestion_accept"])
def test_removed_actions_are_gone(name):
    assert name not in ce.registered_services()
    assert name not in ce.services_contract()
