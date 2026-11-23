"""Classic discovery on every adapter, ending as soon as it has found the device."""

import asyncio

import pytest
from dbus_next.errors import DBusError

from custom_components.skelly_ultra.skelly_ultra_srv import (
    bluetooth_manager,
    bluez_discovery,
)
from custom_components.skelly_ultra.skelly_ultra_srv.bluetooth_manager import (
    BluetoothManager,
)

MAC = "1E:59:33:E7:93:88"
HCI0 = "/org/bluez/hci0"
HCI1 = "/org/bluez/hci1"
DEVICE_PATH = f"{HCI1}/dev_1E_59_33_E7_93_88"
IN_PROGRESS = "org.bluez.Error.InProgress"


class FakeAdapter:
    """Adapter1 that records discovery calls in a shared list."""

    def __init__(self, path: str, events: list[str], start_error: str = "") -> None:
        self.path = path
        self.events = events
        self.start_error = start_error

    async def call_start_discovery(self) -> None:
        if self.start_error:
            raise DBusError(self.start_error, "Operation already in progress")
        self.events.append(f"start {self.path}")

    async def call_stop_discovery(self) -> None:
        self.events.append(f"stop {self.path}")


def make_manager(events: list[str], start_errors: dict[str, str] | None = None):
    manager = BluetoothManager(allow_scanner=False)
    adapters = {
        path: FakeAdapter(path, events, (start_errors or {}).get(path, ""))
        for path in (HCI0, HCI1)
    }

    async def adapter_paths() -> list[str]:
        return [HCI0, HCI1]

    async def get_adapter(adapter_path: str | None = None):
        return adapters[adapter_path], None

    async def nothing(*args) -> None:
        return None

    manager._async_get_adapter_paths = adapter_paths
    manager._async_refresh_adapters = adapter_paths
    manager._async_ensure_adapter_powered = nothing
    manager._async_get_adapter = get_adapter
    return manager, adapters


async def test_discovering_a_device_uses_every_adapter_at_once() -> None:
    events: list[str] = []
    manager, _ = make_manager(events)
    checks = 0

    async def known(mac: str) -> bool:
        nonlocal checks
        checks += 1
        events.append("check")
        # Only the second adapter would find it
        return checks == 3

    manager._async_device_known = known
    loop = asyncio.get_running_loop()
    began = loop.time()
    await manager._async_discover_device(MAC, timeout=8.0)

    assert loop.time() - began < 2.0
    assert events == [
        f"start {HCI0}",
        f"start {HCI1}",
        "check",
        "check",
        "check",
        f"stop {HCI0}",
        f"stop {HCI1}",
    ]


async def test_discovering_a_device_gives_up_after_its_timeout() -> None:
    events: list[str] = []
    manager, _ = make_manager(events)

    async def known(mac: str) -> bool:
        return False

    manager._async_device_known = known
    with pytest.raises(RuntimeError, match="not discovered within"):
        await manager._async_discover_device(MAC, timeout=0.2)
    assert events == [f"start {HCI0}", f"start {HCI1}", f"stop {HCI0}", f"stop {HCI1}"]


async def test_cache_scan_discovers_on_all_adapters_at_once() -> None:
    events: list[str] = []
    manager, _ = make_manager(events)

    async def collect() -> dict[str, str | None]:
        events.append("collect")
        return {MAC: "Animated Skelly", "11:22:33:44:55:66": None}

    manager._async_collect_discovered_devices = collect
    await manager._scan_and_update_cache(scan_duration=0.01)

    assert events == [
        f"start {HCI0}",
        f"start {HCI1}",
        "collect",
        f"stop {HCI0}",
        f"stop {HCI1}",
    ]
    assert manager._device_cache == {"Animated Skelly": MAC}


async def test_discovery_already_running_here_is_left_running() -> None:
    events: list[str] = []
    manager, _ = make_manager(events, {HCI0: IN_PROGRESS})

    started = await manager._async_start_discovery([HCI0, HCI1])
    await manager._async_stop_discovery(started)

    assert started == [HCI1]
    assert events == [f"start {HCI1}", f"stop {HCI1}"]


async def test_an_adapter_that_refuses_to_discover_is_skipped() -> None:
    events: list[str] = []
    manager, _ = make_manager(events, {HCI0: "org.bluez.Error.NotReady"})

    started = await manager._async_start_discovery([HCI0, HCI1])
    assert started == [HCI1]
    assert events == [f"start {HCI1}"]


async def test_an_adapter_that_does_not_answer_is_skipped() -> None:
    events: list[str] = []
    manager, adapters = make_manager(events)

    async def no_answer() -> None:
        # What run_discovery_call raises when BlueZ doesn't answer in time
        raise bluez_discovery.DiscoveryTimeoutError("no answer")

    adapters[HCI0].call_start_discovery = no_answer
    started = await manager._async_start_discovery([HCI0, HCI1])
    assert started == [HCI1]


async def test_discovery_fails_when_every_adapter_refuses() -> None:
    events: list[str] = []
    errors = {HCI0: "org.bluez.Error.NotReady", HCI1: "org.bluez.Error.NotReady"}
    manager, _ = make_manager(events, errors)

    with pytest.raises(DBusError):
        await manager._async_start_discovery([HCI0, HCI1])
    assert events == []


async def test_a_start_that_ends_after_its_caller_gave_up_is_stopped() -> None:
    events: list[str] = []
    manager, adapters = make_manager(events)
    answer = asyncio.Event()
    plain_start = adapters[HCI0].call_start_discovery

    async def slow_start() -> None:
        await answer.wait()
        await plain_start()

    adapters[HCI0].call_start_discovery = slow_start
    caller = asyncio.create_task(manager._async_start_discovery([HCI0]))
    await asyncio.sleep(0.01)
    caller.cancel()
    with pytest.raises(asyncio.CancelledError):
        await caller
    answer.set()
    for _ in range(20):
        await asyncio.sleep(0.01)

    assert events == [f"start {HCI0}", f"stop {HCI0}"]


def pairing_manager(
    monkeypatch, objects_seen: list[dict | None], discovery_time: float = 1.0
):
    """A manager whose pairing bus returns objects_seen, one per look."""
    monkeypatch.setattr(bluetooth_manager, "PAIRING_DISCOVERY_TIME", discovery_time)
    manager = BluetoothManager(allow_scanner=False)
    looks = iter(objects_seen)
    last: list[dict | None] = [None]

    async def bus_objects(bus):
        last[0] = next(looks, last[0])
        return last[0]

    manager._async_pairing_bus_objects = bus_objects
    return manager


def device(**props) -> dict:
    return {DEVICE_PATH: {"org.bluez.Device1": props}}


async def discover(manager, events: list[str]) -> None:
    await manager._async_discover_device_on_adapter(
        None, FakeAdapter(HCI1, events), HCI1, "hci1", DEVICE_PATH, MAC
    )


async def test_pairing_skips_discovery_when_already_paired(monkeypatch) -> None:
    events: list[str] = []
    manager = pairing_manager(monkeypatch, [device(Paired=True)])
    await discover(manager, events)
    assert events == []


async def test_pairing_discovery_ends_when_the_device_shows_up(monkeypatch) -> None:
    events: list[str] = []
    manager = pairing_manager(
        monkeypatch,
        [{}, device(Paired=False), device(Paired=False, RSSI=-60)],
        discovery_time=4.0,
    )
    loop = asyncio.get_running_loop()
    began = loop.time()
    await discover(manager, events)

    # Seen at the second look, 0.5 s apart
    assert loop.time() - began < 2.0
    assert events == [f"start {HCI1}", f"stop {HCI1}"]


async def test_pairing_tries_a_known_device_it_did_not_see(monkeypatch) -> None:
    events: list[str] = []
    manager = pairing_manager(monkeypatch, [device(Paired=False)])
    await discover(manager, events)
    assert events == [f"start {HCI1}", f"stop {HCI1}"]


async def test_pairing_fails_when_the_device_never_shows_up(monkeypatch) -> None:
    events: list[str] = []
    manager = pairing_manager(monkeypatch, [{}])
    with pytest.raises(RuntimeError, match="was not discovered on hci1"):
        await discover(manager, events)
    assert events == [f"start {HCI1}", f"stop {HCI1}"]
