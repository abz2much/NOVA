"""Home Assistant's log is shared in bug reports, so it holds no setting
values (an address can carry a password) and none of what Nova said, was
told or remembers."""
from __future__ import annotations

import ast
import logging
import pathlib

import pytest

COMP = pathlib.Path(__file__).resolve().parents[2] / "custom_components" / "nova"
SECRET = "http://user:hunter2@nas.example/api"

# Names that hold spoken words, a reply, a remembered fact or a setting's value.
_PRIVATE = {"text", "message", "response_text", "value", "answer", "said", "bad", "unsupported",
            "summary", "detail"}
_PRIVATE_FILES = ("websocket.py", "nova_config.py", "briefing.py", "proactive_briefing.py",
                  "conversation.py", "knowledge.py", "core_delivery.py", "observer.py",
                  "cognitive/coordinator.py", "proactive_audio.py", "local_engine.py",
                  "camera.py", "camera_semantic.py")


def _private_log_lines(source):
    """Lines of `_LOGGER` calls that pass private text; its length is fine."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not (isinstance(node, ast.Call) and ast.unparse(node.func).startswith("_LOGGER.")):
            continue
        for arg in node.args[1:]:
            whole = ast.unparse(arg)
            names = {n.id for n in ast.walk(arg) if isinstance(n, ast.Name)}
            if (names & _PRIVATE or ".get('message'" in whole) and not whole.startswith("len("):
                found.append(node.lineno)
    return sorted(set(found))


@pytest.mark.parametrize("name", _PRIVATE_FILES)
def test_private_text_is_not_logged(name):
    assert _private_log_lines((COMP / name).read_text(encoding="utf-8")) == []


def test_the_check_sees_private_text():
    assert _private_log_lines(
        "_LOGGER.info('x %s', text[:50])\n_LOGGER.info('x %d', len(text))\n"
        "_LOGGER.info('x %s', str(value)[:80])\n") == [1, 3]


def test_saving_a_setting_logs_only_its_name(load, tmp_path, monkeypatch, caplog):
    config = load("nova_config")
    monkeypatch.setattr(config, "save", lambda: True)
    monkeypatch.setattr(config, "_ensure_loaded", lambda: None)
    monkeypatch.setattr(config, "_cache_dict", dict)
    with caplog.at_level(logging.DEBUG, logger=config.__name__):
        config.set("document_url", SECRET)
    assert "document_url" in caplog.text
    assert "hunter2" not in caplog.text
