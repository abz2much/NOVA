"""Notices Nova reading a file, opening a database or decoding a picture on
Home Assistant's main loop, which stops all of Home Assistant until it ends.

conftest.py runs every integration test under it. It sees what really ran, so
it also catches what tests/unit/test_main_loop_storage.py, which reads the
source, cannot follow.
"""
import asyncio
import builtins
import functools
import inspect
import io
import os
import sqlite3
import sys

from PIL import Image

WATCHED = [(sqlite3, "connect"), (builtins, "open"), (io, "open"), (Image, "open"),
           (os, "listdir"), (os, "makedirs"), (os, "replace"), (os, "unlink"),
           (os.path, "exists"), (os.path, "isdir"), (os.path, "isfile")]
NOVA = os.path.join("custom_components", "nova") + os.sep
TESTS = os.path.dirname(os.path.abspath(__file__))


def _nova_calls(frame) -> list[str]:
    """The Nova calls that led here on the loop, innermost first. Empty when
    it isn't Nova's doing: Home Assistant or a test did the work itself, a
    test called one of Nova's plain functions, or a module was being loaded."""
    calls: list[str] = []
    outermost = None
    while frame is not None:
        code = frame.f_code
        if NOVA in code.co_filename:
            if code.co_name == "<module>":
                return []
            calls.append(f"{code.co_filename.split(NOVA)[1]}:{frame.f_lineno} {code.co_name}")
            outermost = code
        elif code.co_filename.startswith(TESTS):
            # Awaiting Nova's own coroutine is Nova's work, a plain call isn't.
            return calls if outermost and outermost.co_flags & inspect.CO_COROUTINE else []
        elif os.sep + "homeassistant" + os.sep in code.co_filename:
            return calls
        frame = frame.f_back
    return calls


def watch(monkeypatch) -> list[str]:
    """Wrap the slow calls for one test. Gives the list they are noted in."""
    seen: list[str] = []

    def wrap(module, name):
        real = getattr(module, name)

        @functools.wraps(real)
        def watched(*args, **kwargs):
            try:
                asyncio.get_running_loop()
            except RuntimeError:
                return real(*args, **kwargs)
            if calls := _nova_calls(sys._getframe(1)):
                seen.append(f"{module.__name__}.{name}: " + " < ".join(calls))
            return real(*args, **kwargs)
        monkeypatch.setattr(module, name, watched)

    for module, name in WATCHED:
        wrap(module, name)
    return seen
