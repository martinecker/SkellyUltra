"""A device's adapters are learned from the BlueZ objects where it's paired.

BlueZ keeps one device object per adapter that has seen the device. The
classic background scanner's discovery leaves temporary, unpaired ones,
which must not make the server look for the device on that adapter.
"""

import pytest
from dbus_next import Variant

from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
)

MAC = "1E:59:33:E7:93:AA"
HCI0 = "/org/bluez/hci0"
HCI1 = "/org/bluez/hci1"
HCI2 = "/org/bluez/hci2"


def device_path(adapter: str) -> str:
    return f"{adapter}/dev_{MAC.replace(':', '_')}"


def device_object(adapter: str, *, paired: bool, connected: bool = False) -> dict:
    return {
        "org.bluez.Device1": {
            "Address": Variant("s", MAC),
            "Adapter": Variant("o", adapter),
            "Paired": Variant("b", paired),
            "Connected": Variant("b", connected),
        }
    }


class FakeObjectManager:
    def __init__(self, objects: dict) -> None:
        self.objects = objects

    async def call_get_managed_objects(self) -> dict:
        return self.objects


@pytest.fixture
def bluez(monkeypatch):
    """Make the manager see the given BlueZ objects."""
    manager = BluetoothManager(allow_scanner=False)

    def setup(objects: dict) -> BluetoothManager:
        async def object_manager():
            return FakeObjectManager(objects)

        monkeypatch.setattr(manager, "_async_get_object_manager", object_manager)
        return manager

    return setup


async def test_a_paired_object_wins_over_a_discovery_one(bluez) -> None:
    manager = bluez(
        {
            device_path(HCI0): device_object(HCI0, paired=False),
            device_path(HCI1): device_object(HCI1, paired=True),
        }
    )

    assert await manager._async_find_device_path(MAC) == device_path(HCI1)
    assert manager._known_device_adapters(MAC) == [HCI1]


async def test_a_connected_object_comes_first(bluez) -> None:
    manager = bluez(
        {
            device_path(HCI0): device_object(HCI0, paired=True),
            device_path(HCI1): device_object(HCI1, paired=True, connected=True),
            device_path(HCI2): device_object(HCI2, paired=False),
        }
    )

    assert await manager._async_get_device_adapter_path(MAC) == HCI1
    # Every adapter it is paired on, none where it was only discovered
    assert manager._known_device_adapters(MAC) == [HCI1, HCI0]


async def test_an_object_only_from_discovery_is_not_remembered(bluez) -> None:
    manager = bluez({device_path(HCI0): device_object(HCI0, paired=False)})

    assert await manager._async_find_device_path(MAC) == device_path(HCI0)
    assert await manager._async_get_device_adapter_path(MAC) is None
    assert await manager._async_get_device_path_for_adapter(MAC, HCI0)
    assert manager._known_device_adapters(MAC) == []


async def test_connect_finds_the_device_paired_on_hci1(bluez, monkeypatch) -> None:
    # After a restart: BlueZ lists the discovery object on hci0 first
    manager = bluez(
        {
            device_path(HCI0): device_object(HCI0, paired=False),
            device_path(HCI1): device_object(HCI1, paired=True),
        }
    )
    manager._adapter_paths = [HCI0, HCI1]

    async def device_interfaces(mac, *, adapter_path=None, **kwargs):
        path = await manager._async_get_device_path_for_adapter(mac, adapter_path)
        if path is None:
            raise RuntimeError("not on this adapter")
        return path, None

    monkeypatch.setattr(manager, "_async_get_device_interfaces", device_interfaces)

    # What connect_by_mac does before it picks an adapter
    await manager._async_get_device_adapter_path(MAC)
    adapters, interfaces = await manager._async_get_paired_adapter_interfaces(MAC)

    assert adapters == [HCI1]
    assert interfaces[HCI1][0] == device_path(HCI1)


async def test_an_adapter_whose_bond_is_gone_is_forgotten(bluez) -> None:
    # Was paired on both; the bond on hci1 was removed, and a discovery
    # left an unpaired object there
    manager = bluez(
        {
            device_path(HCI0): device_object(HCI0, paired=True),
            device_path(HCI1): device_object(HCI1, paired=False),
        }
    )
    manager._remember_device_adapter(MAC, HCI0)
    manager._remember_device_adapter(MAC, HCI1)

    await manager._async_find_device_path(MAC)

    assert manager._known_device_adapters(MAC) == [HCI0]


async def test_unpair_removes_the_object_on_the_target_adapter(
    bluez, monkeypatch
) -> None:
    # Paired on both, connected on hci1: the best object is hci1's
    manager = bluez(
        {
            device_path(HCI0): device_object(HCI0, paired=True),
            device_path(HCI1): device_object(HCI1, paired=True, connected=True),
        }
    )
    removed: list[tuple[str, str]] = []

    class FakeAdapter:
        def __init__(self, path: str) -> None:
            self.path = path

        async def call_remove_device(self, path: str) -> None:
            removed.append((self.path, path))

    async def get_adapter(path):
        return FakeAdapter(path), None

    monkeypatch.setattr(manager, "_async_get_adapter", get_adapter)

    await manager._async_unpair_device(MAC, HCI0)

    assert removed == [(HCI0, device_path(HCI0))]
    assert manager._known_device_adapters(MAC) == [HCI1]
