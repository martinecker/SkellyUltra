"""The classic manager's connection to BlueZ: adapters, devices and discovery."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import Any

from dbus_fast import BusType
from dbus_fast.aio import MessageBus
from dbus_fast.errors import DBusError

from . import bluez
from .adapter_slots import AdapterSlots
from .bluez_discovery import DiscoveryTimeoutError, run_discovery_call

_LOGGER = logging.getLogger(__name__)


class BluezClient:
    """BlueZ over one cached system bus, keeping AdapterSlots up to date."""

    def __init__(self, slots: AdapterSlots) -> None:
        """Use slots for the adapters and where devices are paired."""
        self._slots = slots
        self._bus: MessageBus | None = None
        # Adapter path -> event loop time of the last attempt to power it on
        self._power_on_attempts: dict[str, float] = {}
        # Adapter path -> its power-on attempt, shared by concurrent callers
        self._power_on_tasks: dict[str, asyncio.Task[bool]] = {}
        # Adapters whose last power-on failed
        self._power_on_failed: set[str] = set()
        # Adapter path -> its Adapter1 interface
        self._adapter_interfaces: dict[str, Any] = {}
        self._background_tasks: set[asyncio.Task] = set()

    async def bus(self) -> MessageBus:
        """Return the cached D-Bus system bus connection."""
        if self._bus is None:
            try:
                self._bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
                _LOGGER.debug("Connected to D-Bus system bus")
            except (
                DBusError,
                OSError,
            ) as exc:  # pragma: no cover - connection errors are rare
                raise RuntimeError("Failed to connect to D-Bus system bus") from exc
            # Reset cached interfaces when reconnecting
            self._adapter_interfaces.clear()
            self._slots.paths = []
        return self._bus

    async def objects(self) -> bluez.BluezObjects:
        """Return BlueZ's objects, asked over the shared bus."""
        return await bluez.managed_objects(await self.bus())

    async def refresh_adapters(self) -> list[str]:
        """Find the powered adapters, powering on the ones that are off.

        Raises RuntimeError if there is none.
        """
        objects = await self.objects()
        adapter_paths = []
        unpowered = set()
        to_power: list[str] = []
        for path, powered in bluez.adapters(objects).items():
            # An adapter that won't power on (e.g. a dongle whose firmware
            # fails to load) can't connect, so leave it out
            if powered:
                adapter_paths.append(path)
                self._power_on_failed.discard(path)
            elif path in self._power_on_failed:
                unpowered.add(path)
                # Retried in the background, as a failing one can be slow; a
                # later refresh picks it up if it powers on
                self._schedule_power_on(path)
            else:
                to_power.append(path)
        if not adapter_paths:
            # Nothing else to use: worth waiting for the failing ones too
            to_power.extend(sorted(unpowered))
            unpowered.clear()
        for path in to_power:
            # It may just be off, so try while the caller waits
            if await asyncio.shield(self._power_on(path)):
                adapter_paths.append(path)
            else:
                unpowered.add(path)
        adapter_paths.sort()
        for path in unpowered - self._slots.unpowered:
            _LOGGER.warning(
                "Bluetooth adapter %s is not powered, not using it",
                bluez.describe_adapter(path),
            )
        if not adapter_paths:
            self._slots.unpowered = unpowered
            raise RuntimeError(
                "No powered Bluetooth adapters found"
                if unpowered
                else "No Bluetooth adapters found"
            )

        for path in self._slots.update(adapter_paths, unpowered):
            self._adapter_interfaces.pop(path, None)
        return adapter_paths

    def _power_on(self, adapter_path: str) -> asyncio.Task[bool]:
        """Return the adapter's power-on attempt, starting one if none runs."""
        task = self._power_on_tasks.get(adapter_path)
        if task is None or task.done():
            self._power_on_attempts[adapter_path] = asyncio.get_running_loop().time()
            task = asyncio.create_task(self._try_power_on(adapter_path))
            self._power_on_tasks[adapter_path] = task
        return task

    def _schedule_power_on(self, adapter_path: str) -> None:
        """Try to power on an adapter in the background, once a minute at most."""
        last = self._power_on_attempts.get(adapter_path)
        now = asyncio.get_running_loop().time()
        if last is None or now - last >= 60.0:
            self._power_on(adapter_path)

    async def _try_power_on(self, adapter_path: str) -> bool:
        """Power on an adapter; return whether it is on."""
        try:
            await bluez.power_on(await self.bus(), adapter_path)
        except Exception as exc:  # noqa: BLE001 - also runs as a background task
            if adapter_path not in self._power_on_failed:
                _LOGGER.warning(
                    "Could not power on %s, will retry: %s",
                    bluez.describe_adapter(adapter_path),
                    str(exc) or type(exc).__name__,
                )
            self._power_on_failed.add(adapter_path)
            return False
        _LOGGER.info("Powered on %s", bluez.describe_adapter(adapter_path))
        self._power_on_failed.discard(adapter_path)
        return True

    async def adapter_paths(self) -> list[str]:
        """Return the adapters in use, finding them first if none is known."""
        if not self._slots.paths:
            return await self.refresh_adapters()
        return self._slots.paths

    async def adapter(self, adapter_path: str | None = None) -> Any:
        """Return the Adapter1 interface of an adapter (default: the first)."""
        adapter_paths = await self.adapter_paths()
        if adapter_path is None:
            adapter_path = adapter_paths[0]

        if adapter_path not in self._adapter_interfaces:
            bus = await self.bus()
            introspection = await bus.introspect(bluez.SERVICE, adapter_path)
            proxy = bus.get_proxy_object(bluez.SERVICE, adapter_path, introspection)
            self._adapter_interfaces[adapter_path] = bluez.proxy_interface(
                proxy, bluez.ADAPTER_INTERFACE
            )
        return self._adapter_interfaces[adapter_path]

    async def device_objects(self, mac: str) -> list[bluez.DeviceObject]:
        """Return BlueZ's objects for the device, best first.

        BlueZ has one object per adapter that has seen the device, including
        temporary unpaired ones from discovery, so a connected object comes
        first, then paired ones, then the rest, each group in BlueZ's order.
        """
        found = bluez.devices(await self.objects(), mac)
        found.sort(key=lambda device: (not device.connected, not device.paired))
        return found

    async def find_device_path(self, mac: str) -> str | None:
        """Return the BlueZ object path for the MAC, a connected or paired one first.

        Remembers every adapter where the device is paired (or connected),
        not adapters that only saw it in a discovery.
        """
        mac = mac.upper()
        objects = await self.device_objects(mac)
        for device in objects:
            if device.paired or device.connected:
                self._slots.remember(mac, device.adapter_path)
            elif device.adapter_path:
                # The bond there is gone (removed, or the device dropped it);
                # an adapter is only remembered once pairing on it succeeded
                self._slots.forget(mac, device.adapter_path)
        return objects[0].path if objects else None

    async def device_path_on(self, mac: str, adapter_path: str) -> str | None:
        """Return the device's object path on one adapter, if BlueZ has it."""
        expected_path = bluez.device_path(adapter_path, mac)
        objects = await self.objects()
        found = bluez.devices({expected_path: objects.get(expected_path, {})})
        if not found or found[0].address != mac:
            return None
        if found[0].paired or found[0].connected:
            self._slots.remember(mac, adapter_path)
        return expected_path

    async def paired_adapter(self, mac: str) -> str | None:
        """Return the adapter the device is paired (or connected) on, if any.

        Learns the device's adapters from BlueZ when none is known yet. An
        adapter that only saw the device in a discovery doesn't count.
        """
        mac = mac.upper()
        if not self._slots.known(mac):
            await self.find_device_path(mac)
        adapters = self._slots.known(mac)
        return adapters[0] if adapters else None

    async def discovered_devices(self) -> dict[str, str | None]:
        """Return MAC -> name of every device BlueZ knows."""
        objects = await self.objects()
        return {device.address: device.name for device in bluez.devices(objects)}

    async def device_known(self, mac: str) -> bool:
        """Return True if BlueZ currently knows about the device."""
        return (await self.find_device_path(mac)) is not None

    async def discover_device(self, mac: str, timeout: float = 8.0) -> None:
        """Discover on every adapter at once until the device appears."""
        adapter_paths = await self.adapter_paths()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout

        started = await self.start_discovery(adapter_paths)
        try:
            while True:
                if await self.device_known(mac):
                    _LOGGER.debug("Device %s discovered", mac)
                    return
                remaining = deadline - loop.time()
                if remaining <= 0:
                    break
                await asyncio.sleep(min(0.5, remaining))
        finally:
            await self.stop_discovery(started)
        raise RuntimeError(
            f"Device {mac} was not discovered within {timeout} seconds. "
            "Ensure it is in pairing mode and in range."
        )

    async def start_discovery(self, adapter_paths: list[str]) -> list[str]:
        """Start discovery on each adapter.

        Returns the adapters it was started on, for stop_discovery(). An
        adapter that refuses is skipped; raises only if all of them do.
        BlueZ counts discovery per D-Bus client, so this also starts it on
        an adapter that is already discovering for another client (e.g. the
        BLE scanner, which only looks for LE devices), and stopping it later
        leaves the other client's discovery running.
        """
        started: list[str] = []
        running = 0
        last_error: Exception | None = None
        try:
            for adapter_path in adapter_paths:
                try:
                    if await self._start_discovery_on(adapter_path):
                        started.append(adapter_path)
                    running += 1
                except (DBusError, DiscoveryTimeoutError) as exc:
                    # The other adapters can still discover
                    _LOGGER.warning(
                        "Couldn't start discovery on %s: %s",
                        bluez.describe_adapter(adapter_path),
                        exc,
                    )
                    last_error = exc
        except BaseException:
            await self.stop_discovery(started)
            raise
        if not running and last_error is not None:
            raise last_error
        return started

    async def _start_discovery_on(self, adapter_path: str) -> bool:
        """Start discovery on one adapter; False if this client already had."""
        adapter = await self.adapter(adapter_path)
        # run_discovery_call finishes a call whose caller was cancelled
        # meanwhile. Nobody would stop such a discovery, and every later
        # start would get InProgress, so it is stopped in the background.
        state = {"started": False, "caller_gone": False}

        def stop_in_background() -> None:
            stop_task = asyncio.ensure_future(self.stop_discovery([adapter_path]))
            stop_task.add_done_callback(self._background_tasks.discard)
            self._background_tasks.add(stop_task)

        async def start() -> None:
            await adapter.call_start_discovery()
            state["started"] = True
            if state["caller_gone"]:
                stop_in_background()

        try:
            await run_discovery_call(start, run_if_abandoned=False)
        except asyncio.CancelledError:
            state["caller_gone"] = True
            if state["started"]:
                stop_in_background()
            raise
        except DBusError as exc:
            if exc.type != "org.bluez.Error.InProgress":
                raise
            _LOGGER.debug(
                "%s reported discovery already running: %s",
                bluez.describe_adapter(adapter_path),
                exc,
            )
            return False
        return True

    async def stop_discovery(self, adapter_paths: list[str]) -> None:
        """Stop discovery on adapters start_discovery() started it on."""
        for adapter_path in adapter_paths:
            # Best effort: an adapter that went away has stopped anyway
            with contextlib.suppress(DBusError, RuntimeError):
                adapter = await self.adapter(adapter_path)
                await run_discovery_call(adapter.call_stop_discovery)

    async def device_interfaces(
        self,
        mac: str,
        *,
        adapter_path: str | None = None,
        ensure_discovered: bool = False,
        discovery_timeout: float = 8.0,
    ) -> tuple[Any, Any]:
        """Return the Device1 and Properties interfaces of a device.

        On adapter_path if given, else BlueZ's best object for the MAC.
        Raises RuntimeError if BlueZ doesn't know the device (after
        discovering it, with ensure_discovered).
        """
        mac = mac.upper()
        device_path: str | None = None
        if adapter_path:
            device_path = await self.device_path_on(mac, adapter_path)
        if device_path is None:
            device_path = await self.find_device_path(mac)
        bus = await self.bus()
        last_exc: Exception | None = None
        if device_path:
            try:
                introspection = await bus.introspect(bluez.SERVICE, device_path)
            except DBusError as exc:  # pragma: no cover - dbus errors handled
                last_exc = exc
                introspection = None
        else:
            introspection = None

        if introspection is None:
            message = (
                f"Device {mac} is unknown to BlueZ. Pair it first or "
                "trigger discovery before connecting."
            )
            if not ensure_discovered:
                if last_exc is not None:
                    raise RuntimeError(message) from last_exc
                raise RuntimeError(message)
            await self.discover_device(mac, discovery_timeout)
            device_path = await self.find_device_path(mac)
            if device_path is None:
                raise RuntimeError(f"Device {mac} is unknown to BlueZ after discovery.")
            introspection = await bus.introspect(bluez.SERVICE, device_path)

        if (
            adapter_path
            and device_path
            and not device_path.startswith(f"{adapter_path}/")
        ):
            raise RuntimeError(f"Device {mac} is not paired on adapter {adapter_path}")

        proxy = bus.get_proxy_object(bluez.SERVICE, device_path, introspection)
        device = bluez.proxy_interface(proxy, bluez.DEVICE_INTERFACE)
        device_props = bluez.proxy_interface(proxy, bluez.PROPERTIES_INTERFACE)
        return device, device_props
