"""The REST server ends playback on a Skelly whose live link dropped.

Its stale-connection check only runs with the background scanner, which is
paused while audio plays. A Skelly that dropped its classic link mid-clip
(it does when its BLE link drops) still counted as connected and playing
until pw-play finished the clip, and PipeWire may have moved the clip to
another speaker. A D-Bus signal watch now notices the drop right away.
"""

import asyncio
import contextlib
from pathlib import Path
from typing import Any

import pytest
from dbus_fast import Message, MessageType, Variant

from custom_components.skelly_ultra.skelly_ultra_srv import (
    bluetooth_manager as bt_module,
)
from custom_components.skelly_ultra.skelly_ultra_srv import server as server_module
from custom_components.skelly_ultra.skelly_ultra_srv.audio_player import (
    AudioPlayer,
    PlaybackSession,
)
from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
    DeviceInfo,
)

MAC = "F5:A1:BC:80:63:EC"
OTHER = "1E:59:33:E7:93:88"
HCI0 = "/org/bluez/hci0"
HCI1 = "/org/bluez/hci1"
DEV_PATH = f"{HCI0}/dev_F5_A1_BC_80_63_EC"


class FakeDevice:
    async def call_disconnect(self) -> None:
        return None


class FakeProps:
    def __init__(self, connected: bool) -> None:
        self.connected = connected

    async def call_get(self, interface: str, name: str) -> Any:
        assert name == "Connected"
        return Variant("b", self.connected)


def make_manager(monkeypatch, *, connected_now: bool | None = False):
    """A manager tracking MAC on hci0; connected_now=None: object is gone."""
    manager = BluetoothManager(allow_scanner=False)
    manager._connected_devices[MAC] = DeviceInfo("Skelly", MAC, HCI0, "node")
    manager._slots.occupy(HCI0, MAC)
    lost: list[str] = []

    async def on_lost(mac: str) -> None:
        lost.append(mac)

    async def interfaces(mac, adapter_path=None, ensure_discovered=True):
        if connected_now is None:
            raise RuntimeError("Device not found")
        return FakeDevice(), FakeProps(connected_now)

    monkeypatch.setattr(manager._bluez, "device_interfaces", interfaces)
    manager.set_link_lost_callback(on_lost)
    return manager, lost


def changed(path: str, props: dict, interface: str = "org.bluez.Device1"):
    return Message.new_signal(
        path,
        "org.freedesktop.DBus.Properties",
        "PropertiesChanged",
        "sa{sv}as",
        [interface, props, []],
    )


async def settle(manager: BluetoothManager) -> None:
    await asyncio.gather(*manager._link_lost_tasks)


async def test_dropped_link_is_forgotten_and_reported(monkeypatch) -> None:
    manager, lost = make_manager(monkeypatch)

    manager._on_bus_message(changed(DEV_PATH, {"Connected": Variant("b", False)}))
    await settle(manager)

    assert lost == [MAC]
    assert MAC not in manager.get_connected_devices()
    assert manager._slots.occupant(HCI0) is None


async def test_gone_device_object_counts_as_dropped(monkeypatch) -> None:
    manager, lost = make_manager(monkeypatch, connected_now=None)

    manager._on_bus_message(changed(DEV_PATH, {"Connected": Variant("b", False)}))
    await settle(manager)

    assert lost == [MAC]


@pytest.mark.parametrize(
    "message",
    [
        changed(DEV_PATH, {"Connected": Variant("b", True)}),
        changed(DEV_PATH, {"RSSI": Variant("n", -60)}),
        changed(
            DEV_PATH, {"Connected": Variant("b", False)}, "org.bluez.MediaControl1"
        ),
        # Same device, but its object on an adapter it isn't connected on
        changed(f"{HCI1}/dev_F5_A1_BC_80_63_EC", {"Connected": Variant("b", False)}),
        changed(f"{HCI0}/dev_1E_59_33_E7_93_88", {"Connected": Variant("b", False)}),
    ],
)
async def test_other_signals_change_nothing(monkeypatch, message) -> None:
    manager, lost = make_manager(monkeypatch)

    assert manager._on_bus_message(message) is None
    assert not manager._link_lost_tasks
    assert MAC in manager.get_connected_devices()
    assert not lost


async def test_non_signal_messages_are_ignored(monkeypatch) -> None:
    manager, _ = make_manager(monkeypatch)
    reply = Message(
        message_type=MessageType.METHOD_RETURN, reply_serial=1, sender=":1.1"
    )

    assert manager._on_bus_message(reply) is None
    assert not manager._link_lost_tasks


async def test_link_back_up_by_then_is_kept(monkeypatch) -> None:
    # A reconnect got the device's lock first and brought the link back
    manager, lost = make_manager(monkeypatch, connected_now=True)

    manager._on_bus_message(changed(DEV_PATH, {"Connected": Variant("b", False)}))
    await settle(manager)

    assert not lost
    assert MAC in manager.get_connected_devices()


async def test_device_reconnected_on_another_adapter_is_kept(monkeypatch) -> None:
    manager, lost = make_manager(monkeypatch)

    async with manager._slots.device_lock(MAC):
        manager._on_bus_message(changed(DEV_PATH, {"Connected": Variant("b", False)}))
        # A connect holding the lock moved the device to hci1
        manager._connected_devices[MAC] = DeviceInfo("Skelly", MAC, HCI1, "node")
    await settle(manager)

    assert not lost
    assert manager.get_connected_devices()[MAC].adapter_path == HCI1


async def test_callback_error_is_logged(monkeypatch, caplog) -> None:
    manager, _ = make_manager(monkeypatch)

    async def broken(mac: str) -> None:
        raise RuntimeError("boom")

    manager.set_link_lost_callback(broken)
    manager._on_bus_message(changed(DEV_PATH, {"Connected": Variant("b", False)}))
    await settle(manager)

    assert "Error handling the dropped link" in caplog.text
    assert MAC not in manager.get_connected_devices()


async def test_stale_check_reports_the_dropped_link(monkeypatch) -> None:
    manager, lost = make_manager(monkeypatch)

    async def no_node(mac: str, attempts: int = 1) -> None:
        return None

    monkeypatch.setattr(bt_module, "resolve_bluez_output_node", no_node)

    await manager._async_validate_connected_devices()
    await settle(manager)

    assert lost == [MAC]
    assert MAC not in manager.get_connected_devices()


async def test_stale_check_report_survives_a_scanner_pause(monkeypatch) -> None:
    manager, _ = make_manager(monkeypatch)
    started = asyncio.Event()
    release = asyncio.Event()
    finished: list[str] = []

    async def no_node(mac: str, attempts: int = 1) -> None:
        return None

    async def slow_lost(mac: str) -> None:
        started.set()
        await release.wait()
        finished.append(mac)

    monkeypatch.setattr(bt_module, "resolve_bluez_output_node", no_node)
    manager.set_link_lost_callback(slow_lost)

    # The scanner task runs the stale check; a play pauses (cancels) it
    check = asyncio.create_task(manager._async_validate_connected_devices())
    await started.wait()
    check.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await check

    # The device stays locked (no reconnect) until the report is done
    assert manager._slots.device_lock(MAC).locked()
    release.set()
    await settle(manager)
    assert finished == [MAC]
    assert not manager._slots.device_lock(MAC).locked()


async def test_stale_check_does_not_wait_for_the_report(monkeypatch) -> None:
    # A play pausing the scanner waits for the stale check, while holding
    # the target lock that stopping playback on the dropped Skelly needs
    manager, _ = make_manager(monkeypatch)
    release = asyncio.Event()

    async def no_node(mac: str, attempts: int = 1) -> None:
        return None

    async def blocked_lost(mac: str) -> None:
        await release.wait()

    monkeypatch.setattr(bt_module, "resolve_bluez_output_node", no_node)
    manager.set_link_lost_callback(blocked_lost)

    async with asyncio.timeout(2):
        await manager._async_validate_connected_devices()

    release.set()
    await settle(manager)


async def test_stale_check_keeps_a_link_a_connect_brought_back(
    monkeypatch,
) -> None:
    manager, lost = make_manager(monkeypatch)
    disconnects: list[str] = []

    async def no_node(mac: str, attempts: int = 1) -> None:
        return None

    async def disconnect(mac: str) -> bool:
        disconnects.append(mac)
        return True

    monkeypatch.setattr(bt_module, "resolve_bluez_output_node", no_node)
    monkeypatch.setattr(manager, "_async_disconnect", disconnect)

    async with manager._slots.device_lock(MAC):
        await manager._async_validate_connected_devices()
        # A connect holding the lock recorded the link afresh
        manager._connected_devices[MAC] = DeviceInfo("Skelly", MAC, HCI0, "node")
    await settle(manager)

    assert not disconnects
    assert not lost
    assert MAC in manager.get_connected_devices()


class FakeBus:
    def __init__(self, error: bool = False) -> None:
        self.error = error
        self.calls: list[tuple[str, list]] = []
        self.handlers: list = []

    async def call(self, message: Message) -> Message:
        self.calls.append((message.member, message.body))
        if self.error:
            return Message(
                message_type=MessageType.ERROR,
                error_name="org.freedesktop.DBus.Error.AccessDenied",
                reply_serial=1,
                sender="org.freedesktop.DBus",
            )
        return Message(
            message_type=MessageType.METHOD_RETURN,
            reply_serial=1,
            sender="org.freedesktop.DBus",
        )

    def add_message_handler(self, handler) -> None:
        self.handlers.append(handler)

    def remove_message_handler(self, handler) -> None:
        self.handlers.remove(handler)


async def test_watch_starts_once_and_stops(monkeypatch) -> None:
    manager, lost = make_manager(monkeypatch)
    bus = FakeBus()

    async def get_bus():
        return bus

    monkeypatch.setattr(manager._bluez, "bus", get_bus)

    await manager.start_link_watch()
    await manager.start_link_watch()

    assert bus.calls == [("AddMatch", [bt_module._DEVICE_CHANGED_RULE])]
    assert len(bus.handlers) == 1

    # A drop being handled when the server shuts down
    hold = manager._slots.device_lock(MAC)
    await hold.acquire()
    bus.handlers[0](changed(DEV_PATH, {"Connected": Variant("b", False)}))
    pending = set(manager._link_lost_tasks)
    assert pending

    await manager.stop_link_watch()
    hold.release()

    assert not bus.handlers
    assert bus.calls[-1] == ("RemoveMatch", [bt_module._DEVICE_CHANGED_RULE])
    assert all(task.done() for task in pending)
    assert not manager._link_lost_tasks
    # The pending drop was cancelled before it could report anything
    await asyncio.sleep(0)
    assert not lost
    assert MAC in manager.get_connected_devices()


async def test_connect_waits_for_the_drop_to_be_handled(monkeypatch) -> None:
    manager, _ = make_manager(monkeypatch)
    order: list[str] = []
    release = asyncio.Event()

    async def slow_lost(mac: str) -> None:
        order.append("lost start")
        await release.wait()
        order.append("lost end")

    manager.set_link_lost_callback(slow_lost)
    manager._on_bus_message(changed(DEV_PATH, {"Connected": Variant("b", False)}))
    await asyncio.sleep(0.01)

    async def connect() -> None:
        # Like connect_by_mac: one pair/connect/disconnect per device
        async with manager._slots.device_lock(MAC):
            order.append("connect")

    connecting = asyncio.create_task(connect())
    await asyncio.sleep(0.01)
    assert order == ["lost start"]

    release.set()
    await connecting
    await settle(manager)

    assert order == ["lost start", "lost end", "connect"]


async def test_watch_refused_by_dbus_raises(monkeypatch) -> None:
    manager, _ = make_manager(monkeypatch)
    bus = FakeBus(error=True)

    async def get_bus():
        return bus

    monkeypatch.setattr(manager._bluez, "bus", get_bus)

    with pytest.raises(RuntimeError, match="Could not watch"):
        await manager.start_link_watch()
    assert not bus.handlers


async def start_session(player: AudioPlayer, target: str) -> PlaybackSession:
    process = await asyncio.create_subprocess_exec("sleep", "60")
    player._request_seq += 1
    session = PlaybackSession(process, "clip.wav", target, player._request_seq)
    player._playback_sessions[target] = session
    return session


def make_server(tmp_path: Path):
    srv = object.__new__(server_module.SkellyUltraServer)
    srv._shutting_down = False
    srv.audio_player = AudioPlayer()
    return srv


async def test_server_stops_playback_on_the_dropped_skelly(tmp_path: Path) -> None:
    srv = make_server(tmp_path)
    dropped = await start_session(srv.audio_player, MAC)
    other = await start_session(srv.audio_player, OTHER)
    stopped_keepalives: list[str | None] = []

    async def stop_keepalive(target: str | None = None) -> None:
        stopped_keepalives.append(target)

    srv.audio_player.stop_keepalive = stop_keepalive
    try:
        await srv._on_live_link_lost(MAC)

        assert dropped.process.returncode is not None
        assert not srv.audio_player.is_playing(MAC)
        assert srv.audio_player.is_playing(OTHER)
        assert stopped_keepalives == [MAC]
    finally:
        other.process.kill()
        await other.process.wait()


async def test_server_stops_a_play_on_the_default_sink(tmp_path: Path) -> None:
    srv = make_server(tmp_path)
    default = await start_session(srv.audio_player, "default")

    async def stop_keepalive(target: str | None = None) -> None:
        return None

    srv.audio_player.stop_keepalive = stop_keepalive

    await srv._on_live_link_lost(MAC)

    assert default.process.returncode is not None
    assert not srv.audio_player.is_playing()


async def test_server_ignores_drops_while_shutting_down(tmp_path: Path) -> None:
    srv = make_server(tmp_path)
    session = await start_session(srv.audio_player, MAC)
    srv._shutting_down = True
    try:
        await srv._on_live_link_lost(MAC)

        assert srv.audio_player.is_playing(MAC)
    finally:
        session.process.kill()
        await session.process.wait()


async def test_server_cleanup_stops_the_watch(tmp_path: Path) -> None:
    srv = make_server(tmp_path)
    calls: list[str] = []

    class FakeBt:
        async def stop_link_watch(self) -> None:
            calls.append("watch")

        async def stop_background_scanner(self) -> None:
            calls.append("scanner")

    class FakeBle:
        async def stop(self) -> None:
            calls.append("ble")

    srv._volume_tasks = set()
    srv.bt_manager = FakeBt()
    srv.ble_manager = FakeBle()
    srv.app = {"upload_dir": tmp_path / "uploads"}

    await srv._on_cleanup(srv.app)

    assert calls == ["watch", "scanner", "ble"]
