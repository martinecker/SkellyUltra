"""Pairings, connects and disconnects of classic devices and their locks.

They read and update the adapter bookkeeping across awaits. A device gets
one at a time, an adapter one pairing or connect at a time, and pairings
run one at a time as they share one agent path. Connects of devices on
different adapters run side by side.
"""

import asyncio

import pytest

from custom_components.skelly_ultra.skelly_ultra_srv import bluetooth_manager
from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
)

MAC_A = "1E:59:33:E7:93:AA"  # paired on hci0
MAC_B = "1E:59:33:E7:93:BB"  # paired on hci1
MAC_C = "1E:59:33:E7:93:CC"  # paired where a test says
MAC_D = "1E:59:33:E7:93:DD"  # not paired anywhere
HCI0 = "/org/bluez/hci0"
HCI1 = "/org/bluez/hci1"


@pytest.fixture
def manager(monkeypatch):
    """A manager whose BlueZ steps only record when they start and end."""
    manager = BluetoothManager(allow_scanner=False)
    manager._adapter_paths = [HCI0, HCI1]
    manager._remember_device_adapter(MAC_A, HCI0)
    manager._remember_device_adapter(MAC_B, HCI1)
    events: list[str] = []
    manager.events = events  # type: ignore[attr-defined]

    async def step(name: str, *details: str) -> None:
        label = " ".join((name, *details))
        events.append(f"start {label}")
        await asyncio.sleep(0.02)
        events.append(f"end {label}")

    async def nothing(*args, **kwargs) -> None:
        return None

    async def not_connected(*args) -> bool:
        return False

    async def paired_interfaces(normalized_mac: str):
        adapters = [
            adapter
            for adapter in manager._known_device_adapters(normalized_mac)
            if not manager._adapter_connections.get(adapter)
        ]
        return adapters, {adapter: (None, None) for adapter in adapters}

    async def connect_on_adapter(normalized_mac, mac, pin, adapter_path, *args):
        await step("connect", normalized_mac, adapter_path)
        manager._adapter_connections[adapter_path] = normalized_mac
        return True

    async def pair_without_root(normalized_mac, pin, adapter_path, *args):
        await step("pair", normalized_mac, adapter_path)
        manager._remember_device_adapter(normalized_mac, adapter_path)
        return True

    async def disconnect(mac: str) -> bool:
        await step("disconnect", mac)
        manager._free_adapters_of(mac)
        return True

    async def remove_bond(mac: str, adapter_path: str) -> None:
        await step("remove_bond", mac, adapter_path)

    monkeypatch.setattr(bluetooth_manager.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(manager, "_async_refresh_adapters", nothing)
    monkeypatch.setattr(manager, "_async_ensure_adapter_powered", nothing)
    monkeypatch.setattr(manager, "_async_get_device_adapter_path", nothing)
    monkeypatch.setattr(manager, "_async_unpair_device", nothing)
    monkeypatch.setattr(manager, "_async_confirm_existing_connection", not_connected)
    monkeypatch.setattr(
        manager, "_async_get_paired_adapter_interfaces", paired_interfaces
    )
    monkeypatch.setattr(manager, "_async_connect_on_adapter", connect_on_adapter)
    monkeypatch.setattr(manager, "_async_pair_without_root", pair_without_root)
    monkeypatch.setattr(manager, "_async_disconnect", disconnect)
    monkeypatch.setattr(manager, "remove_bond", remove_bond)
    return manager


def in_turn(events: list[str]) -> bool:
    """Every step ends before the next one starts."""
    return all(
        start.startswith("start ") and end == "end " + start.removeprefix("start ")
        for start, end in zip(events[::2], events[1::2], strict=True)
    )


async def test_connects_on_different_adapters_run_side_by_side(manager) -> None:
    results = await asyncio.gather(
        manager.connect_by_mac(MAC_A, "1234"),
        manager.connect_by_mac(MAC_B, "1234"),
    )

    assert results == [True, True]
    assert manager.events[:2] == [
        f"start connect {MAC_A} {HCI0}",
        f"start connect {MAC_B} {HCI1}",
    ]


async def test_connects_on_one_adapter_run_in_turn(manager) -> None:
    manager._remember_device_adapter(MAC_C, HCI0)
    manager._remember_device_adapter(MAC_C, HCI1)
    await asyncio.gather(
        manager.connect_by_mac(MAC_A, "1234"),
        manager.connect_by_mac(MAC_C, "1234", preferred_adapter=HCI0),
    )

    # The second one waited for hci0, then took hci1 as hci0 was taken
    assert manager.events == [
        f"start connect {MAC_A} {HCI0}",
        f"end connect {MAC_A} {HCI0}",
        f"start connect {MAC_C} {HCI1}",
        f"end connect {MAC_C} {HCI1}",
    ]


async def test_one_device_gets_one_step_at_a_time(manager) -> None:
    await asyncio.gather(
        manager.pair_and_trust_by_mac(MAC_A, "1234"),
        manager.connect_by_mac(MAC_A, "1234"),
        manager.disconnect(MAC_A),
    )

    assert in_turn(manager.events)
    assert len(manager.events) == 6


async def test_pairings_run_in_turn_even_on_different_adapters(manager) -> None:
    await asyncio.gather(
        manager.pair_and_trust_by_mac(MAC_A, "1234"),
        manager.pair_and_trust_by_mac(MAC_B, "1234"),
    )

    assert manager.events == [
        f"start pair {MAC_A} {HCI0}",
        f"end pair {MAC_A} {HCI0}",
        f"start pair {MAC_B} {HCI1}",
        f"end pair {MAC_B} {HCI1}",
    ]


async def test_a_pairing_holds_up_only_connects_on_its_adapter(manager) -> None:
    manager._remember_device_adapter(MAC_C, HCI0)
    await asyncio.gather(
        manager.pair_and_trust_by_mac(MAC_A, "1234"),
        manager.connect_by_mac(MAC_B, "1234"),
        manager.connect_by_mac(MAC_C, "1234"),
    )

    assert manager.events[:2] == [
        f"start pair {MAC_A} {HCI0}",
        f"start connect {MAC_B} {HCI1}",
    ]
    # MAC_C waited for hci0; the pairing left it idle there
    assert manager.events.index(f"start connect {MAC_C} {HCI0}") > manager.events.index(
        f"end pair {MAC_A} {HCI0}"
    )


async def test_a_pairing_chooses_again_if_a_connect_took_its_adapter(
    manager,
) -> None:
    manager._remember_device_adapter(MAC_C, HCI0)
    manager._forget_device_adapter(MAC_B, HCI1)
    connect = asyncio.create_task(manager.connect_by_mac(MAC_C, "1234"))
    await asyncio.sleep(0)
    # hci0 is idle when chosen, but MAC_C's connect is on it
    await manager.pair_and_trust_by_mac(MAC_D, "1234", preferred_adapter=HCI0)
    await connect

    assert manager.events == [
        f"start connect {MAC_C} {HCI0}",
        f"end connect {MAC_C} {HCI0}",
        f"start pair {MAC_D} {HCI1}",
        f"end pair {MAC_D} {HCI1}",
    ]
    # The pairing ended up elsewhere, so MAC_C keeps its reservation
    assert manager._known_device_adapters(MAC_C) == [HCI0]


async def test_a_connect_waits_for_the_whole_stale_bond_repair(manager) -> None:
    repair = asyncio.create_task(manager.repair_stale_bond(MAC_A, HCI0, "1234"))
    await asyncio.sleep(0)
    await manager.connect_by_mac(MAC_A, "1234")
    await repair

    assert manager.events == [
        f"start remove_bond {MAC_A} {HCI0}",
        f"end remove_bond {MAC_A} {HCI0}",
        f"start pair {MAC_A} {HCI0}",
        f"end pair {MAC_A} {HCI0}",
        f"start connect {MAC_A} {HCI0}",
        f"end connect {MAC_A} {HCI0}",
    ]


async def test_a_connect_chooses_again_if_a_pairing_took_its_adapter(
    manager,
) -> None:
    manager._forget_device_adapter(MAC_A, HCI0)
    manager._remember_device_adapter(MAC_C, HCI0)
    manager._remember_device_adapter(MAC_C, HCI1)
    # MAC_D pairs where its BLE link is, taking idle MAC_C's hci0
    pairing = asyncio.create_task(
        manager.pair_and_trust_by_mac(MAC_D, "1234", preferred_adapter=HCI0)
    )
    await asyncio.sleep(0)
    await manager.connect_by_mac(MAC_C, "1234", preferred_adapter=HCI0)
    await pairing

    assert manager.events == [
        f"start pair {MAC_D} {HCI0}",
        f"end pair {MAC_D} {HCI0}",
        f"start connect {MAC_C} {HCI1}",
        f"end connect {MAC_C} {HCI1}",
    ]
    assert manager._known_device_adapters(MAC_C) == [HCI1]


async def test_a_connect_gives_up_if_its_adapter_stays_taken(
    manager, monkeypatch
) -> None:
    manager._adapter_connections[HCI0] = MAC_C

    async def stale_candidates(normalized_mac: str):
        # As if hci0 were taken each time right after the list was made
        return [HCI0], {HCI0: (None, None)}

    monkeypatch.setattr(
        manager, "_async_get_paired_adapter_interfaces", stale_candidates
    )
    with pytest.raises(RuntimeError, match="kept changing"):
        await manager.connect_by_mac(MAC_A, "1234")
    assert manager.events == []


async def test_pairing_on_a_busy_adapter_names_what_is_connected(manager) -> None:
    manager._adapter_connections[HCI1] = MAC_B
    manager._connected_devices[MAC_B] = bluetooth_manager.DeviceInfo(
        "Skelly Santa(Live)", MAC_B, HCI1, None
    )

    with pytest.raises(RuntimeError) as err:
        await manager.pair_and_trust_by_mac(MAC_C, "1234", adapter_path=HCI1)

    assert str(err.value) == (
        f"hci1 ({HCI1}) is connected to Skelly Santa(Live) ({MAC_B}). "
        "Disconnect it before pairing another speaker there."
    )
    assert manager.events == []
