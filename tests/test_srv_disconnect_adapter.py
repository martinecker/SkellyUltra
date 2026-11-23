"""A classic disconnect goes to the adapter the device is connected on.

BlueZ keeps a device object on every adapter that has seen the device, and
Disconnect() on an adapter that has no link to it does nothing.
"""

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
)

MAC = "1E:59:33:E7:93:AA"
HCI0 = "/org/bluez/hci0"
HCI1 = "/org/bluez/hci1"


class FakeDevice:
    def __init__(self, adapter_path: str, disconnects: list[str]) -> None:
        self.adapter_path = adapter_path
        self.disconnects = disconnects

    async def call_disconnect(self) -> None:
        self.disconnects.append(self.adapter_path)


@pytest.fixture
def manager(monkeypatch) -> BluetoothManager:
    manager = BluetoothManager(allow_scanner=False)
    manager.disconnects = []  # type: ignore[attr-defined]

    async def device_property(props, name):
        return "Skelly"

    async def device_interfaces(mac, *, adapter_path=None, **kwargs):
        # Without an adapter, BlueZ's first object for the MAC: hci0's
        return FakeDevice(adapter_path or HCI0, manager.disconnects), None

    monkeypatch.setattr(manager, "_async_device_property", device_property)
    monkeypatch.setattr(manager, "_async_get_device_interfaces", device_interfaces)
    return manager


async def test_disconnect_goes_to_the_connected_adapter(manager) -> None:
    # Known on both adapters (hci0 first), connected on hci1
    manager._remember_device_adapter(MAC, HCI0)
    await manager._async_record_connection(MAC, MAC, HCI1, None)
    assert manager._known_device_adapters(MAC)[0] == HCI0

    assert await manager.disconnect(MAC)

    assert manager.disconnects == [HCI1]
    assert manager._adapter_connections[HCI1] is None
    assert manager.get_connected_devices() == {}


async def test_an_unknown_device_frees_its_adapter(manager, monkeypatch) -> None:
    manager._remember_device_adapter(MAC, HCI0)
    await manager._async_record_connection(MAC, MAC, HCI1, None)

    async def unknown(mac, **kwargs):
        raise RuntimeError("unknown to BlueZ")

    monkeypatch.setattr(manager, "_async_get_device_interfaces", unknown)

    assert await manager.disconnect(MAC)

    assert manager._adapter_connections[HCI1] is None
    assert manager.get_connected_devices() == {}


async def test_a_forgotten_device_frees_its_adapter(manager) -> None:
    # Recorded on hci1 but no longer in the connected list
    manager._remember_device_adapter(MAC, HCI0)
    manager._adapter_connections[HCI1] = MAC

    assert await manager.disconnect(MAC)

    assert manager._adapter_connections[HCI1] is None
    assert manager.disconnects == []
