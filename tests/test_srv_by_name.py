"""Connecting and pairing by name: look up the MAC, then the same as by MAC."""

import pytest
from dbus_fast.errors import DBusError

from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
)

MAC = "1E:59:33:E7:93:88"
HCI1 = "/org/bluez/hci1"


@pytest.fixture
def manager(monkeypatch) -> BluetoothManager:
    manager = BluetoothManager(allow_scanner=False)
    manager.calls = []  # type: ignore[attr-defined]

    async def mac_by_name(name: str) -> str:
        if name == "broken":
            raise DBusError("org.bluez.Error.Failed", "no")
        return MAC

    async def connect_by_mac(mac, pin, **kwargs) -> bool:
        manager.calls.append(("connect", mac, pin, kwargs))
        return pin == "1234"

    async def pair_and_trust_by_mac(mac, pin, timeout, **kwargs) -> bool:
        manager.calls.append(("pair", mac, pin, timeout, kwargs))
        return True

    monkeypatch.setattr(manager._scanner, "mac_by_name", mac_by_name)
    monkeypatch.setattr(manager, "connect_by_mac", connect_by_mac)
    monkeypatch.setattr(manager, "pair_and_trust_by_mac", pair_and_trust_by_mac)
    return manager


async def test_connect_by_name(manager) -> None:
    assert await manager.connect_by_name("Skelly", "1234", preferred_adapter=HCI1) == (
        True,
        MAC,
    )
    assert await manager.connect_by_name("Skelly", "0000") == (False, None)
    assert manager.calls == [
        ("connect", MAC, "1234", {"preferred_adapter": HCI1}),
        ("connect", MAC, "0000", {"preferred_adapter": None}),
    ]


async def test_pair_by_name(manager) -> None:
    assert await manager.pair_and_trust_by_name(
        "Skelly", "1234", 45.0, adapter_path=HCI1
    ) == (True, MAC)
    assert manager.calls == [
        ("pair", MAC, "1234", 45.0, {"adapter_path": HCI1, "preferred_adapter": None})
    ]


@pytest.mark.parametrize(
    ("call", "message"),
    [
        (lambda m: m.connect_by_name("broken", "1234"), "Failed to connect by name"),
        (
            lambda m: m.pair_and_trust_by_name("broken", "1234"),
            "Failed to pair by name",
        ),
    ],
)
async def test_dbus_errors_become_runtime_errors(manager, call, message) -> None:
    with pytest.raises(RuntimeError, match=message):
        await call(manager)
