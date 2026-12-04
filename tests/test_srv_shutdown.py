"""The server's cleanup leaves no background task running.

The cleanup ends these tasks itself, before the Bluetooth and BLE managers
stop, instead of leaving them to run_app's final cancel of all tasks: a
volume task could otherwise poll PipeWire for its sink for seconds more,
and a keep-alive monitor could restart its stream during shutdown.
"""

import asyncio
import contextlib
from pathlib import Path

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import audio_player
from custom_components.skelly_ultra.skelly_ultra_srv import server as server_module
from custom_components.skelly_ultra.skelly_ultra_srv.audio_player import AudioPlayer
from custom_components.skelly_ultra.skelly_ultra_srv.ble_session_manager import (
    BLESessionManager,
)
from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
)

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
    def __init__(self, error: BaseException | None = None) -> None:
        self.error = error
        self.stopped = False

    async def stop(self) -> None:
        self.stopped = True

    async def stop_background_scanner(self) -> None:
        if self.error:
            raise self.error

    async def stop_link_watch(self) -> None:
        pass


def make_server(tmp_path: Path, bt_error: BaseException | None = None):
    srv = object.__new__(server_module.SkellyUltraServer)
    srv._shutting_down = False
    srv._volume_tasks = set()
    srv.audio_player = AudioPlayer()
    srv.bt_manager = FakeManager(bt_error)
    srv.ble_manager = FakeManager()
    srv.app = {"upload_dir": tmp_path / "uploads"}
    return srv


async def test_cleanup_cancels_a_pending_volume_task(tmp_path: Path) -> None:
    srv = make_server(tmp_path)
    # Like _set_sink_volume_when_ready waiting for a sink
    task = asyncio.create_task(asyncio.sleep(60))
    srv._volume_tasks.add(task)
    task.add_done_callback(srv._volume_tasks.discard)

    await srv._on_cleanup(srv.app)

    assert task.cancelled()
    assert not other_tasks()


async def test_cleanup_stops_ble_after_a_failed_step(tmp_path: Path) -> None:
    srv = make_server(tmp_path, bt_error=RuntimeError("D-Bus gone"))

    await srv._on_cleanup(srv.app)

    assert srv.ble_manager.stopped


async def test_cleanup_finishes_before_passing_on_a_cancellation(
    tmp_path: Path,
) -> None:
    srv = make_server(tmp_path, bt_error=asyncio.CancelledError())

    with pytest.raises(asyncio.CancelledError):
        await srv._on_cleanup(srv.app)

    assert srv.ble_manager.stopped


async def run_like_aiohttp(cleanup) -> None:
    """Run cleanup the way web.run_app does on SIGINT or SIGTERM.

    run_app cancels its main task, whose `finally` then runs the app's
    cleanup, so the task counts as being cancelled the whole time.
    """
    done = asyncio.Event()

    async def main() -> None:
        try:
            await asyncio.sleep(60)
        finally:
            assert asyncio.current_task().cancelling()
            await cleanup()
            done.set()

    task = asyncio.create_task(main())
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert done.is_set()


async def test_classic_scanner_stops_in_aiohttps_cleanup() -> None:
    manager = BluetoothManager(allow_scanner=False)
    scanner = asyncio.create_task(asyncio.sleep(60))
    manager._scanner._task = scanner

    await run_like_aiohttp(manager.stop_background_scanner)

    assert scanner.cancelled()
    assert manager._scanner._task is None


async def test_a_cancelled_caller_stops_waiting_for_the_scanner() -> None:
    manager = BluetoothManager(allow_scanner=False)
    release = asyncio.Event()

    async def slow_to_stop() -> None:
        try:
            await asyncio.sleep(60)
        finally:
            await release.wait()

    scanner = manager._scanner._task = asyncio.create_task(slow_to_stop())
    await asyncio.sleep(0)
    caller = asyncio.create_task(manager.stop_background_scanner())
    await asyncio.sleep(0.05)
    caller.cancel()

    with pytest.raises(asyncio.CancelledError):
        await caller
    release.set()
    with contextlib.suppress(asyncio.CancelledError):
        await scanner
    assert not other_tasks()


class FakeSession:
    def __init__(self, address: str) -> None:
        self.address = address


async def test_ble_stop_disconnects_the_rest_after_a_cancelled_disconnect(
    monkeypatch,
) -> None:
    manager = BLESessionManager()
    manager._sessions = {
        "sess-a": FakeSession("AA:AA:AA:AA:AA:01"),
        "sess-b": FakeSession("AA:AA:AA:AA:AA:01"),
    }
    disconnected: list[str] = []

    async def disconnect_session(session_id: str) -> None:
        manager._sessions.pop(session_id)
        if session_id == "sess-a":
            # Like a disconnect timeout firing in an already cancelled task
            raise asyncio.CancelledError
        disconnected.append(session_id)

    monkeypatch.setattr(manager, "disconnect_session", disconnect_session)

    with pytest.raises(asyncio.CancelledError):
        await manager.stop()

    assert disconnected == ["sess-b"]


async def test_ble_stop_disconnects_devices_in_parallel(monkeypatch) -> None:
    manager = BLESessionManager()
    manager._sessions = {
        "sess-a1": FakeSession("aa:aa:aa:aa:aa:01"),
        "sess-b": FakeSession("AA:AA:AA:AA:AA:02"),
        "sess-a2": FakeSession("AA:AA:AA:AA:AA:01"),
    }
    events: list[str] = []

    async def disconnect_session(session_id: str) -> None:
        manager._sessions.pop(session_id)
        events.append(f"start {session_id}")
        # Like waiting for the device to confirm the disconnect
        await asyncio.sleep(0.05)
        events.append(f"end {session_id}")

    monkeypatch.setattr(manager, "disconnect_session", disconnect_session)

    await manager.stop()

    # The two devices at once; the two sessions of device 01 in turn
    assert events[:2] == ["start sess-a1", "start sess-b"]
    assert events.index("end sess-a1") < events.index("start sess-a2")
    assert manager._sessions == {}
