"""BluetoothManager keys connected devices by the upper-case MAC.

Callers may spell a MAC in any case; connecting with one spelling and
looking up, disconnecting or unpairing with another finds the same entry.
"""

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import bluez
from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
)

MAC = "1E:59:33:E7:93:AA"
HCI0 = "/org/bluez/hci0"


class FakeDevice:
    def __init__(self) -> None:
        self.disconnects = 0

    async def call_disconnect(self) -> None:
        self.disconnects += 1


@pytest.fixture
def manager(monkeypatch) -> BluetoothManager:
    manager = BluetoothManager(allow_scanner=False)
    device = FakeDevice()
    manager.fake_device = device  # type: ignore[attr-defined]

    async def device_property(props, name):
        return "Skelly"

    async def device_interfaces(mac, **kwargs):
        return device, None

    monkeypatch.setattr(bluez, "device_property", device_property)
    monkeypatch.setattr(manager._bluez, "device_interfaces", device_interfaces)
    return manager


async def connect(manager: BluetoothManager, mac: str) -> None:
    await manager._async_record_connection(mac.upper(), mac, HCI0, None)


async def test_connected_devices_are_keyed_by_upper_case_mac(manager) -> None:
    await connect(manager, MAC.lower())
    await connect(manager, MAC)

    devices = manager.get_connected_devices()
    assert list(devices) == [MAC]
    assert devices[MAC].mac == MAC
    assert manager.get_device_by_mac(MAC.lower()) is devices[MAC]


async def test_disconnect_with_another_spelling_leaves_nothing(manager) -> None:
    await connect(manager, MAC.lower())

    assert await manager.disconnect(MAC)

    assert manager.get_connected_devices() == {}
    assert manager.fake_device.disconnects == 1
    assert manager._slots.occupant(HCI0) is None


async def test_disconnect_all_disconnects_each_device_once(manager) -> None:
    await connect(manager, MAC.lower())
    await connect(manager, MAC)

    assert await manager.disconnect()

    assert manager.get_connected_devices() == {}
    assert manager.fake_device.disconnects == 1


async def test_unpair_with_another_spelling_forgets_the_device(
    manager, monkeypatch
) -> None:
    await connect(manager, MAC)
    removed: list[str] = []

    class FakeAdapter:
        async def call_remove_device(self, path) -> None:
            removed.append(path)

    async def device_path(mac):
        return HCI0 + "/dev_" + mac.replace(":", "_")

    async def get_adapter(path):
        return FakeAdapter()

    monkeypatch.setattr(manager._bluez, "find_device_path", device_path)
    monkeypatch.setattr(manager._bluez, "adapter", get_adapter)
    await manager._pairing._async_unpair_device(MAC.lower(), HCI0)

    assert removed == [HCI0 + "/dev_" + MAC.replace(":", "_")]
    assert manager.get_connected_devices() == {}
    assert manager._slots.occupant(HCI0) is None
