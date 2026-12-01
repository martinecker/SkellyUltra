"""Bluetooth classic device manager backed by dbus_next/BlueZ."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
import traceback
from collections.abc import Awaitable, Callable, Coroutine
from pathlib import Path
from typing import Any, NamedTuple, cast

from dbus_next import BusType, Message, MessageType, Variant
from dbus_next.aio import MessageBus
from dbus_next.errors import DBusError, InterfaceNotFoundError
from dbus_next.service import ServiceInterface, method, signal

from . import pair_cli
from .bluez_discovery import DiscoveryTimeoutError, run_discovery_call
from .pipewire_utils import resolve_bluez_output_node

_LOGGER = logging.getLogger(__name__)

# How long a connection may look stale before it is dropped, unless BlueZ
# reports it disconnected. PipeWire can briefly lose the nodes of healthy
# links, e.g. when another Bluetooth adapter is unplugged.
STALE_CONNECTION_GRACE = 15.0
# Stale checks further apart than this (e.g. while the scanner was paused
# for playback) don't count as one stale period
STALE_CHECK_MAX_GAP = 60.0
# How much longer than pair_cli's own limit a sudo pairing may take before
# it is stopped. The HA client's PAIRING_HTTP_MARGIN must cover
# PAIRING_OVERHEAD plus this.
SUDO_PAIRING_MARGIN = 15.0
# Longest discovery before pairing a device that isn't paired yet
PAIRING_DISCOVERY_TIME = 8.0
# D-Bus match rule for the signal BlueZ sends when a device's properties,
# such as Connected, change
_DEVICE_CHANGED_RULE = (
    "type='signal',sender='org.bluez',"
    "interface='org.freedesktop.DBus.Properties',"
    "member='PropertiesChanged',arg0='org.bluez.Device1'"
)
_ADAPTERS_BUSY_ERROR = (
    "All Bluetooth adapters are currently connected to other devices. "
    "Disconnect one before pairing another speaker."
)


class StaleBondError(RuntimeError):
    """The device rejected the link key BlueZ has stored for it.

    The device forgot the pairing (e.g. after a reset) while BlueZ still
    holds the old key, so every connect fails until the bond is removed and
    the device pairs again.
    """

    def __init__(self, mac: str, adapter_path: str) -> None:
        """Remember which bond is stale."""
        super().__init__(
            f"Device {mac} rejected the stored pairing key on {adapter_path} "
            "(it forgot the pairing); remove the bond and pair it again"
        )
        self.mac = mac
        self.adapter_path = adapter_path


class DeviceInfo(NamedTuple):
    """Information about a connected Bluetooth device."""

    name: str | None
    mac: str | None
    adapter_path: str | None
    pipewire_node: str | None


class PairingAgent(ServiceInterface):
    """D-Bus agent for handling Bluetooth pairing with PIN codes.

    This agent implements the org.bluez.Agent1 interface to handle
    pairing requests from BlueZ, allowing automated PIN code entry.
    """

    def __init__(self, pin_code: str) -> None:
        """Initialize the pairing agent.

        Args:
            pin_code: PIN code to use for pairing
        """
        super().__init__("org.bluez.Agent1")
        self.pin_code = pin_code
        _LOGGER.debug("PairingAgent initialized with PIN: %s", pin_code)

    @method()
    def RequestPinCode(self, device: "o") -> "s":
        """Handle PIN code request from BlueZ.

        Args:
            device: D-Bus object path of the device

        Returns:
            PIN code as string
        """
        _LOGGER.info("PIN code requested for device: %s", device)
        _LOGGER.debug("Returning PIN code: %s", self.pin_code)
        return self.pin_code

    @method()
    def DisplayPinCode(self, device: "o", pincode: "s"):
        """Display PIN code (informational).

        Args:
            device: D-Bus object path of the device
            pincode: PIN code to display
        """
        _LOGGER.info("Display PIN code %s for device: %s", pincode, device)

    @method()
    def RequestPasskey(self, device: "o") -> "u":
        """Handle passkey request from BlueZ.

        Args:
            device: D-Bus object path of the device

        Returns:
            Passkey as integer (0-999999)
        """
        _LOGGER.info("Passkey requested for device: %s", device)
        try:
            passkey = int(self.pin_code)
        except ValueError:
            _LOGGER.error("PIN code %s is not a valid integer passkey", self.pin_code)
            raise
        else:
            _LOGGER.debug("Returning passkey: %d", passkey)
            return passkey

    @method()
    def DisplayPasskey(self, device: "o", passkey: "u", entered: "q"):
        """Display passkey (informational).

        Args:
            device: D-Bus object path of the device
            passkey: Passkey to display
            entered: Number of digits entered so far
        """
        _LOGGER.info(
            "Display passkey %06d for device: %s (entered: %d)",
            passkey,
            device,
            entered,
        )

    @method()
    def RequestConfirmation(self, device: "o", passkey: "u"):
        """Handle confirmation request from BlueZ.

        Args:
            device: D-Bus object path of the device
            passkey: Passkey to confirm
        """
        _LOGGER.info(
            "Confirmation requested for device %s with passkey: %06d", device, passkey
        )
        _LOGGER.debug("Auto-confirming passkey")
        # Auto-confirm by not raising an exception

    @method()
    def RequestAuthorization(self, device: "o"):
        """Handle authorization request from BlueZ.

        Args:
            device: D-Bus object path of the device
        """
        _LOGGER.info("Authorization requested for device: %s", device)
        # Auto-authorize by not raising an exception

    @method()
    def AuthorizeService(self, device: "o", uuid: "s"):
        """Handle service authorization request from BlueZ.

        Args:
            device: D-Bus object path of the device
            uuid: Service UUID to authorize
        """
        _LOGGER.info(
            "Service authorization requested for device %s, UUID: %s", device, uuid
        )
        # Auto-authorize by not raising an exception

    @method()
    def Cancel(self):
        """Handle cancellation of pairing."""
        _LOGGER.warning("Pairing cancelled by BlueZ or device")
        _LOGGER.debug("Cancel called from:\n%s", "".join(traceback.format_stack()))

    @method()
    def Release(self):
        """Handle agent release."""
        _LOGGER.info("Agent released")


class BluetoothManager:
    """Manager for Bluetooth classic device connections via dbus_next."""

    def __init__(self, allow_scanner: bool = True) -> None:
        """Initialize the Bluetooth manager.

        Args:
            allow_scanner: Whether to allow background scanner (False for subprocess operations)
        """
        # Upper-case MAC -> DeviceInfo
        self._connected_devices: dict[str, DeviceInfo] = {}
        self._device_cache: dict[str, str] = {}  # Device name -> MAC address
        self._scanner_task: asyncio.Task | None = None
        self._scanner_running = False
        self._scanner_paused = False
        self._scanner_holds = 0  # Pending pauses (playback, BLE connects)
        self._allow_scanner = allow_scanner
        self._bus: MessageBus | None = None
        self._object_manager = None
        self._adapter_paths: list[str] = []
        self._unpowered_adapters: set[str] = set()
        # Adapter path -> event loop time of the last attempt to power it on
        self._power_on_attempts: dict[str, float] = {}
        # Adapter path -> its power-on attempt, shared by concurrent callers
        self._power_on_tasks: dict[str, asyncio.Task[bool]] = {}
        # Adapters whose last power-on failed
        self._power_on_failed: set[str] = set()
        self._adapter_interfaces: dict[str, Any] = {}
        self._adapter_props: dict[str, Any] = {}
        self._adapter_connections: dict[str, str | None] = {}
        self._device_adapter_map: dict[str, list[str]] = {}
        self._adapter_rr_index = 0
        # Pairing, connecting and disconnecting read and update the adapter
        # bookkeeping across awaits. Locks, always taken in this order:
        # - per device (MAC): one pair/connect/disconnect per device
        # - pairing: one pairing at a time, as they share one agent path and
        #   may take another device's adapter reservation
        # - per adapter: one pairing or connect per adapter, so connects to
        #   devices on different adapters run side by side
        self._device_locks: dict[str, asyncio.Lock] = {}
        self._pairing_lock = asyncio.Lock()
        self._adapter_locks: dict[str, asyncio.Lock] = {}
        self._background_tasks: set[asyncio.Task] = set()
        # MAC -> (first, latest) check that found the connection stale
        self._stale_since: dict[str, tuple[float, float]] = {}
        # Awaited with a device's MAC once its tracked link has dropped
        self._on_link_lost: Callable[[str], Awaitable[None]] | None = None
        # Bus the link watch listens on, while it runs
        self._link_watch_bus: MessageBus | None = None
        self._link_lost_tasks: set[asyncio.Task] = set()

    @staticmethod
    def _normalize_mac(mac: str) -> str:
        """Return MAC address in upper-case format."""

        return mac.upper()

    @staticmethod
    def _adapter_label(adapter_path: str) -> str:
        """Human friendly adapter name for logs."""

        return adapter_path.rsplit("/", maxsplit=1)[-1]

    def _remember_device_adapter(
        self, normalized_mac: str, adapter_path: str | None
    ) -> None:
        """Track that a device is paired on the provided adapter."""

        if not adapter_path:
            return
        adapters = self._device_adapter_map.setdefault(normalized_mac, [])
        if adapter_path not in adapters:
            adapters.append(adapter_path)

    def _forget_device_adapter(
        self, normalized_mac: str, adapter_path: str | None = None
    ) -> None:
        """Remove adapter mapping(s) for a device."""

        if adapter_path is None:
            self._device_adapter_map.pop(normalized_mac, None)
            return

        adapters = self._device_adapter_map.get(normalized_mac)
        if not adapters:
            return

        if adapter_path in adapters:
            adapters.remove(adapter_path)

        if not adapters:
            self._device_adapter_map.pop(normalized_mac, None)

    def _known_device_adapters(self, normalized_mac: str) -> list[str]:
        """Return adapters currently cached for the device."""

        return list(self._device_adapter_map.get(normalized_mac, []))

    def _describe_device(self, normalized_mac: str) -> str:
        """Return "Name (MAC)" for a connected device, else just the MAC."""
        info = self._connected_devices.get(normalized_mac)
        if info is not None and info.name:
            return f"{info.name} ({normalized_mac})"
        return normalized_mac

    def _device_lock(self, normalized_mac: str) -> asyncio.Lock:
        """Return the lock for pairing/connecting/disconnecting one device."""
        return self._device_locks.setdefault(normalized_mac, asyncio.Lock())

    def _adapter_slot_lock(self, adapter_path: str) -> asyncio.Lock:
        """Return the lock for pairing/connecting a device on one adapter."""
        return self._adapter_locks.setdefault(adapter_path, asyncio.Lock())

    def _adapters_reserved_for_other_devices(
        self, normalized_mac: str | None = None
    ) -> set[str]:
        """Return adapters assigned to devices other than normalized_mac."""

        excluded: set[str] = set()
        for mapped_mac, adapters in self._device_adapter_map.items():
            if normalized_mac is not None and mapped_mac == normalized_mac:
                continue
            excluded.update(adapters)
        return excluded

    def _adapter_is_available(
        self, adapter_path: str, normalized_mac: str | None = None
    ) -> bool:
        """Return True if adapter is not connected or already assigned to mac."""

        occupant = self._adapter_connections.get(adapter_path)
        return occupant is None or (
            normalized_mac is not None and occupant == normalized_mac
        )

    def _find_available_adapter(self, normalized_mac: str | None = None) -> str | None:
        """Return the next adapter that is not currently connected."""

        if not self._adapter_paths:
            return None

        reserved = self._adapters_reserved_for_other_devices(normalized_mac)
        for offset in range(len(self._adapter_paths)):
            index = (self._adapter_rr_index + offset) % len(self._adapter_paths)
            adapter_path = self._adapter_paths[index]
            if adapter_path in reserved:
                continue
            if self._adapter_is_available(adapter_path, normalized_mac):
                self._adapter_rr_index = (index + 1) % len(self._adapter_paths)
                return adapter_path
        return None

    def _format_adapter(self, adapter_path: str | None) -> str:
        """Return a friendly adapter label with path for logging."""

        if not adapter_path:
            return "unknown adapter"
        return f"{self._adapter_label(adapter_path)} ({adapter_path})"

    async def _async_refresh_adapters(self) -> list[str]:
        """Discover available Bluetooth adapters."""

        obj_manager = await self._async_get_object_manager()
        objects = await obj_manager.call_get_managed_objects()
        adapter_paths = []
        unpowered = set()
        to_power: list[str] = []
        for path, interfaces in objects.items():
            props = interfaces.get("org.bluez.Adapter1")
            if props is None:
                continue
            powered = props.get("Powered")
            # An adapter that won't power on (e.g. a dongle whose firmware
            # fails to load) can't connect, so leave it out
            if powered is not None and self._variant_value(powered):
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
        for path in unpowered - self._unpowered_adapters:
            _LOGGER.warning(
                "Bluetooth adapter %s is not powered, not using it",
                self._format_adapter(path),
            )
        self._unpowered_adapters = unpowered
        if not adapter_paths:
            raise RuntimeError(
                "No powered Bluetooth adapters found"
                if unpowered
                else "No Bluetooth adapters found"
            )

        removed = set(self._adapter_connections) - set(adapter_paths)
        for path in removed:
            self._adapter_connections.pop(path, None)
            self._adapter_interfaces.pop(path, None)
            self._adapter_props.pop(path, None)

        for path in adapter_paths:
            self._adapter_connections.setdefault(path, None)

        self._adapter_paths = adapter_paths
        return adapter_paths

    def _power_on(self, adapter_path: str) -> asyncio.Task[bool]:
        """Return the adapter's power-on attempt, starting one if none runs."""
        task = self._power_on_tasks.get(adapter_path)
        if task is None or task.done():
            self._power_on_attempts[adapter_path] = asyncio.get_running_loop().time()
            task = asyncio.create_task(self._async_try_power_on(adapter_path))
            self._power_on_tasks[adapter_path] = task
        return task

    def _schedule_power_on(self, adapter_path: str) -> None:
        """Try to power on an adapter in the background, once a minute at most."""
        last = self._power_on_attempts.get(adapter_path)
        now = asyncio.get_running_loop().time()
        if last is None or now - last >= 60.0:
            self._power_on(adapter_path)

    async def _async_try_power_on(self, adapter_path: str) -> bool:
        """Set an adapter's Powered property; return whether it is on.

        BlueZ answers once the adapter is on or failed to turn on.
        """
        try:
            bus = await self._async_get_bus()
            introspection = await bus.introspect("org.bluez", adapter_path)
            proxy = bus.get_proxy_object("org.bluez", adapter_path, introspection)
            props = self._proxy_interface(proxy, "org.freedesktop.DBus.Properties")
            try:
                await asyncio.wait_for(
                    props.call_set(
                        "org.bluez.Adapter1", "Powered", Variant("b", True)
                    ),
                    3.0,
                )
            except DBusError as exc:
                if exc.type != "org.bluez.Error.Busy":
                    raise
                # Someone else (e.g. bluetoothd at startup) is powering it on
                async with asyncio.timeout(3.0):
                    while not self._variant_value(
                        await props.call_get("org.bluez.Adapter1", "Powered")
                    ):
                        await asyncio.sleep(0.25)
        except Exception as exc:  # noqa: BLE001 - also runs as a background task
            if adapter_path not in self._power_on_failed:
                _LOGGER.warning(
                    "Could not power on %s, will retry: %s",
                    self._format_adapter(adapter_path),
                    str(exc) or type(exc).__name__,
                )
            self._power_on_failed.add(adapter_path)
            return False
        _LOGGER.info("Powered on %s", self._format_adapter(adapter_path))
        self._power_on_failed.discard(adapter_path)
        return True

    async def _async_get_adapter_paths(self) -> list[str]:
        """Return cached adapter paths, refreshing if necessary."""

        if not self._adapter_paths:
            return await self._async_refresh_adapters()
        return self._adapter_paths

    async def _async_get_adapter(
        self, adapter_path: str | None = None
    ) -> tuple[Any, Any]:
        """Return Adapter1 and Property interfaces for specified adapter."""

        adapter_paths = await self._async_get_adapter_paths()
        if adapter_path is None:
            adapter_path = adapter_paths[0]

        if (
            adapter_path not in self._adapter_interfaces
            or adapter_path not in self._adapter_props
        ):
            bus = await self._async_get_bus()
            introspection = await bus.introspect("org.bluez", adapter_path)
            proxy = bus.get_proxy_object("org.bluez", adapter_path, introspection)
            self._adapter_interfaces[adapter_path] = self._proxy_interface(
                proxy, "org.bluez.Adapter1"
            )
            self._adapter_props[adapter_path] = self._proxy_interface(
                proxy, "org.freedesktop.DBus.Properties"
            )

        return self._adapter_interfaces[adapter_path], self._adapter_props[adapter_path]

    async def _async_device_objects(
        self, normalized_mac: str
    ) -> list[tuple[str, str | None, bool, bool]]:
        """Return BlueZ's objects for the device, best first.

        Each is (path, adapter path, paired, connected). BlueZ has one object
        per adapter that has seen the device, including temporary unpaired
        ones from discovery, so a connected object comes first, then paired
        ones, then the rest, each group in BlueZ's order.
        """
        obj_manager = await self._async_get_object_manager()
        objects = await obj_manager.call_get_managed_objects()
        found: list[tuple[str, str | None, bool, bool]] = []
        for path, interfaces in objects.items():
            device_props = interfaces.get("org.bluez.Device1")
            if not device_props:
                continue
            address = self._variant_value(device_props.get("Address"))
            if not address or address.upper() != normalized_mac:
                continue
            adapter_path = self._variant_value(device_props.get("Adapter"))
            paired = bool(self._variant_value(device_props.get("Paired")))
            connected = bool(self._variant_value(device_props.get("Connected")))
            found.append((path, adapter_path or None, paired, connected))
        found.sort(key=lambda obj: (not obj[3], not obj[2]))
        return found

    async def _async_find_device_path(self, mac: str) -> str | None:
        """Return the BlueZ object path for the MAC, a connected or paired one first.

        Remembers every adapter where the device is paired (or connected),
        not adapters that only saw it in a discovery.
        """
        normalized_mac = self._normalize_mac(mac)
        objects = await self._async_device_objects(normalized_mac)
        for _path, adapter_path, paired, connected in objects:
            if paired or connected:
                self._remember_device_adapter(normalized_mac, adapter_path)
            elif adapter_path:
                # The bond there is gone (removed, or the device dropped it);
                # an adapter is only remembered once pairing on it succeeded
                self._forget_device_adapter(normalized_mac, adapter_path)
        return objects[0][0] if objects else None

    async def _async_get_device_path_for_adapter(
        self, normalized_mac: str, adapter_path: str
    ) -> str | None:
        """Return the device path for a specific adapter if it exists."""

        expected_path = self._device_path_for_adapter(adapter_path, normalized_mac)
        obj_manager = await self._async_get_object_manager()
        objects = await obj_manager.call_get_managed_objects()
        interfaces = objects.get(expected_path)
        if not interfaces:
            return None
        device_props = interfaces.get("org.bluez.Device1")
        if not device_props:
            return None
        address_variant = device_props.get("Address")
        address = self._variant_value(address_variant) if address_variant else None
        if not address or address.upper() != normalized_mac:
            return None
        if self._variant_value(device_props.get("Paired")) or self._variant_value(
            device_props.get("Connected")
        ):
            self._remember_device_adapter(normalized_mac, adapter_path)
        return expected_path

    async def _async_get_device_adapter_path(self, mac: str) -> str | None:
        """Return the adapter the device is paired (or connected) on, if any.

        Learns the device's adapters from BlueZ when none is known yet. An
        adapter that only saw the device in a discovery doesn't count.
        """

        normalized_mac = self._normalize_mac(mac)
        adapters = self._known_device_adapters(normalized_mac)
        if adapters:
            return adapters[0]

        await self._async_find_device_path(normalized_mac)
        adapters = self._known_device_adapters(normalized_mac)
        return adapters[0] if adapters else None

    @staticmethod
    def _device_path_for_adapter(adapter_path: str, mac: str) -> str:
        """Return deterministic device path for adapter and MAC."""

        return f"{adapter_path}/dev_{mac.replace(':', '_')}"

    async def start_background_scanner(self) -> None:
        """Start background Bluetooth scanning to populate device cache."""
        if not self._allow_scanner:
            _LOGGER.debug("Background scanner disabled for this instance")
            return
        self._scanner_running = True
        if self._scanner_task and not self._scanner_task.done():
            return

        self._scanner_task = asyncio.create_task(self._background_scanner())
        self._scanner_task.add_done_callback(self._on_scanner_task_done)
        _LOGGER.info("Started background Bluetooth scanner")

    async def stop_background_scanner(self) -> None:
        """Stop background Bluetooth scanning."""
        task = self._scanner_task
        if task:
            self._scanner_running = False
            task.cancel()
            try:
                # wait() doesn't raise the scanner's own CancelledError, so
                # only a cancellation of the caller (e.g. an abandoned
                # request) ends it early. Checking current_task().cancelling()
                # instead misfired at shutdown: aiohttp runs the app's
                # cleanup in its main task after cancelling that task.
                await asyncio.wait({task})
            finally:
                self._scanner_task = None
            if not task.cancelled() and (exc := task.exception()) is not None:
                _LOGGER.debug("Background Bluetooth scanner had failed: %s", exc)
            _LOGGER.info("Stopped background Bluetooth scanner")

    async def pause_background_scanner(self) -> None:
        """Stop the background scanner until resume_background_scanner().

        Pauses are counted (playback and BLE connects can overlap), so each
        call needs one resume_background_scanner().
        """
        self._scanner_holds += 1
        if self._scanner_task and not self._scanner_task.done():
            _LOGGER.info("Pausing background Bluetooth scanner")
            # Set first, so resume restarts it even if stopping raises
            self._scanner_paused = True
            await self.stop_background_scanner()

    async def resume_background_scanner(self) -> None:
        """Restart the background scanner if pause_background_scanner() stopped it."""
        self._scanner_holds = max(0, self._scanner_holds - 1)
        if self._scanner_holds:
            return
        if self._scanner_paused:
            self._scanner_paused = False
            _LOGGER.info("Resuming background Bluetooth scanner")
            await self.start_background_scanner()

    def set_link_lost_callback(
        self, callback: Callable[[str], Awaitable[None]] | None
    ) -> None:
        """Set what to await with a device's MAC once its link has dropped."""
        self._on_link_lost = callback

    async def start_link_watch(self) -> None:
        """Notice right away when BlueZ reports a tracked device disconnected.

        The stale-connection check only runs with the background scanner,
        which is paused while audio plays: a Skelly that dropped its link
        then still counted as connected (and playing) until the clip ended.
        """
        bus = await self._async_get_bus()
        # The watch lives on the cached bus, which is never replaced today;
        # should it be, the watch has to be set up on the new one
        if self._link_watch_bus is bus:
            return
        reply = await bus.call(
            Message(
                destination="org.freedesktop.DBus",
                path="/org/freedesktop/DBus",
                interface="org.freedesktop.DBus",
                member="AddMatch",
                signature="s",
                body=[_DEVICE_CHANGED_RULE],
            )
        )
        if reply is not None and reply.message_type == MessageType.ERROR:
            raise RuntimeError(
                f"Could not watch Bluetooth links: {reply.error_name} {reply.body}"
            )
        bus.add_message_handler(self._on_bus_message)
        self._link_watch_bus = bus
        _LOGGER.debug("Watching BlueZ for dropped links")

    async def stop_link_watch(self) -> None:
        """Stop watching for dropped links and end the pending handlers."""
        bus, self._link_watch_bus = self._link_watch_bus, None
        if bus is not None:
            bus.remove_message_handler(self._on_bus_message)
            with contextlib.suppress(Exception):
                await bus.call(
                    Message(
                        destination="org.freedesktop.DBus",
                        path="/org/freedesktop/DBus",
                        interface="org.freedesktop.DBus",
                        member="RemoveMatch",
                        signature="s",
                        body=[_DEVICE_CHANGED_RULE],
                    )
                )
        tasks = list(self._link_lost_tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _on_bus_message(self, message: Message) -> None:
        """Hand a tracked device's Connected=false signal to a task.

        Runs for every message on the bus, so it only does cheap checks and
        never claims the message (returns None).
        """
        if (
            message.message_type != MessageType.SIGNAL
            or message.member != "PropertiesChanged"
            or message.interface != "org.freedesktop.DBus.Properties"
            or len(message.body) < 2
            or message.body[0] != "org.bluez.Device1"
        ):
            return
        connected = message.body[1].get("Connected")
        if connected is None or self._variant_value(connected):
            return
        for mac, info in self._connected_devices.items():
            if message.path == self._device_path_for_adapter(info.adapter_path, mac):
                self._start_link_lost_task(
                    self._async_handle_link_lost(mac, info.adapter_path)
                )
                return

    def _start_link_lost_task(self, coro: Coroutine[Any, Any, None]) -> None:
        """Run coro as a task that only stop_link_watch() cancels."""
        task = asyncio.create_task(coro)
        self._link_lost_tasks.add(task)
        task.add_done_callback(self._link_lost_tasks.discard)

    async def _async_drop_stale_link(self, mac: str, info: DeviceInfo) -> None:
        """Disconnect a link the stale check found dead, and tell the owner.

        info is the record the check judged: a connect that got the lock
        first records a new one, and that fresh link is kept.
        """
        async with self._device_lock(mac):
            if self._connected_devices.get(mac) is not info:
                return
            await self._async_disconnect(mac)
            # Under the lock, like a drop the link watch noticed
            if mac not in self._connected_devices:
                await self._notify_link_lost(mac)

    async def _async_handle_link_lost(self, mac: str, adapter_path: str) -> None:
        """Forget a link BlueZ reported disconnected and tell the owner.

        The link is checked again under the device's lock: a connect may
        have brought the device back (or onto another adapter) meanwhile.
        """
        async with self._device_lock(mac):
            info = self._connected_devices.get(mac)
            if info is None or info.adapter_path != adapter_path:
                return
            try:
                _, device_props = await self._async_get_device_interfaces(
                    mac, adapter_path=adapter_path, ensure_discovered=False
                )
                connected = bool(
                    await self._async_device_property(device_props, "Connected")
                )
            except (RuntimeError, DBusError):
                # BlueZ removed the device object, or can't say: gone either way
                connected = False
            if connected:
                return
            _LOGGER.warning(
                "Live link to %s on %s dropped",
                mac,
                self._format_adapter(adapter_path),
            )
            self._connected_devices.pop(mac, None)
            self._stale_since.pop(mac, None)
            self._free_adapters_of(mac)
            # Under the lock, so a reconnect of the device can't start in
            # between and lose its keep-alive to this
            await self._notify_link_lost(mac)

    async def _notify_link_lost(self, mac: str) -> None:
        """Await the link-lost callback, logging its errors."""
        if self._on_link_lost is None:
            return
        try:
            await self._on_link_lost(mac)
        except Exception:
            _LOGGER.exception("Error handling the dropped link of %s", mac)

    def _on_scanner_task_done(self, task: asyncio.Task) -> None:
        """Restart scanner if it unexpectedly stops while allowed to run."""

        if not self._allow_scanner or not self._scanner_running:
            return

        if task.cancelled():
            _LOGGER.debug("Background scanner task cancelled")
            return

        exc = task.exception()
        if exc:
            _LOGGER.warning("Background scanner stopped due to error: %s", exc)

        # Best effort restart
        restart_task = asyncio.create_task(self.start_background_scanner())
        restart_task.add_done_callback(self._background_tasks.discard)
        self._background_tasks.add(restart_task)

    async def _async_get_bus(self) -> MessageBus:
        """Return a cached D-Bus system bus connection."""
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
            self._object_manager = None
            self._adapter_interfaces.clear()
            self._adapter_props.clear()
            self._adapter_paths = []
        return self._bus

    async def _async_get_object_manager(self) -> Any:
        """Return the shared ObjectManager interface."""
        if self._object_manager is None:
            bus = await self._async_get_bus()
            introspection = await bus.introspect("org.bluez", "/")
            proxy = bus.get_proxy_object("org.bluez", "/", introspection)
            self._object_manager = self._proxy_interface(
                proxy, "org.freedesktop.DBus.ObjectManager"
            )
        return self._object_manager

    @staticmethod
    def _variant_value(value: Any) -> Any:
        """Unwrap Variant objects returned by dbus_next."""
        return value.value if hasattr(value, "value") else value

    async def _async_collect_discovered_devices(self) -> dict[str, str | None]:
        """Return mapping of MAC -> device name for all known devices."""
        obj_manager = await self._async_get_object_manager()
        objects = await obj_manager.call_get_managed_objects()
        devices: dict[str, str | None] = {}
        for interfaces in objects.values():
            device_props = interfaces.get("org.bluez.Device1")
            if not device_props:
                continue
            address_variant = device_props.get("Address")
            name_variant = device_props.get("Name")
            address = self._variant_value(address_variant) if address_variant else None
            name = self._variant_value(name_variant) if name_variant else None
            if address:
                devices[address] = name
        return devices

    async def _async_device_known(self, mac: str) -> bool:
        """Return True if BlueZ currently knows about the device."""
        return (await self._async_find_device_path(mac)) is not None

    async def _async_discover_device(self, mac: str, timeout: float = 8.0) -> None:
        """Discover on every adapter at once until the device appears."""
        adapter_paths = await self._async_get_adapter_paths()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout

        started = await self._async_start_discovery(adapter_paths)
        try:
            while True:
                if await self._async_device_known(mac):
                    _LOGGER.debug("Device %s discovered", mac)
                    return
                remaining = deadline - loop.time()
                if remaining <= 0:
                    break
                await asyncio.sleep(min(0.5, remaining))
        finally:
            await self._async_stop_discovery(started)
        raise RuntimeError(
            f"Device {mac} was not discovered within {timeout} seconds. "
            "Ensure it is in pairing mode and in range."
        )

    async def _async_start_discovery(self, adapter_paths: list[str]) -> list[str]:
        """Start discovery on each adapter.

        Returns the adapters it was started on, for _async_stop_discovery().
        An adapter that refuses is skipped; raises only if all of them do.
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
                    if await self._async_start_discovery_on(adapter_path):
                        started.append(adapter_path)
                    running += 1
                except (DBusError, DiscoveryTimeoutError) as exc:
                    # The other adapters can still discover
                    _LOGGER.warning(
                        "Couldn't start discovery on %s: %s",
                        self._format_adapter(adapter_path),
                        exc,
                    )
                    last_error = exc
        except BaseException:
            await self._async_stop_discovery(started)
            raise
        if not running and last_error is not None:
            raise last_error
        return started

    async def _async_start_discovery_on(self, adapter_path: str) -> bool:
        """Start discovery on one adapter; False if this client already had."""
        adapter, _ = await self._async_get_adapter(adapter_path)
        # run_discovery_call finishes a call whose caller was cancelled
        # meanwhile. Nobody would stop such a discovery, and every later
        # start would get InProgress, so it is stopped in the background.
        state = {"started": False, "caller_gone": False}

        def stop_in_background() -> None:
            stop_task = asyncio.ensure_future(
                self._async_stop_discovery([adapter_path])
            )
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
                self._format_adapter(adapter_path),
                exc,
            )
            return False
        return True

    async def _async_stop_discovery(self, adapter_paths: list[str]) -> None:
        """Stop discovery on adapters _async_start_discovery() started it on."""
        for adapter_path in adapter_paths:
            # Best effort: an adapter that went away has stopped anyway
            with contextlib.suppress(DBusError, RuntimeError):
                adapter, _ = await self._async_get_adapter(adapter_path)
                await run_discovery_call(adapter.call_stop_discovery)

    async def _async_get_device_interfaces(
        self,
        mac: str,
        *,
        adapter_path: str | None = None,
        ensure_discovered: bool = False,
        discovery_timeout: float = 8.0,
    ) -> tuple[Any, Any]:
        """Return Device1 and property interfaces for a MAC address."""
        normalized_mac = self._normalize_mac(mac)
        device_path: str | None = None
        if adapter_path:
            device_path = await self._async_get_device_path_for_adapter(
                normalized_mac, adapter_path
            )
        if device_path is None:
            device_path = await self._async_find_device_path(normalized_mac)
        bus = await self._async_get_bus()
        last_exc: Exception | None = None
        if device_path:
            try:
                introspection = await bus.introspect("org.bluez", device_path)
            except DBusError as exc:  # pragma: no cover - dbus errors handled
                last_exc = exc
                introspection = None
        else:
            introspection = None

        if introspection is None:
            message = (
                f"Device {normalized_mac} is unknown to BlueZ. Pair it first or "
                "trigger discovery before connecting."
            )
            if not ensure_discovered:
                if last_exc is not None:
                    raise RuntimeError(message) from last_exc
                raise RuntimeError(message)
            await self._async_discover_device(normalized_mac, discovery_timeout)
            device_path = await self._async_find_device_path(normalized_mac)
            if device_path is None:
                raise RuntimeError(
                    f"Device {normalized_mac} is unknown to BlueZ after discovery."
                )
            introspection = await bus.introspect("org.bluez", device_path)

        if (
            adapter_path
            and device_path
            and not device_path.startswith(f"{adapter_path}/")
        ):
            raise RuntimeError(
                f"Device {normalized_mac} is not paired on adapter {adapter_path}"
            )

        proxy = bus.get_proxy_object("org.bluez", device_path, introspection)
        device = self._proxy_interface(proxy, "org.bluez.Device1")
        device_props = self._proxy_interface(proxy, "org.freedesktop.DBus.Properties")
        return device, device_props

    @staticmethod
    def _proxy_interface(proxy_obj: Any, interface: str) -> Any:
        """Return a proxy interface with loose typing for dbus_next.

        Raises RuntimeError if the object doesn't have the interface (any
        more), e.g. an adapter that was unplugged.
        """

        try:
            return cast(Any, proxy_obj.get_interface(interface))
        except InterfaceNotFoundError as exc:
            raise RuntimeError(
                f"{interface} is not available on {proxy_obj.path}"
            ) from exc

    async def _async_ensure_adapter_powered(
        self, adapter_path: str | None = None
    ) -> None:
        """Power on one or all adapters when necessary."""

        adapter_paths = (
            [adapter_path] if adapter_path else await self._async_get_adapter_paths()
        )
        for path in adapter_paths:
            _, adapter_props = await self._async_get_adapter(path)
            adapter_label = self._adapter_label(path)
            try:
                await adapter_props.call_set(
                    "org.bluez.Adapter1", "Powered", Variant("b", True)
                )
            except DBusError as exc:  # pragma: no cover - harmless failures
                _LOGGER.debug(
                    "Adapter %s (%s) already powered or cannot power on: %s",
                    adapter_label,
                    path,
                    exc,
                )

    async def _async_device_property(
        self, device_props: Any, property_name: str
    ) -> Any:
        """Read a Device1 property and unwrap the Variant."""
        value = await device_props.call_get("org.bluez.Device1", property_name)
        return self._variant_value(value)

    async def _async_record_connection(
        self,
        normalized_mac: str,
        mac: str,
        adapter_path: str,
        device_props: Any,
        *,
        pipewire_node: str | None = None,
    ) -> str | None:
        """Track a successful connection and populate metadata."""

        for path, occupant in list(self._adapter_connections.items()):
            if path != adapter_path and occupant == normalized_mac:
                self._adapter_connections[path] = None

        self._adapter_connections[adapter_path] = normalized_mac
        self._remember_device_adapter(normalized_mac, adapter_path)
        # A new connection starts with a clean record
        self._stale_since.pop(normalized_mac, None)

        device_name: str | None = None
        try:
            device_name = await self._async_device_property(device_props, "Name")
        except DBusError as exc:
            _LOGGER.debug("Failed to read device name for %s: %s", mac, exc)

        self._connected_devices[normalized_mac] = DeviceInfo(
            name=device_name,
            mac=normalized_mac,
            adapter_path=adapter_path,
            pipewire_node=pipewire_node,
        )
        return device_name

    async def _try_record_active_connection(
        self,
        normalized_mac: str,
        mac: str,
        adapter_path: str,
        device_props: Any,
    ) -> bool:
        """If the device has a ready PipeWire output node, record the connection.

        Assumes the caller has already confirmed BlueZ reports the device as
        Connected. Returns True (after recording the connection and logging
        success) if resolve_bluez_output_node finds a ready node, False if
        the node isn't ready yet. Raises RuntimeError if node resolution
        itself fails - callers handle that differently, so it isn't caught
        here.
        """
        adapter_display = self._format_adapter(adapter_path)
        node_name = await resolve_bluez_output_node(normalized_mac)
        if not node_name:
            return False

        device_name = await self._async_record_connection(
            normalized_mac,
            mac,
            adapter_path,
            device_props,
            pipewire_node=node_name,
        )
        _LOGGER.info(
            "Device %s (%s) already connected via %s as PipeWire node %s",
            device_name or "Unknown",
            mac,
            adapter_display,
            node_name,
        )
        return True

    async def _async_confirm_existing_connection(
        self,
        normalized_mac: str,
        mac: str,
    ) -> bool:
        """Return True if the device is already connected via a known adapter."""

        existing_connection = next(
            (
                path
                for path, occupant in self._adapter_connections.items()
                if occupant == normalized_mac
            ),
            None,
        )
        if not existing_connection:
            return False

        adapter_display = self._format_adapter(existing_connection)
        try:
            _, device_props = await self._async_get_device_interfaces(
                normalized_mac,
                adapter_path=existing_connection,
                ensure_discovered=False,
            )
        except RuntimeError as exc:
            _LOGGER.debug(
                "Existing connection on %s invalid for %s: %s",
                adapter_display,
                mac,
                exc,
            )
            self._adapter_connections[existing_connection] = None
            return False

        try:
            already_connected = await self._async_device_property(
                device_props, "Connected"
            )
        except DBusError as exc:
            _LOGGER.debug("Failed to read Connected state for %s: %s", mac, exc)
            already_connected = False

        if not already_connected:
            self._adapter_connections[existing_connection] = None
            return False

        try:
            if await self._try_record_active_connection(
                normalized_mac, mac, existing_connection, device_props
            ):
                return True
        except RuntimeError as exc:
            _LOGGER.debug(
                "Failed to verify PipeWire node for %s via %s: %s",
                mac,
                adapter_display,
                exc,
            )
            return False

        _LOGGER.debug(
            "Device %s (%s) connected via %s but PipeWire node not ready yet",
            mac,
            normalized_mac,
            adapter_display,
        )
        return False

    async def _async_get_paired_adapter_interfaces(
        self, normalized_mac: str
    ) -> tuple[list[str], dict[str, tuple[Any, Any]]]:
        """Return adapters and cached interfaces for paired-but-idle adapters."""

        ordered: list[str] = []
        interfaces: dict[str, tuple[Any, Any]] = {}
        for adapter_path in self._known_device_adapters(normalized_mac):
            if adapter_path not in self._adapter_paths:
                if adapter_path not in self._unpowered_adapters:
                    self._forget_device_adapter(normalized_mac, adapter_path)
                continue
            if self._adapter_connections.get(adapter_path):
                continue
            try:
                interface_pair = await self._async_get_device_interfaces(
                    normalized_mac,
                    adapter_path=adapter_path,
                    ensure_discovered=False,
                )
            except RuntimeError as exc:
                adapter_label = self._adapter_label(adapter_path)
                _LOGGER.debug(
                    "Device %s not available on %s (%s): %s",
                    normalized_mac,
                    adapter_label,
                    adapter_path,
                    exc,
                )
                continue
            ordered.append(adapter_path)
            interfaces[adapter_path] = interface_pair

        return ordered, interfaces

    async def _scan_and_update_cache(
        self, scan_duration: float = 15.0, stop_scan: bool = True
    ) -> None:
        """Scan for Bluetooth devices and update cache.

        Args:
            scan_duration: How long to scan for devices (in seconds)
            stop_scan: Whether to stop scanning after getting results
        """
        adapter_paths = await self._async_refresh_adapters()
        await self._async_ensure_adapter_powered()

        _LOGGER.debug(
            "Discovering on %d adapter(s) for %.1f seconds",
            len(adapter_paths),
            scan_duration,
        )
        started = await self._async_start_discovery(adapter_paths)
        try:
            await asyncio.sleep(scan_duration)
            devices = await self._async_collect_discovered_devices()
            for mac_address, device_name in devices.items():
                if not device_name:
                    continue
                self._device_cache[device_name] = mac_address
                _LOGGER.debug("Cached device: %s -> %s", device_name, mac_address)
        finally:
            if stop_scan:
                await self._async_stop_discovery(started)

    async def _background_scanner(self) -> None:
        """Continuously scan for Bluetooth devices and update cache."""
        _LOGGER.info("Background Bluetooth scanner started")
        self._scanner_running = True

        try:
            while self._scanner_running:
                try:
                    # Validate connected devices first to catch stale connections quickly
                    await self._async_validate_connected_devices()

                    # Scan and update cache
                    await self._scan_and_update_cache(
                        scan_duration=15.0, stop_scan=True
                    )

                    # Wait before next scan cycle
                    await asyncio.sleep(5)

                except asyncio.CancelledError:
                    _LOGGER.info("Background scanner cancelled")
                    raise
                except Exception:
                    _LOGGER.exception("Error in background scanner, will retry")
                    await asyncio.sleep(10)
        finally:
            # Cleanup: stop scanning
            try:
                adapter_paths = await self._async_get_adapter_paths()
            except Exception:  # noqa: BLE001 - best-effort cleanup
                adapter_paths = []

            for adapter_path in adapter_paths:
                with contextlib.suppress(DBusError, RuntimeError, TimeoutError):
                    adapter, _ = await self._async_get_adapter(adapter_path)
                    await run_discovery_call(adapter.call_stop_discovery)

            _LOGGER.info("Background Bluetooth scanner stopped")

    async def _async_validate_connected_devices(self) -> None:
        """Ensure tracked connections remain active at both PipeWire and DBus levels.

        A link BlueZ still reports connected (or whose state can't be read)
        is only dropped once it has looked stale for STALE_CONNECTION_GRACE.
        """

        tracked = {self._normalize_mac(mac) for mac in self._connected_devices}
        for stale_mac in list(self._stale_since):
            if stale_mac not in tracked:
                del self._stale_since[stale_mac]

        for mac, info in list(self._connected_devices.items()):
            normalized_mac = self._normalize_mac(mac)

            node_ok = False
            try:
                # Use attempts=1 to fail fast for existing connections; if the node
                # is missing, the device is likely already disconnected or in a bad state.
                node_ok = bool(
                    await resolve_bluez_output_node(normalized_mac, attempts=1)
                )
            except RuntimeError as exc:
                _LOGGER.debug(
                    "PipeWire node lookup failed for %s (%s): %s",
                    mac,
                    normalized_mac,
                    exc,
                )

            # None: BlueZ knows the device but its state couldn't be read
            dbus_connected: bool | None = False
            try:
                _, device_props = await self._async_get_device_interfaces(
                    normalized_mac,
                    adapter_path=info.adapter_path,
                    ensure_discovered=False,
                )
            except RuntimeError as exc:
                _LOGGER.debug(
                    "Device interface lookup failed for %s (%s): %s",
                    mac,
                    normalized_mac,
                    exc,
                )
            else:
                try:
                    dbus_connected = bool(
                        await self._async_device_property(device_props, "Connected")
                    )
                except DBusError as exc:
                    dbus_connected = None
                    _LOGGER.debug(
                        "Failed to read Connected property for %s: %s",
                        mac,
                        exc,
                    )

            if node_ok and dbus_connected:
                self._stale_since.pop(normalized_mac, None)
                continue

            reasons: list[str] = []
            if not node_ok:
                reasons.append("PipeWire node missing")
            if dbus_connected is None:
                reasons.append("DBus state unknown")
            elif not dbus_connected:
                reasons.append("DBus disconnected")

            if dbus_connected is not False:
                now = asyncio.get_running_loop().time()
                first_seen, last_seen = self._stale_since.get(
                    normalized_mac, (now, now)
                )
                if now - last_seen > STALE_CHECK_MAX_GAP:
                    first_seen = now
                self._stale_since[normalized_mac] = (first_seen, now)
                if now - first_seen < STALE_CONNECTION_GRACE:
                    _LOGGER.info(
                        "Bluetooth connection for %s looks stale (%s); "
                        "checking again before disconnecting",
                        mac,
                        "; ".join(reasons),
                    )
                    continue
            self._stale_since.pop(normalized_mac, None)

            _LOGGER.warning(
                "Detected stale Bluetooth connection for %s: %s. Disconnecting",
                mac,
                "; ".join(reasons) or "unknown reason",
            )
            # In a task of its own: pausing the scanner (each play, each BLE
            # connect) cancels this one, and a play that pauses it may hold
            # the very target lock the link-lost callback needs
            self._start_link_lost_task(
                self._async_drop_stale_link(normalized_mac, info)
            )

    async def _discover_device_mac_by_name(self, device_name: str) -> str:
        """Discover a Bluetooth device's MAC address by name.

        Args:
            device_name: Name of the Bluetooth device to find

        Returns:
            MAC address of the device

        Raises:
            RuntimeError: If device not found or scan fails
        """
        _LOGGER.debug("Looking up device by name: %s", device_name)

        # Check cache first
        if device_name in self._device_cache:
            mac_address = self._device_cache[device_name]
            _LOGGER.info(
                "Found device %s in cache with MAC: %s", device_name, mac_address
            )
            return mac_address

        # Cache miss - wait for cache to populate if scanner is running
        if self._scanner_running:
            _LOGGER.info(
                "Device %s not in cache, waiting up to 10 seconds for background scan",
                device_name,
            )
            for i in range(20):  # Check every 0.5 seconds for 10 seconds
                await asyncio.sleep(0.5)
                if device_name in self._device_cache:
                    mac_address = self._device_cache[device_name]
                    _LOGGER.info(
                        "Found device %s in cache with MAC: %s (after %s seconds)",
                        device_name,
                        mac_address,
                        (i + 1) * 0.5,
                    )
                    return mac_address

        # Still not found - do a manual scan
        _LOGGER.info(
            "Device %s not found in cache, performing manual scan", device_name
        )

        try:
            # Scan and update cache (5 second scan, then stop)
            await self._scan_and_update_cache(scan_duration=5.0, stop_scan=True)
        except RuntimeError:
            raise
        except (DBusError, OSError) as exc:
            _LOGGER.exception("Failed to discover device by name")
            raise RuntimeError("Failed to discover device by name") from exc

        # Check cache again after manual scan
        if device_name in self._device_cache:
            mac_address = self._device_cache[device_name]
            _LOGGER.info("Found device %s with MAC: %s", device_name, mac_address)
            return mac_address

        error_msg = f"Could not find device with name: {device_name}"
        _LOGGER.error(error_msg)
        raise RuntimeError(error_msg)

    async def _pair_with_sudo(
        self, mac: str, pin: str, adapter_path: str, timeout: float = 30.0
    ) -> bool:
        """Pair device using sudo to elevate privileges only for pairing.

        Runs pair_cli (`sudo -n <this Python> -m skelly_ultra_srv.pair_cli`)
        with the values as separate arguments and the PIN on stdin, so the
        server can run as a regular user (for PipeWire access) and only
        pairing runs as root.

        Args:
            mac: MAC address of the device to pair
            pin: PIN code for pairing
            adapter_path: Adapter path that should handle the pairing
            timeout: Maximum time to wait for pairing

        Returns:
            True if pairing succeeded

        Raises:
            RuntimeError: If the values are invalid, sudo fails, or pairing
                fails
        """
        try:
            mac = pair_cli.check_mac(mac)
            adapter_path = pair_cli.check_adapter_path(adapter_path)
            pin = pair_cli.check_pin(pin)
            timeout = pair_cli.check_timeout(timeout)
        except ValueError as exc:
            raise RuntimeError(f"Cannot pair: {exc}") from exc

        # The folder that contains the skelly_ultra_srv package, so
        # `-m skelly_ultra_srv.pair_cli` finds it (sudo keeps the working
        # folder)
        component_root = Path(__file__).resolve().parent.parent
        command = [
            "sudo",
            "-n",  # Non-interactive: fail instead of asking for a password
            sys.executable,
            "-m",
            "skelly_ultra_srv.pair_cli",
            "--mac",
            mac,
            "--adapter",
            adapter_path,
            "--timeout",
            str(timeout),
        ]
        _LOGGER.info(
            "Pairing %s on %s with sudo: %s",
            mac,
            self._format_adapter(adapter_path),
            " ".join(command),
        )

        # Pause background scanner during sudo pairing to avoid discovery
        # conflicts. Counted like other pauses, so pairing during playback
        # or a BLE connect doesn't restart it early. Inside the try, so a
        # cancellation while stopping still resumes it.
        try:
            _LOGGER.debug("Pausing background scanner during sudo pairing")
            await self.pause_background_scanner()

            proc = await asyncio.create_subprocess_exec(
                *command,
                cwd=component_root,
                # Its own process group: sudo without use_pty ignores signals
                # from its parent's group, so a SIGTERM from here would not
                # reach pair_cli
                start_new_session=True,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
            )
            _LOGGER.debug("Sudo pairing started with PID: %s", proc.pid)

            # pair_cli gives up after timeout + PAIRING_OVERHEAD itself
            limit = timeout + pair_cli.PAIRING_OVERHEAD + SUDO_PAIRING_MARGIN
            try:
                _, stderr = await asyncio.wait_for(
                    proc.communicate(f"{pin}\n".encode()), timeout=limit
                )
            except TimeoutError:
                await self._stop_pairing_process(proc)
                error_msg = f"Sudo pairing timed out after {limit:.0f}s"
                _LOGGER.error(error_msg)
                raise RuntimeError(error_msg) from None
            except asyncio.CancelledError:
                # Don't leave a root pairing running for nobody
                await asyncio.shield(self._stop_pairing_process(proc))
                raise

            output = (stderr or b"").decode(errors="replace").strip()
            for line in output.splitlines():
                _LOGGER.info("sudo pairing: %s", line)

            if proc.returncode == pair_cli.EXIT_PAIRED:
                _LOGGER.info("Sudo pairing successful for %s", mac)
                return True

            if proc.returncode == 1 and "password" in output.lower():
                error_msg = (
                    "Sudo requires a password but cannot prompt for one. "
                    "Allow passwordless sudo for the server's Python "
                    f"({sys.executable}), see the README's "
                    '"Configure Sudo for Pairing", run the server as root, '
                    f"or pair manually: bluetoothctl -> pair {mac}"
                )
                _LOGGER.error(error_msg)
                raise RuntimeError(error_msg)

            last_line = output.splitlines()[-1] if output else ""
            error_msg = f"Sudo pairing failed (exit code {proc.returncode})"
            if last_line:
                error_msg += f": {last_line}"
            _LOGGER.error(error_msg)
            raise RuntimeError(error_msg)

        except FileNotFoundError as exc:
            error_msg = (
                "sudo command not found. Please install sudo or run the server as root. "
                f"Alternatively, manually pair the device: bluetoothctl -> pair {mac}"
            )
            _LOGGER.error(error_msg)
            raise RuntimeError(error_msg) from exc
        except OSError as exc:
            error_msg = f"Failed to execute sudo pairing: {exc}"
            _LOGGER.error(error_msg)
            raise RuntimeError(error_msg) from exc
        finally:
            # Restarts the background scanner if it was running before
            _LOGGER.debug("Resuming background scanner after sudo pairing")
            await self.resume_background_scanner()

    @staticmethod
    async def _stop_pairing_process(proc: asyncio.subprocess.Process) -> None:
        """Stop a sudo pairing that ran too long.

        SIGTERM first: sudo passes it on to pair_cli, which runs as root, while
        a SIGKILL would only end sudo itself.
        """
        if proc.returncode is not None:
            return
        with contextlib.suppress(ProcessLookupError):
            proc.terminate()
        try:
            await asyncio.wait_for(proc.wait(), 5.0)
        except TimeoutError:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            await proc.wait()

    async def _async_pair_without_root(
        self,
        normalized_mac: str,
        pin: str,
        adapter_path: str,
        adapter_label: str,
        timeout: float,
    ) -> bool:
        """Handle pairing attempts when the process is not running as root."""

        try:
            _, device_props = await self._async_get_device_interfaces(
                normalized_mac,
                adapter_path=adapter_path,
                ensure_discovered=False,
            )
        except RuntimeError:
            device_props = None
        except DBusError as exc:  # pragma: no cover - defensive logging
            _LOGGER.debug("Non-root paired check failed: %s", exc)
            device_props = None

        if device_props is not None:
            try:
                paired = await self._async_device_property(device_props, "Paired")
            except (DBusError, RuntimeError) as exc:
                _LOGGER.debug(
                    "Unable to read paired state for %s: %s", normalized_mac, exc
                )
                paired = False
            else:
                if paired:
                    _LOGGER.info(
                        "Device %s is already paired on %s (%s)",
                        normalized_mac,
                        adapter_label,
                        adapter_path,
                    )
                    try:
                        await device_props.call_set(
                            "org.bluez.Device1", "Trusted", Variant("b", True)
                        )
                    except DBusError as exc:
                        _LOGGER.debug(
                            "Failed to set device trusted without root via %s (%s): %s",
                            adapter_label,
                            adapter_path,
                            exc,
                        )
                    return True

        _LOGGER.info(
            "Not running as root, attempting to use sudo for pairing %s via %s (%s)",
            normalized_mac,
            adapter_label,
            adapter_path,
        )
        success = await self._pair_with_sudo(normalized_mac, pin, adapter_path, timeout)
        if success:
            self._remember_device_adapter(normalized_mac, adapter_path)
        return success

    async def _async_connect_pairing_bus(self) -> MessageBus:
        """Create a dedicated system bus connection for pairing."""

        try:
            bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
        except (DBusError, OSError) as exc:
            raise RuntimeError("Failed to connect to D-Bus system bus") from exc

        try:
            await bus.introspect("org.bluez", "/")
        except DBusError as exc:
            raise RuntimeError(
                "BlueZ service not available on D-Bus. Ensure bluetooth service is running"
            ) from exc

        return bus

    async def _async_register_pairing_agent(
        self, bus: MessageBus, agent_path: str, pin: str
    ) -> tuple[Any, PairingAgent]:
        """Register the Skelly pairing agent and set it as default."""

        agent = PairingAgent(pin)
        try:
            bus.export(agent_path, agent)
        except DBusError as exc:
            raise RuntimeError(f"Failed to register pairing agent: {exc}") from exc

        try:
            introspection = await bus.introspect("org.bluez", "/org/bluez")
            proxy_obj = bus.get_proxy_object("org.bluez", "/org/bluez", introspection)
            agent_manager = self._proxy_interface(proxy_obj, "org.bluez.AgentManager1")
        except DBusError as exc:
            raise RuntimeError("Failed to get BlueZ agent manager") from exc

        try:
            await agent_manager.call_register_agent(agent_path, "KeyboardDisplay")
            _LOGGER.info("Skelly agent registered with BlueZ at path: %s", agent_path)
        except DBusError as exc:
            _LOGGER.warning("Failed to register agent (may already exist): %s", exc)
            with contextlib.suppress(DBusError):
                await agent_manager.call_unregister_agent(agent_path)
            await agent_manager.call_register_agent(agent_path, "KeyboardDisplay")
            _LOGGER.info("Re-registered Skelly agent after unregistering old one")

        try:
            await agent_manager.call_request_default_agent(agent_path)
            _LOGGER.info("Skelly agent set as default")
        except DBusError as exc:
            raise RuntimeError(
                f"Failed to set Skelly agent as default agent: {exc}"
            ) from exc

        return agent_manager, agent

    async def _async_prepare_adapter_for_pairing(
        self, bus: MessageBus, adapter_path: str, adapter_label: str
    ) -> tuple[Any, Any]:
        """Return adapter interfaces ready for discovery."""

        try:
            introspection = await bus.introspect("org.bluez", adapter_path)
            proxy_obj = bus.get_proxy_object("org.bluez", adapter_path, introspection)
        except DBusError as exc:
            raise RuntimeError(
                f"Failed to get Bluetooth adapter {adapter_label}: {exc}. "
                "Ensure Bluetooth hardware is available and enabled."
            ) from exc

        try:
            adapter = self._proxy_interface(proxy_obj, "org.bluez.Adapter1")
        except RuntimeError as exc:
            raise RuntimeError(
                f"Bluetooth adapter {adapter_label} is not available. "
                "Ensure Bluetooth hardware is available and enabled."
            ) from exc
        adapter_props = self._proxy_interface(
            proxy_obj, "org.freedesktop.DBus.Properties"
        )

        try:
            await adapter_props.call_set(
                "org.bluez.Adapter1", "Powered", Variant("b", True)
            )
        except DBusError as exc:
            _LOGGER.warning(
                "Failed to power on adapter %s (%s) (may already be on): %s",
                adapter_label,
                adapter_path,
                exc,
            )

        return cast(Any, adapter), adapter_props

    async def _async_discover_device_on_adapter(
        self,
        bus: MessageBus,
        adapter: Any,
        adapter_path: str,
        adapter_label: str,
        device_path: str,
        normalized_mac: str,
    ) -> None:
        """Make sure the device is around on the adapter before pairing.

        Skipped when the device is already paired there. Otherwise discovers
        until the device shows up in it (BlueZ sets its RSSI), for at most
        PAIRING_DISCOVERY_TIME. A device BlueZ already knew but didn't see
        in that time is still tried.
        """
        objects = await self._async_pairing_bus_objects(bus)
        if objects is not None and self._variant_value(
            objects.get(device_path, {}).get("org.bluez.Device1", {}).get("Paired")
        ):
            _LOGGER.debug(
                "%s already paired on %s (%s); skipping discovery",
                normalized_mac,
                adapter_label,
                adapter_path,
            )
            return

        _LOGGER.info(
            "Starting device discovery for %s on %s (%s) (up to %.0f seconds)",
            normalized_mac,
            adapter_label,
            adapter_path,
            PAIRING_DISCOVERY_TIME,
        )
        await run_discovery_call(
            adapter.call_start_discovery, run_if_abandoned=False
        )
        loop = asyncio.get_running_loop()
        deadline = loop.time() + PAIRING_DISCOVERY_TIME
        try:
            while True:
                await asyncio.sleep(min(0.5, max(0.0, deadline - loop.time())))
                objects = await self._async_pairing_bus_objects(bus)
                device = (objects or {}).get(device_path, {}).get("org.bluez.Device1")
                if device is not None and "RSSI" in device:
                    _LOGGER.debug("Device %s found in discovery", device_path)
                    return
                if loop.time() >= deadline:
                    break
        finally:
            with contextlib.suppress(DBusError, TimeoutError):
                await run_discovery_call(adapter.call_stop_discovery)
            _LOGGER.debug("Discovery stopped on %s (%s)", adapter_label, adapter_path)

        if objects is None:
            # Pairing reports it if the device is missing
            _LOGGER.warning("Could not verify device discovery of %s", device_path)
            return
        if device_path in objects:
            _LOGGER.debug("Device %s known but not seen; trying anyway", device_path)
            return

        device_paths = [path for path in objects if "/dev_" in path]
        _LOGGER.error(
            "Device path %s not found on %s (%s). Available: %s",
            device_path,
            adapter_label,
            adapter_path,
            device_paths if device_paths else "none",
        )
        raise RuntimeError(
            f"Device {normalized_mac} was not discovered on {adapter_label} ({adapter_path}). "
            "Ensure device is in pairing mode and in range. "
            f"Available devices: {device_paths if device_paths else 'none'}"
        )

    async def _async_pairing_bus_objects(
        self, bus: MessageBus
    ) -> dict[str, dict[str, dict[str, Any]]] | None:
        """Return BlueZ's objects via the pairing bus, or None on a D-Bus error."""
        try:
            introspection = await bus.introspect("org.bluez", "/")
            proxy_obj = bus.get_proxy_object("org.bluez", "/", introspection)
            obj_manager = self._proxy_interface(
                proxy_obj, "org.freedesktop.DBus.ObjectManager"
            )
            return await obj_manager.call_get_managed_objects()
        except DBusError as exc:
            _LOGGER.debug("Could not read BlueZ objects: %s", exc)
            return None

    async def _async_get_device_proxies_for_pairing(
        self, bus: MessageBus, device_path: str, adapter_label: str, normalized_mac: str
    ) -> tuple[Any, Any]:
        """Return device interfaces for pairing via the dedicated bus."""

        try:
            introspection = await bus.introspect("org.bluez", device_path)
            proxy_obj = bus.get_proxy_object("org.bluez", device_path, introspection)
        except DBusError as exc:
            await self._async_log_available_device_paths(bus)
            raise RuntimeError(
                f"Device {normalized_mac} not found at path {device_path}. "
                "Ensure device is in pairing mode, powered on, and in range. "
                "The device may need more time to be discovered - try increasing discovery time."
            ) from exc

        adapter = self._proxy_interface(proxy_obj, "org.bluez.Device1")
        adapter_props = self._proxy_interface(
            proxy_obj, "org.freedesktop.DBus.Properties"
        )
        _LOGGER.debug(
            "Got device object for path: %s on %s", device_path, adapter_label
        )
        return adapter, adapter_props

    async def _async_log_available_device_paths(self, bus: MessageBus) -> None:
        """Log available device paths to help debug discovery issues."""

        with contextlib.suppress(DBusError):
            introspection = await bus.introspect("org.bluez", "/")
            proxy_obj = bus.get_proxy_object("org.bluez", "/", introspection)
            obj_manager = self._proxy_interface(
                proxy_obj, "org.freedesktop.DBus.ObjectManager"
            )
            objects = await obj_manager.call_get_managed_objects()
            device_paths = [path for path in objects if "/dev_" in path]
            _LOGGER.error(
                "Available device paths: %s",
                device_paths if device_paths else "none found",
            )

    async def _async_handle_existing_pairing(
        self,
        device_props: Any,
        normalized_mac: str,
        adapter_path: str,
    ) -> bool:
        """Return True if the device is already paired and trusted."""

        adapter_label = self._adapter_label(adapter_path)

        try:
            paired_variant = await device_props.call_get("org.bluez.Device1", "Paired")
        except DBusError as exc:
            _LOGGER.debug("Could not check paired status: %s", exc)
            return False

        paired = self._variant_value(paired_variant)
        if not paired:
            return False

        _LOGGER.info(
            "Device %s is already paired on %s (%s)",
            normalized_mac,
            adapter_label,
            adapter_path,
        )
        trusted_variant = await device_props.call_get("org.bluez.Device1", "Trusted")
        trusted = self._variant_value(trusted_variant)
        if not trusted:
            await device_props.call_set(
                "org.bluez.Device1", "Trusted", Variant("b", True)
            )
            _LOGGER.info(
                "Device %s trusted on %s (%s)",
                normalized_mac,
                adapter_label,
                adapter_path,
            )
        self._remember_device_adapter(normalized_mac, adapter_path)
        return True

    async def _async_unpair_device(
        self, mac: str, adapter_path: str | None = None
    ) -> None:
        """Remove a paired device from BlueZ and clear internal mappings."""

        normalized_mac = self._normalize_mac(mac)
        device_path = await self._async_find_device_path(normalized_mac)
        if device_path is None:
            self._forget_device_adapter(normalized_mac)
            return

        target_adapter = adapter_path
        if target_adapter is None:
            adapters = self._known_device_adapters(normalized_mac)
            target_adapter = adapters[0] if adapters else None
        if target_adapter is None:
            self._forget_device_adapter(normalized_mac)
            return

        try:
            adapter, _ = await self._async_get_adapter(target_adapter)
        except RuntimeError:
            self._forget_device_adapter(normalized_mac, target_adapter)
        else:
            # The object on the target adapter: RemoveDevice ignores another
            # adapter's (the device may be paired on several)
            with contextlib.suppress(DBusError):
                await adapter.call_remove_device(
                    self._device_path_for_adapter(target_adapter, normalized_mac)
                )

        self._forget_device_adapter(normalized_mac, target_adapter)

        device_info = self._connected_devices.pop(normalized_mac, None)
        connected_adapter = device_info.adapter_path if device_info else None
        if (
            connected_adapter
            and self._adapter_connections.get(connected_adapter) == normalized_mac
        ):
            self._adapter_connections[connected_adapter] = None

        if self._adapter_connections.get(target_adapter) == normalized_mac:
            self._adapter_connections[target_adapter] = None

    async def remove_bond(self, mac: str, adapter_path: str) -> None:
        """Remove a device's bond on one adapter, so it can pair there again.

        Unlike _async_unpair_device, this removes the device object on the
        given adapter even if the device is known on other adapters too.

        Raises:
            RuntimeError: If BlueZ refuses to remove the device
        """
        normalized_mac = self._normalize_mac(mac)
        device_path = self._device_path_for_adapter(adapter_path, normalized_mac)
        adapter, _ = await self._async_get_adapter(adapter_path)
        try:
            await adapter.call_remove_device(device_path)
        except DBusError as exc:
            raise RuntimeError(
                f"Failed to remove the bond of {mac} on "
                f"{self._format_adapter(adapter_path)}: {exc}"
            ) from exc
        _LOGGER.info(
            "Removed the bond of %s on %s",
            normalized_mac,
            self._format_adapter(adapter_path),
        )
        self._forget_device_adapter(normalized_mac, adapter_path)
        if self._adapter_connections.get(adapter_path) == normalized_mac:
            self._adapter_connections[adapter_path] = None

    async def _async_pair_device(self, device: Any, timeout: float) -> None:
        """Run the BlueZ pair command with a timeout."""

        try:
            await asyncio.wait_for(device.call_pair(), timeout=timeout)
        except TimeoutError as exc:
            raise RuntimeError(f"Pairing timed out after {timeout} seconds") from exc
        except DBusError as exc:
            raise RuntimeError(f"Pairing failed: {exc}") from exc

    async def _async_trust_device(self, device_props: Any, normalized_mac: str) -> None:
        """Set the BlueZ device as trusted."""

        try:
            await device_props.call_set(
                "org.bluez.Device1", "Trusted", Variant("b", True)
            )
        except DBusError as exc:
            _LOGGER.warning(
                "Failed to set device %s as trusted: %s", normalized_mac, exc
            )

    async def pair_and_trust_by_name(
        self,
        device_name: str,
        pin: str,
        timeout: float = 30.0,
        *,
        adapter_path: str | None = None,
        preferred_adapter: str | None = None,
    ) -> tuple[bool, str | None]:
        """Pair and trust a Bluetooth device by name using D-Bus agent.

        This method first discovers the device by name to find its MAC address,
        then calls pair_and_trust_by_mac to perform the actual pairing.

        Args:
            device_name: Name of the Bluetooth device
            pin: PIN code for pairing
            timeout: Maximum time to wait for pairing to complete
            adapter_path: Optional adapter path override to force pairing via
                a specific adapter
            preferred_adapter: See pair_and_trust_by_mac

        Returns:
            Tuple of (success: bool, mac_address: str | None)
            Returns (True, MAC) if pairing successful, (False, None) otherwise

        Raises:
            RuntimeError: If device not found, D-Bus not available,
                         not running as root, or pairing fails
        """
        _LOGGER.info("Attempting to pair device by name: %s", device_name)

        try:
            # Discover the device's MAC address
            mac_address = await self._discover_device_mac_by_name(device_name)

            # Now pair using the MAC address
            success = await self.pair_and_trust_by_mac(
                mac_address,
                pin,
                timeout,
                adapter_path=adapter_path,
                preferred_adapter=preferred_adapter,
            )
        except RuntimeError:
            raise
        except (DBusError, OSError) as exc:
            _LOGGER.exception("Failed to pair by name")
            raise RuntimeError("Failed to pair by name") from exc
        else:
            return (success, mac_address if success else None)

    async def pair_and_trust_by_mac(
        self,
        mac: str,
        pin: str,
        timeout: float = 30.0,
        *,
        adapter_path: str | None = None,
        preferred_adapter: str | None = None,
    ) -> bool:
        """Pair and trust a device; see _async_pair_and_trust_by_mac()."""
        async with self._device_lock(self._normalize_mac(mac)), self._pairing_lock:
            return await self._async_pair_and_trust_with_takeover(
                mac,
                pin,
                timeout,
                adapter_path=adapter_path,
                preferred_adapter=preferred_adapter,
            )

    async def repair_stale_bond(self, mac: str, adapter_path: str, pin: str) -> bool:
        """Remove a device's stale bond on an adapter and pair it there again.

        Both under one hold of the device's lock, so no connect of it sees
        the device unpaired in between.

        Raises:
            RuntimeError: If BlueZ refuses to remove the bond, or pairing fails
        """
        async with self._device_lock(self._normalize_mac(mac)), self._pairing_lock:
            await self.remove_bond(mac, adapter_path)
            return await self._async_pair_and_trust_with_takeover(
                mac, pin, adapter_path=adapter_path
            )

    async def _async_pair_and_trust_with_takeover(
        self,
        mac: str,
        pin: str,
        timeout: float = 30.0,
        *,
        adapter_path: str | None = None,
        preferred_adapter: str | None = None,
    ) -> bool:
        """Pair and trust, then free an adapter taken from idle devices.

        The caller holds the device's lock and the pairing lock.
        """
        normalized_mac = self._normalize_mac(mac)
        # (adapter, other devices whose reservation of it this pairing takes)
        takeover: list[tuple[str, list[str]]] = []
        # Holds the target adapter's lock until the takeover is done, so a
        # connect of a device losing its reservation sees it afterwards
        async with contextlib.AsyncExitStack() as hold:
            paired = await self._async_pair_and_trust_by_mac(
                mac,
                pin,
                timeout,
                adapter_path=adapter_path,
                preferred_adapter=preferred_adapter,
                takeover=takeover,
                hold=hold,
            )
            if paired and takeover:
                adapter, others = takeover[0]
                for other_mac in others:
                    _LOGGER.info(
                        "%s is now paired on %s (where its BLE link is); %s "
                        "will pair on another adapter",
                        normalized_mac,
                        self._format_adapter(adapter),
                        other_mac,
                    )
                    self._forget_device_adapter(other_mac, adapter)
        return paired

    def _select_pairing_adapter(
        self,
        normalized_mac: str,
        adapter_path: str | None,
        preferred_adapter: str | None,
        takeover: list[tuple[str, list[str]]] | None,
    ) -> str:
        """Choose the adapter to pair a device on."""
        known_adapters = self._known_device_adapters(normalized_mac)
        reserved_adapters = self._adapters_reserved_for_other_devices(normalized_mac)

        target_adapter: str | None
        if adapter_path:
            if adapter_path not in self._adapter_paths:
                raise RuntimeError(f"Adapter {adapter_path} is not available")
            occupant = self._adapter_connections.get(adapter_path)
            if occupant and occupant != normalized_mac:
                raise RuntimeError(
                    f"{self._format_adapter(adapter_path)} is connected to "
                    f"{self._describe_device(occupant)}. Disconnect it before "
                    "pairing another speaker there."
                )
            if adapter_path in reserved_adapters:
                adapter_label = self._adapter_label(adapter_path)
                raise RuntimeError(
                    f"{adapter_label} ({adapter_path}) is reserved for another speaker. "
                    "Disconnect and unpair it before pairing a new device."
                )
            target_adapter = adapter_path
        else:
            candidate: str | None = None
            if preferred_adapter and preferred_adapter in self._adapter_paths:
                if self._adapter_is_available(preferred_adapter, normalized_mac):
                    candidate = preferred_adapter
                    reserving = [
                        other_mac
                        for other_mac, adapters in self._device_adapter_map.items()
                        if other_mac != normalized_mac and preferred_adapter in adapters
                    ]
                    if reserving and takeover is not None:
                        # Idle devices give it up once the pairing succeeds
                        takeover.append((preferred_adapter, reserving))
                else:
                    _LOGGER.info(
                        "%s can't use %s like its BLE link: it is in use",
                        normalized_mac,
                        self._format_adapter(preferred_adapter),
                    )
            for adapter in known_adapters:
                if candidate is not None:
                    break
                if adapter not in self._adapter_paths:
                    if adapter not in self._unpowered_adapters:
                        self._forget_device_adapter(normalized_mac, adapter)
                    continue
                if self._adapter_connections.get(adapter) is not None:
                    continue
                candidate = adapter

            if candidate is None:
                candidate = self._find_available_adapter(normalized_mac)
                if candidate is None:
                    raise RuntimeError(_ADAPTERS_BUSY_ERROR)
            target_adapter = candidate
        return target_adapter

    async def _async_pair_and_trust_by_mac(
        self,
        mac: str,
        pin: str,
        timeout: float = 30.0,
        *,
        adapter_path: str | None = None,
        preferred_adapter: str | None = None,
        takeover: list[tuple[str, list[str]]] | None = None,
        hold: contextlib.AsyncExitStack,
    ) -> bool:
        """Pair and trust a Bluetooth device by MAC address using D-Bus agent.

        This method registers a D-Bus agent to handle PIN code requests,
        then initiates pairing with the device. If not running as root,
        it will attempt to use sudo to elevate privileges only for the
        pairing operation.

        Note: Some devices (like Animated Skelly) may time out with automated
        pairing because they don't properly request the PIN from the agent.
        For such devices, manual pairing may be required:
            bluetoothctl
            > pair MAC_ADDRESS
            > (enter PIN when prompted)

        Args:
            mac: MAC address of the device to pair (format: XX:XX:XX:XX:XX:XX)
            pin: PIN code for pairing
            timeout: Maximum time to wait for pairing to complete
            adapter_path: Optional adapter path override
            preferred_adapter: Adapter to use if its live slot is free, e.g.
                the one the device's BLE link is on. An idle device that has
                it reserved gives it up and pairs elsewhere next time.
            takeover: Filled with (adapter, devices whose reservation of it
                this pairing takes)
            hold: Gets the target adapter's lock, held until it closes

        Returns:
            True if pairing and trust successful, False otherwise

        Raises:
            RuntimeError: If D-Bus not available or pairing fails
        """
        normalized_mac = self._normalize_mac(mac)
        await self._async_refresh_adapters()

        known_adapters = self._known_device_adapters(normalized_mac)
        if not known_adapters:
            adapter_from_bluez = await self._async_get_device_adapter_path(
                normalized_mac
            )
            if adapter_from_bluez:
                known_adapters = self._known_device_adapters(normalized_mac)

        existing_adapter = known_adapters[0] if known_adapters else None

        # Another device's connect may take the chosen adapter while this
        # waits for its lock: then choose again
        for _attempt in range(len(self._adapter_paths) + 1):
            if takeover is not None:
                takeover.clear()
            target_adapter = self._select_pairing_adapter(
                normalized_mac, adapter_path, preferred_adapter, takeover
            )
            slot_lock = self._adapter_slot_lock(target_adapter)
            await slot_lock.acquire()
            if self._adapter_connections.get(target_adapter) in (
                None,
                normalized_mac,
            ):
                hold.callback(slot_lock.release)
                break
            slot_lock.release()
        else:
            raise RuntimeError(_ADAPTERS_BUSY_ERROR)

        adapter_label = self._adapter_label(target_adapter)
        if existing_adapter and existing_adapter != target_adapter:
            old_label = self._adapter_label(existing_adapter)
            _LOGGER.info(
                "Device %s currently mapped to %s (%s) - moving to %s (%s)",
                normalized_mac,
                old_label,
                existing_adapter,
                adapter_label,
                target_adapter,
            )
            await self._async_unpair_device(normalized_mac, existing_adapter)

        _LOGGER.info(
            "Starting pairing workflow for %s using %s (%s)",
            normalized_mac,
            adapter_label,
            target_adapter,
        )

        if os.geteuid() != 0:
            return await self._async_pair_without_root(
                normalized_mac, pin, target_adapter, adapter_label, timeout
            )

        agent_path = "/org/bluez/agent_skelly"
        bus: MessageBus | None = None
        agent_manager: Any | None = None

        try:
            bus = await self._async_connect_pairing_bus()
            # The bus keeps the exported agent alive until it disconnects
            agent_manager, _agent = await self._async_register_pairing_agent(
                bus, agent_path, pin
            )
            adapter, _ = await self._async_prepare_adapter_for_pairing(
                bus, target_adapter, adapter_label
            )
            device_path = self._device_path_for_adapter(target_adapter, normalized_mac)
            await self._async_discover_device_on_adapter(
                bus,
                adapter,
                target_adapter,
                adapter_label,
                device_path,
                normalized_mac,
            )
            device, device_props = await self._async_get_device_proxies_for_pairing(
                bus, device_path, adapter_label, normalized_mac
            )

            if await self._async_handle_existing_pairing(
                device_props, normalized_mac, target_adapter
            ):
                return True

            _LOGGER.info("Initiating pairing with device: %s", normalized_mac)
            await self._async_pair_device(device, timeout)
            await self._async_trust_device(device_props, normalized_mac)

            _LOGGER.info(
                "Successfully paired and trusted device: %s on %s (%s)",
                normalized_mac,
                adapter_label,
                target_adapter,
            )
        except RuntimeError:
            raise
        except (DBusError, OSError, TimeoutError) as exc:
            _LOGGER.exception("D-Bus pairing failed")
            raise RuntimeError("D-Bus pairing failed") from exc
        else:
            self._remember_device_adapter(normalized_mac, target_adapter)
            return True
        finally:
            if agent_manager is not None:
                with contextlib.suppress(DBusError):
                    await agent_manager.call_unregister_agent(agent_path)
                    _LOGGER.debug("Agent unregistered")
            if bus is not None:
                pairing_bus = bus

                async def close_bus() -> None:
                    # BlueZ stops discovery this connection may still hold
                    # when it sees the disconnect, which must not overlap
                    # another client's discovery call (see bluez_discovery)
                    pairing_bus.disconnect()
                    await asyncio.sleep(0.5)

                with contextlib.suppress(Exception):
                    await run_discovery_call(close_bus)

    async def connect_by_name(
        self, device_name: str, pin: str, *, preferred_adapter: str | None = None
    ) -> tuple[bool, str | None]:
        """Connect and pair to a Bluetooth device by name.

        Args:
            device_name: Name of the Bluetooth device
            pin: PIN code for pairing
            preferred_adapter: See connect_by_mac

        Returns:
            Tuple of (success: bool, mac_address: str | None)
            Returns (True, MAC) if connection successful, (False, None) otherwise
        """
        _LOGGER.info("Attempting to connect to device by name: %s", device_name)

        try:
            # Discover the device's MAC address
            mac_address = await self._discover_device_mac_by_name(device_name)

            # Now connect using the MAC address
            success = await self.connect_by_mac(
                mac_address, pin, preferred_adapter=preferred_adapter
            )
        except RuntimeError:
            raise
        except (DBusError, OSError) as exc:
            _LOGGER.exception("Failed to connect by name")
            raise RuntimeError("Failed to connect by name") from exc
        else:
            return (success, mac_address if success else None)

    async def connect_by_mac(
        self, mac: str, pin: str, *, preferred_adapter: str | None = None
    ) -> bool:
        """Connect and pair to a Bluetooth device by MAC address.

        Args:
            mac: MAC address of the Bluetooth device
            pin: PIN code for pairing (provided for logging/reference)
            preferred_adapter: Adapter to use if the device is paired and idle
                on it, e.g. the one the device's BLE link is on

        Returns:
            True if connection successful, False otherwise

        Note:
            Bluetooth Classic devices requiring PIN cannot be fully automated.
            If device is not already paired, manually pair it first using:
            bluetoothctl
            > pair <MAC>
            > <enter PIN when prompted>
        """
        async with self._device_lock(self._normalize_mac(mac)):
            return await self._async_connect_by_mac(
                mac, pin, preferred_adapter=preferred_adapter
            )

    async def _async_connect_by_mac(
        self, mac: str, pin: str, *, preferred_adapter: str | None = None
    ) -> bool:
        """Connect to a paired device; the caller holds the device's lock."""
        _LOGGER.info("Attempting to connect to device by MAC: %s", mac)
        normalized_mac = self._normalize_mac(mac)

        await self._async_refresh_adapters()
        await self._async_ensure_adapter_powered()
        if not self._known_device_adapters(normalized_mac):
            await self._async_get_device_adapter_path(normalized_mac)

        if await self._async_confirm_existing_connection(normalized_mac, mac):
            return True

        # While this waits for the chosen adapter's lock, another device may
        # connect on it or a pairing may take its reservation: then choose
        # again
        for _attempt in range(3):
            (
                ordered_candidates,
                candidate_interfaces,
            ) = await self._async_get_paired_adapter_interfaces(normalized_mac)

            if not ordered_candidates:
                error_msg = (
                    f"Device {mac} is NOT paired. You must manually pair it first "
                    f"(typically via bluetoothctl -> pair {mac} -> enter PIN: {pin} when prompted)"
                )
                _LOGGER.error(error_msg)
                raise RuntimeError(error_msg)

            if preferred_adapter in ordered_candidates:
                ordered_candidates.remove(preferred_adapter)
                ordered_candidates.insert(0, preferred_adapter)
            adapter_path = ordered_candidates[0]
            async with self._adapter_slot_lock(adapter_path):
                if adapter_path not in self._known_device_adapters(
                    normalized_mac
                ) or self._adapter_connections.get(adapter_path) not in (
                    None,
                    normalized_mac,
                ):
                    continue
                device, device_props = candidate_interfaces[adapter_path]
                return await self._async_connect_on_adapter(
                    normalized_mac, mac, pin, adapter_path, device, device_props
                )
        raise RuntimeError(
            f"Could not get an adapter for {mac}: the adapters it is paired on "
            "kept changing; try connecting again"
        )

    async def _async_connect_on_adapter(
        self,
        normalized_mac: str,
        mac: str,
        pin: str,
        adapter_path: str,
        device: Any,
        device_props: Any,
    ) -> bool:
        """Connect a paired device on one adapter.

        The caller holds the device's lock and the adapter's lock.
        """
        adapter_display = self._format_adapter(adapter_path)

        try:
            paired = await self._async_device_property(device_props, "Paired")
        except DBusError as exc:
            raise RuntimeError(
                f"Failed to determine paired state for {mac}: {exc}"
            ) from exc

        if not paired:
            error_msg = (
                f"Device {mac} is NOT paired. You must manually pair it first "
                f"(typically via bluetoothctl -> pair {mac} -> enter PIN: {pin} when prompted)"
            )
            _LOGGER.error(error_msg)
            raise RuntimeError(error_msg)

        already_connected = False
        try:
            already_connected = await self._async_device_property(
                device_props, "Connected"
            )
        except DBusError as exc:
            _LOGGER.debug("Failed to read Connected state for %s: %s", mac, exc)

        if already_connected:
            try:
                if await self._try_record_active_connection(
                    normalized_mac, mac, adapter_path, device_props
                ):
                    return True
            except RuntimeError as exc:
                _LOGGER.debug(
                    "PipeWire verification failed for existing connection %s: %s",
                    mac,
                    exc,
                )

            _LOGGER.info(
                "Device %s appears connected via %s but PipeWire node missing; "
                "retrying connection",
                mac,
                adapter_display,
            )

        try:
            trusted = await self._async_device_property(device_props, "Trusted")
        except DBusError as exc:
            _LOGGER.debug("Failed to read trusted state for %s: %s", mac, exc)
            trusted = False

        if not trusted:
            _LOGGER.debug("Trusting device %s", mac)
            try:
                await device_props.call_set(
                    "org.bluez.Device1", "Trusted", Variant("b", True)
                )
            except DBusError as exc:
                raise RuntimeError(f"Failed to trust device {mac}: {exc}") from exc

        connected = False
        key_missing = False
        try:
            await asyncio.wait_for(device.call_connect(), timeout=30.0)
            connected = True
        except TimeoutError as exc:
            raise RuntimeError(f"Connection timed out for device {mac}") from exc
        except DBusError as exc:
            _LOGGER.warning(
                "Connect() raised for %s via %s: %s", mac, adapter_display, exc
            )
            # BlueZ's "br-connection-key-missing": the device no longer
            # knows the link key stored here
            key_missing = "key-missing" in str(exc).lower()
        finally:
            try:
                connected = await self._async_device_property(device_props, "Connected")
            except DBusError as exc:
                _LOGGER.debug("Failed to read Connected state for %s: %s", mac, exc)

        if key_missing:
            raise StaleBondError(mac, adapter_path)

        if not connected:
            error_msg = (
                f"Connection failed for device {mac} via {adapter_display} "
                "(device is paired but connection did not succeed)"
            )
            _LOGGER.error(error_msg)
            raise RuntimeError(error_msg)

        try:
            node_name = await resolve_bluez_output_node(normalized_mac)
        except RuntimeError as exc:
            error_msg = f"Failed to verify PipeWire node for {mac}: {exc}"
            _LOGGER.error(error_msg)
            raise RuntimeError(error_msg) from exc

        if not node_name:
            error_msg = (
                f"PipeWire bluez_output node not detected for device {mac}. "
                "Audio graph not ready"
            )
            _LOGGER.error(error_msg)
            raise RuntimeError(error_msg)

        device_name = await self._async_record_connection(
            normalized_mac,
            mac,
            adapter_path,
            device_props,
            pipewire_node=node_name,
        )
        _LOGGER.info(
            "Successfully connected to %s (%s) via %s as PipeWire node %s",
            device_name or "Unknown",
            mac,
            adapter_display,
            node_name,
        )
        return True

    async def disconnect(self, mac: str | None = None) -> bool:
        """Disconnect a device or all devices.

        Args:
            mac: MAC address of device to disconnect, or None to disconnect all

        Returns:
            True if disconnection successful, False on error
        """
        if mac is None:
            # Disconnect all devices
            if not self._connected_devices:
                _LOGGER.info("No devices connected to disconnect")
                return True

            success = True
            for device_mac in list(self._connected_devices.keys()):
                if not await self.disconnect(device_mac):
                    success = False
            return success

        normalized_mac = self._normalize_mac(mac)
        async with self._device_lock(normalized_mac):
            return await self._async_disconnect(normalized_mac)

    async def _async_disconnect(self, mac: str) -> bool:
        """Disconnect one device; the caller holds the device's lock."""
        device_info = self._connected_devices.get(mac)

        if device_info is None:
            _LOGGER.info("Device %s not in connected list", mac)
            self._free_adapters_of(mac)
            return True

        _LOGGER.info("Disconnecting device: %s", mac)

        # BlueZ has a device object on every adapter that has seen the
        # device; only the one on the adapter it is connected on can end the
        # link (Disconnect on another one does nothing)
        try:
            device, _ = await self._async_get_device_interfaces(
                mac, adapter_path=device_info.adapter_path, ensure_discovered=False
            )
        except RuntimeError:
            _LOGGER.info("Device %s unknown to BlueZ, assuming disconnected", mac)
            self._connected_devices.pop(mac, None)
            self._free_adapters_of(mac)
            return True

        try:
            await device.call_disconnect()
            _LOGGER.info("Successfully disconnected device: %s", mac)
        except DBusError as exc:
            _LOGGER.debug("Disconnect call failed for %s: %s", mac, exc)

        self._connected_devices.pop(mac, None)
        self._free_adapters_of(mac)
        return True

    def _free_adapters_of(self, normalized_mac: str) -> None:
        """Mark every adapter recorded as carrying the device as free."""
        for path, occupant in self._adapter_connections.items():
            if occupant == normalized_mac:
                self._adapter_connections[path] = None

    def get_connected_devices(self) -> dict[str, DeviceInfo]:
        """Get all connected devices.

        Returns:
            Dictionary mapping MAC addresses to DeviceInfo
        """
        return self._connected_devices.copy()

    def get_device_by_mac(self, mac: str) -> DeviceInfo | None:
        """Get device info by MAC address.

        Args:
            mac: MAC address of the device

        Returns:
            DeviceInfo or None if not connected
        """
        return self._connected_devices.get(self._normalize_mac(mac))

    def get_device_by_name(self, name: str) -> DeviceInfo | None:
        """Get device info by name.

        Args:
            name: Name of the device

        Returns:
            DeviceInfo or None if not found
        """
        for device in self._connected_devices.values():
            if device.name and name.lower() in device.name.lower():
                return device
        return None

    def get_device_adapter_path(self, mac: str | None) -> str | None:
        """Return the adapter path mapped to the provided MAC if known."""

        if not mac:
            return None
        adapters = self._known_device_adapters(self._normalize_mac(mac))
        return adapters[0] if adapters else None
