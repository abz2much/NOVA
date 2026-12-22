"""Storage writes started from plain functions, kept off the main loop.

A coroutine awaits hass.async_add_executor_job. A plain function cannot, and
Home Assistant may have called it on the event loop, where a slow disk or a
locked database would hold up the whole house. These helpers are for that.
"""
from __future__ import annotations

import asyncio
import itertools
import threading
from typing import Any, Callable


def run_off_loop(func: Callable[..., Any], *args: Any) -> None:
    """Run ``func`` on a worker thread when called on the event loop, and
    straight away anywhere else. Nothing waits for it, so ``func`` must deal
    with its own errors."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        func(*args)
        return
    loop.run_in_executor(None, func, *args)


class LatestSave:
    """Saves of one file through run_off_loop. Worker threads can finish out
    of order; a save older than one already written is skipped, so the file
    never goes back. ``write`` gets the arguments of save()."""

    def __init__(self, write: Callable[..., Any]) -> None:
        self._write = write
        self._turns = itertools.count(1)
        self._lock = threading.RLock()
        self._written = 0

    def save(self, *snapshot: Any) -> None:
        run_off_loop(self._write_turn, next(self._turns), snapshot)

    def _write_turn(self, turn: int, snapshot: tuple) -> None:
        with self._lock:
            if turn > self._written:
                self._write(*snapshot)
                self._written = max(self._written, turn)
