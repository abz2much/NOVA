"""The guard every integration test runs under notices slow work on the main
loop, and only there."""
import asyncio

from custom_components.nova import nova_config


async def test_the_guard_notices_nova_reading_a_file_only_on_the_loop(
        slow_work_on_the_loop, monkeypatch, tmp_path):
    monkeypatch.setattr(nova_config, "_config_path", lambda: tmp_path / "config.json")
    loop = asyncio.get_running_loop()
    await loop.run_in_executor(None, nova_config._read_file)
    assert not slow_work_on_the_loop
    loop.call_soon(nova_config._read_file)
    await asyncio.sleep(0.01)
    assert any("nova_config.py" in line for line in slow_work_on_the_loop)
    slow_work_on_the_loop.clear()
