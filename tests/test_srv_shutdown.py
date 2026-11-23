"""The server's cleanup leaves no background task running.

The cleanup ends these tasks itself, before the Bluetooth and BLE managers
stop, instead of leaving them to run_app's final cancel of all tasks: a
volume task could otherwise poll PipeWire for its sink for seconds more,
and a keep-alive monitor could restart its stream during shutdown.
"""

import asyncio
from pathlib import Path

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import audio_player
from custom_components.skelly_ultra.skelly_ultra_srv import server as server_module
from custom_components.skelly_ultra.skelly_ultra_srv.audio_player import AudioPlayer

MAC = "1E:59:33:E7:93:AA"
NODE = "bluez_output.1E_59_33_E7_93_AA.1"


def other_tasks() -> set[asyncio.Task]:
    return asyncio.all_tasks() - {asyncio.current_task()}


async def wait_until(check, timeout: float = 5.0) -> None:
    async with asyncio.timeout(timeout):
        while not check():
            await asyncio.sleep(0.01)


@pytest.fixture
def keepalive_runs(monkeypatch):
    """Make the keep-alive stream run a shell command instead of pw-cat."""

    def run(command: str) -> None:
        # pw-cat's options follow and become the shell's $0, $1, ...
        monkeypatch.setattr(audio_player, "_KEEPALIVE_ARGS", ["sh", "-c", command])

    return run


async def test_close_ends_a_keepalive_waiting_to_restart(keepalive_runs) -> None:
    keepalive_runs("exit 1")
    player = AudioPlayer(keepalive=True)
    await player.start_keepalive(MAC, NODE)
    # The stream exited on its own; its monitor now waits to restart it
    await wait_until(lambda: MAC not in player._keepalives)
    assert player._keepalive_retries[MAC] == 1
    assert other_tasks()

    await player.close()

    assert not other_tasks()
    assert not player._keepalives


async def test_close_stops_a_running_keepalive(keepalive_runs) -> None:
    keepalive_runs("exec sleep 60")
    player = AudioPlayer(keepalive=True)
    await player.start_keepalive(MAC, NODE)
    process = player._keepalives[MAC]

    await player.close()

    assert process.returncode is not None
    assert not other_tasks()


class FakeManager:
    async def stop(self) -> None:
        pass

    async def stop_background_scanner(self) -> None:
        pass


async def test_cleanup_cancels_a_pending_volume_task(tmp_path: Path) -> None:
    srv = object.__new__(server_module.SkellyUltraServer)
    srv._shutting_down = False
    srv._volume_tasks = set()
    srv.audio_player = AudioPlayer()
    srv.bt_manager = srv.ble_manager = FakeManager()
    srv.app = {"upload_dir": tmp_path / "uploads"}
    # Like _set_sink_volume_when_ready waiting for a sink
    task = asyncio.create_task(asyncio.sleep(60))
    srv._volume_tasks.add(task)
    task.add_done_callback(srv._volume_tasks.discard)

    await srv._on_cleanup(srv.app)

    assert task.cancelled()
    assert not other_tasks()
