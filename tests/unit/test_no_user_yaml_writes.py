"""Nova never writes the user's own YAML files (10.0.0).

Provider keys live in the config entry and suggestions are handed over as text
to paste. This reads every module, so a writer can't come back unnoticed.
"""
from __future__ import annotations

import ast

import pytest

import contract_extract as ce

USER_FILES = ("secrets.yaml", "automations.yaml")
WRITERS = {"replace", "fdopen", "mkstemp", "write_text", "write_bytes",
           "write_utf8_file_atomic", "write_json_atomic"}


def _docstrings(tree: ast.AST) -> set[int]:
    return {id(node.body[0].value) for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef))
            and node.body and isinstance(node.body[0], ast.Expr)}


def _writes(call: ast.Call) -> bool:
    name = getattr(call.func, "attr", getattr(call.func, "id", ""))
    if name == "replace":      # os.replace, not str.replace
        return ast.unparse(call.func) in ("os.replace", "replace")
    if name in WRITERS:
        return True
    if name != "open":
        return False
    texts = [n.value for arg in [*call.args, *(k.value for k in call.keywords)]
             for n in ast.walk(arg)
             if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    return any(t and set(t) <= set("rwaxbt+") and set(t) & set("wax+") for t in texts)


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
])
def test_the_guard_catches_a_writer(write):
    source = ("def _path(hass):\n    return hass.config.path('automations.yaml')\n"
              f"def _save(path, data):\n    {write}\n")
    assert writes_user_yaml(source)


@pytest.mark.parametrize("source", [
    "def f(path):\n    open(path + '/secrets.yaml')\n",               # only reads
    "def f(path):\n    '''Not automations.yaml.'''\n    open(path, 'w')\n",
    "def f(path):\n    open(path, 'w')\n",                            # another file
])
def test_the_guard_leaves_other_modules_alone(source):
    assert not writes_user_yaml(source)


@pytest.mark.parametrize("name", ["create_automation", "suggestion_accept"])
def test_removed_actions_are_gone(name):
    assert name not in ce.registered_services()
    assert name not in ce.services_contract()
