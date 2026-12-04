"""Devices are found by name with one rule, and cached names expire.

The rule: the device whose name is the one asked for, ignoring case, or
else the one device whose name contains it. Two devices with the same name
(Skellys keep their default name) make the name ambiguous.
"""

import asyncio

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import classic_scanner
from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
    DeviceInfo,
)
from custom_components.skelly_ultra.skelly_ultra_srv.classic_scanner import (
    ClassicScanner,
)
from custom_components.skelly_ultra.skelly_ultra_srv.name_match import match_name

MAC = "1E:59:33:E7:93:88"
OTHER = "1E:59:33:E7:93:99"
THIRD = "1E:59:33:E7:93:AA"


def names(*pairs: tuple[str | None, str]) -> list[tuple[str | None, str]]:
    return list(pairs)


@pytest.mark.parametrize(
    ("wanted", "candidates", "expected"),
    [
        # Exact, ignoring case
        ("animated skelly", names(("Animated Skelly", MAC)), [MAC]),
        # An exact name wins over names that only contain it
        (
            "Skelly",
            names(("Skelly", MAC), ("Skelly Live", OTHER), ("Big Skelly", THIRD)),
            [MAC],
        ),
        # Exact for several: ambiguous, so all of them
        (
            "Animated Skelly",
            names(("Animated Skelly", MAC), ("Animated Skelly", OTHER)),
            [MAC, OTHER],
        ),
        # Contained in exactly one
        ("lily", names(("Lethal Lily", MAC), ("Skelly", OTHER)), [MAC]),
        # Contained in several: no match
        ("Skelly", names(("Ultra Skelly", MAC), ("Animated Skelly", OTHER)), []),
        ("Santa", names(("Skelly", MAC)), []),
        # No name or an empty one never matches
        ("", names(("Skelly", MAC)), []),
        ("Skelly", names((None, MAC), ("", OTHER)), []),
    ],
)
def test_match_name(wanted, candidates, expected) -> None:
    assert match_name(wanted, candidates) == expected


def test_connected_devices_by_name() -> None:
    manager = BluetoothManager(allow_scanner=False)

    def connect(mac: str, name: str) -> DeviceInfo:
        device = DeviceInfo(name=name, mac=mac, adapter_path=None, pipewire_node=None)
        manager._connected_devices[mac] = device
        return device

    skelly = connect(MAC, "Animated Skelly")
    assert manager.get_device_by_name("animated skelly") is skelly
    assert manager.get_device_by_name("Animated") is skelly
    assert manager.get_devices_by_name("Animated") == [skelly]

    twin = connect(OTHER, "Animated Skelly")
    assert manager.get_devices_by_name("Animated Skelly") == [skelly, twin]
    assert manager.get_device_by_name("Animated Skelly") is None

    # Before, a name contained in another one matched whichever came first
    lily = connect(THIRD, "Lethal Lily Skelly")
    assert manager.get_device_by_name("Lethal Lily Skelly") is lily
    assert manager.get_device_by_name("Skelly") is None


class FakeClient:
    """Discovery that finds whatever devices holds."""

    def __init__(self) -> None:
        self.devices: dict[str, str | None] = {}
        self.scans = 0

    async def refresh_adapters(self) -> list[str]:
        return ["/org/bluez/hci0"]

    async def start_discovery(self, adapter_paths: list[str]) -> list[str]:
        self.scans += 1
        return adapter_paths

    async def stop_discovery(self, adapter_paths: list[str]) -> None:
        return None

    async def discovered_devices(self) -> dict[str, str | None]:
        return dict(self.devices)


async def no_cycle() -> None:
    return None


@pytest.fixture
def scanner(monkeypatch) -> ClassicScanner:
    monkeypatch.setattr(classic_scanner, "NAME_LOOKUP_SCAN_DURATION", 0)
    return ClassicScanner(FakeClient(), no_cycle, allowed=False)  # type: ignore[arg-type]


async def test_a_name_is_found_by_discovering(scanner) -> None:
    scanner._client.devices = {MAC: "Animated Skelly", OTHER: None}
    assert await scanner.mac_by_name("animated skelly") == MAC
    assert scanner._client.scans == 1
    # Cached now
    assert await scanner.mac_by_name("Animated Skelly") == MAC
    assert scanner._client.scans == 1


async def test_two_devices_with_one_name_are_both_cached(scanner) -> None:
    # Keyed by name, the second one used to replace the first
    scanner._client.devices = {MAC: "Animated Skelly", OTHER: "Animated Skelly"}
    with pytest.raises(RuntimeError) as err:
        await scanner.mac_by_name("Animated Skelly")
    assert str(err.value) == (
        f"Several devices are named Animated Skelly: {MAC}, {OTHER}; use the MAC"
    )


async def test_cached_names_expire(scanner, monkeypatch) -> None:
    scanner._client.devices = {MAC: "Animated Skelly"}
    assert await scanner.mac_by_name("Animated Skelly") == MAC

    # The device was renamed, then another one took the old name
    scanner._client.devices = {MAC: "Front Yard", OTHER: "Animated Skelly"}
    assert await scanner.mac_by_name("Animated Skelly") == MAC  # Still cached

    loop = asyncio.get_running_loop()
    now = loop.time()
    monkeypatch.setattr(
        loop, "time", lambda: now + classic_scanner.NAME_CACHE_TIMEOUT + 1
    )
    assert await scanner.mac_by_name("Animated Skelly") == OTHER
    assert scanner._client.scans == 2
    assert scanner._names[MAC][0] == "Front Yard"


async def test_cached_names_do_not_expire_while_scanning_is_paused(
    scanner, monkeypatch
) -> None:
    # Nothing refreshes them during playback, and a lookup would discover
    scanner._client.devices = {MAC: "Animated Skelly"}
    assert await scanner.mac_by_name("Animated Skelly") == MAC
    await scanner.pause()

    loop = asyncio.get_running_loop()
    now = loop.time()
    monkeypatch.setattr(
        loop, "time", lambda: now + classic_scanner.NAME_CACHE_TIMEOUT + 1
    )
    assert await scanner.mac_by_name("Animated Skelly") == MAC
    assert scanner._client.scans == 1

    await scanner.resume()
    scanner._client.devices = {}
    with pytest.raises(RuntimeError, match="Could not find device"):
        await scanner.mac_by_name("Animated Skelly")
    assert scanner._client.scans == 2


async def test_an_unknown_name_is_an_error(scanner) -> None:
    scanner._client.devices = {MAC: "Animated Skelly"}
    with pytest.raises(RuntimeError, match="Could not find device with name: Santa"):
        await scanner.mac_by_name("Santa")
