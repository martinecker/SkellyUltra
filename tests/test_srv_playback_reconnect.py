"""BLE reconnects while audio plays and BLE scanning is paused for it.

Nothing fills the scan cache then. The device's BlueZ object is used
without a scan; without one, only adapters carrying no audio are scanned.
"""

import asyncio
from types import SimpleNamespace

import pytest
from bleak.backends.device import BLEDevice

from custom_components.skelly_ultra.skelly_ultra_srv import ble_session_manager, bluez
from custom_components.skelly_ultra.skelly_ultra_srv.adapter_selection import (
    LiveConstraints,
)
from custom_components.skelly_ultra.skelly_ultra_srv.ble_session_manager import (
    BLESessionManager,
)
from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    DeviceInfo,
)
from custom_components.skelly_ultra.skelly_ultra_srv.server import SkellyUltraServer

from .test_srv_sessions import FakeClient

ADDRESS = "AA:BB:CC:DD:EE:FF"
OBJECT = "dev_AA_BB_CC_DD_EE_FF"
HCI1 = "/org/bluez/hci1"


class Value:
    def __init__(self, value) -> None:
        self.value = value


def bluez_objects(*adapters: str) -> dict:
    """BlueZ objects of ADDRESS on the given adapters."""
    return {
        f"/org/bluez/{adapter}/{OBJECT}": {
            "org.bluez.Device1": {
                "Address": Value(ADDRESS),
                "Alias": Value("Animated Skelly"),
                "Connected": Value(False),
            }
        }
        for adapter in adapters
    }


class FakeScanner:
    """BleakScanner that sees ADDRESS on its adapter right after starting."""

    created: list[str | None]

    def __init__(self, detection_callback, bluez=None) -> None:
        self.adapter = (bluez or {}).get("adapter")
        self.callback = detection_callback
        FakeScanner.created.append(self.adapter)

    async def start(self) -> None:
        device = BLEDevice(
            ADDRESS, "Animated Skelly", {"path": f"/org/bluez/{self.adapter}/{OBJECT}"}
        )
        self.callback(device, SimpleNamespace(rssi=-60, platform_data=None))

    async def stop(self) -> None:
        pass


@pytest.fixture
def manager(monkeypatch):
    FakeScanner.created = []
    monkeypatch.setattr(ble_session_manager, "BleakClient", FakeClient)
    monkeypatch.setattr(ble_session_manager, "BleakScanner", FakeScanner)
    manager = BLESessionManager()
    manager._scanners = {"hci0": object(), "hci1": object()}

    async def no_stale_link(address: str) -> bool:
        return False

    manager._disconnect_stale_bluez_link = no_stale_link
    return manager


def use_bluez_objects(monkeypatch, objects: dict) -> None:
    async def get_objects(bus=None) -> dict:
        return objects

    monkeypatch.setattr(bluez, "managed_objects", get_objects)


async def connect(manager) -> str:
    session_id, _address, _mtu = await manager.create_session(ADDRESS, "", timeout=1)
    return manager._sessions[session_id].client.device.details["path"]


async def test_connects_through_the_bluez_object_without_a_scan(
    manager, monkeypatch
) -> None:
    use_bluez_objects(monkeypatch, bluez_objects("hci1"))
    await manager.pause_scanning()

    assert await connect(manager) == f"/org/bluez/hci1/{OBJECT}"
    assert FakeScanner.created == []


async def test_prefers_the_adapter_of_the_last_session(manager, monkeypatch) -> None:
    use_bluez_objects(monkeypatch, bluez_objects("hci0", "hci1"))
    manager._last_adapter[ADDRESS] = "hci1"
    await manager.pause_scanning()

    assert await connect(manager) == f"/org/bluez/hci1/{OBJECT}"


async def test_without_an_object_scans_only_adapters_without_audio(
    manager, monkeypatch
) -> None:
    use_bluez_objects(monkeypatch, {})
    manager.set_audio_adapters_provider(lambda: {"hci0"})
    await manager.pause_scanning()

    assert await connect(manager) == f"/org/bluez/hci1/{OBJECT}"
    assert FakeScanner.created == ["hci1"]


async def test_audio_on_every_adapter_means_no_scan(manager, monkeypatch) -> None:
    use_bluez_objects(monkeypatch, {})
    manager.set_audio_adapters_provider(lambda: {"hci0", "hci1"})
    await manager.pause_scanning()

    with pytest.raises(RuntimeError, match="Device not found"):
        await connect(manager)
    assert FakeScanner.created == []


async def test_without_playback_it_waits_for_the_background_scanner(
    manager, monkeypatch
) -> None:
    use_bluez_objects(monkeypatch, bluez_objects("hci1"))
    waited: list[float] = []

    async def wait_for_device(find_cached, matches, timeout):
        waited.append(timeout)

    manager._wait_for_device = wait_for_device
    with pytest.raises(RuntimeError, match="Device not found"):
        await connect(manager)
    assert waited == [1]


def test_adapters_with_a_live_link_count_as_carrying_audio() -> None:
    connected = {
        "1E:59:33:E7:93:88": DeviceInfo("Santa", "1E:59:33:E7:93:88", HCI1, None),
        "F5:A1:BC:80:63:EC": DeviceInfo("Ultra", "F5:A1:BC:80:63:EC", None, None),
    }
    server = SimpleNamespace(
        bt_manager=SimpleNamespace(get_connected_devices=lambda: connected),
        _adapter_name=SkellyUltraServer._adapter_name,
    )
    assert SkellyUltraServer._audio_adapters(server) == {"hci1"}


async def test_a_pinned_adapter_uses_its_bluez_object_without_waiting(
    manager, monkeypatch
) -> None:
    """The live link's adapter wins, though nothing has seen the device there."""
    use_bluez_objects(monkeypatch, bluez_objects("hci0", "hci1"))
    manager._last_adapter[ADDRESS] = "hci1"
    manager.set_live_constraints_provider(
        lambda address: LiveConstraints(needs_slot=True, pinned="hci0")
    )
    await manager.pause_scanning()
    loop = asyncio.get_running_loop()
    began = loop.time()

    session_id, _address, _mtu = await manager.create_session(ADDRESS, "", timeout=5)

    assert loop.time() - began < 1.0
    path = manager._sessions[session_id].client.device.details["path"]
    assert path == f"/org/bluez/hci0/{OBJECT}"


class SlowScanner(FakeScanner):
    """A scanner whose start BlueZ answers only after the caller gave up."""

    answer: asyncio.Event
    stopped: list[str | None]

    async def start(self) -> None:
        await SlowScanner.answer.wait()

    async def stop(self) -> None:
        SlowScanner.stopped.append(self.adapter)


async def test_a_scan_start_answered_after_a_cancel_is_stopped(
    manager, monkeypatch
) -> None:
    SlowScanner.answer = asyncio.Event()
    SlowScanner.stopped = []
    monkeypatch.setattr(ble_session_manager, "BleakScanner", SlowScanner)
    use_bluez_objects(monkeypatch, {})
    manager.set_audio_adapters_provider(lambda: {"hci0"})
    await manager.pause_scanning()

    connect = asyncio.create_task(manager.create_session(ADDRESS, "", timeout=5))
    await asyncio.sleep(0.05)
    connect.cancel()
    SlowScanner.answer.set()
    with pytest.raises(asyncio.CancelledError):
        await connect
    for _ in range(10):
        await asyncio.sleep(0.01)

    assert SlowScanner.stopped == ["hci1"]


async def test_a_cached_device_on_another_adapter_keeps_the_pin(
    manager, monkeypatch
) -> None:
    """Seen on hci1 just before the audio started, but its live link is on hci0."""
    use_bluez_objects(monkeypatch, bluez_objects("hci0", "hci1"))
    seen = BLEDevice(ADDRESS, "Animated Skelly", {"path": f"/org/bluez/hci1/{OBJECT}"})
    manager._on_detection(seen, SimpleNamespace(rssi=-60, platform_data=None))
    manager.set_live_constraints_provider(
        lambda address: LiveConstraints(needs_slot=True, pinned="hci0")
    )
    await manager.pause_scanning()

    assert await connect(manager) == f"/org/bluez/hci0/{OBJECT}"
