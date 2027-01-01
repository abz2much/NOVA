"""The phone notification's copy of an intrusion photo goes when its time is
up, without an error in the log, and a restart leaves none behind."""
from __future__ import annotations

import os
import time
from datetime import timedelta

import pytest

from homeassistant.util import dt as dt_util

from custom_components.nova import intrusion, nova_config
from .ha_test_common import async_fire_time_changed
from .test_action_log_websocket import _setup_nova


@pytest.fixture
def folder(hass, tmp_path, monkeypatch):
    nova_config.load()                  # as Nova's setup does
    monkeypatch.setattr(hass.config, "media_dirs", {"local": str(tmp_path)})
    monkeypatch.setattr("homeassistant.components.http.auth.async_sign_path",
                        lambda hass, path, expiry: path + "?authSig=test")
    return tmp_path / "nova_intrusion"


async def _pass(hass, minutes):
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=minutes))
    await hass.async_block_till_done()


async def test_the_timer_deletes_the_copy_without_an_error(hass, folder, tmp_path, caplog):
    still = tmp_path / "still.jpg"
    still.write_bytes(b"jpg")
    assert await intrusion.get_notification_image_url(hass, str(still))
    assert len(list(folder.iterdir())) == 1
    await _pass(hass, 61)
    assert list(folder.iterdir()) == []
    assert still.exists()
    assert "Error doing job" not in caplog.text


async def test_copies_left_by_a_restart_are_cleared(hass, folder):
    folder.mkdir()
    old, fresh, other = folder / "old.jpg", folder / "fresh.jpg", folder / "notes.txt"
    for path in (old, fresh, other):
        path.write_bytes(b"x")
    long_ago = time.time() - 2 * 3600
    os.utime(old, (long_ago, long_ago))
    os.utime(other, (long_ago, long_ago))

    await intrusion.async_clear_notify_copies(hass)
    assert not old.exists() and fresh.exists()      # a fresh one may still be shown

    aged = time.time() - 3601
    os.utime(fresh, (aged, aged))
    await _pass(hass, 61)
    assert not fresh.exists()
    assert other.exists()                           # never Nova's to delete


async def test_no_timer_is_left_once_home_assistant_has_closed(hass, folder, tmp_path):
    """Deleting a copy needs a worker thread, and those are gone by then. The
    next start clears what is left."""
    await _setup_nova(hass)
    still = tmp_path / "still.jpg"
    still.write_bytes(b"jpg")
    assert await intrusion.get_notification_image_url(hass, str(still))
    await intrusion.async_clear_notify_copies(hass)
    await hass.async_stop(force=True)
    for copy in folder.iterdir():
        os.utime(copy, (0, 0))
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=61), fire_all=True)
    await hass.async_block_till_done()
    assert len(list(folder.iterdir())) == 1


async def test_no_media_folder_is_fine(hass, monkeypatch):
    monkeypatch.setattr(hass.config, "media_dirs", {})
    await intrusion.async_clear_notify_copies(hass)
