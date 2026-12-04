"""Bluetooth classic (audio) links to Skellys, through BlueZ and PipeWire.

BluetoothManager connects and disconnects devices and notices dropped
links; pairing (pairing.py), the adapter bookkeeping (adapter_slots.py),
BlueZ access (bluez_client.py) and the background scanner
(classic_scanner.py) are its parts.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any, NamedTuple

from dbus_fast import Message, MessageType
from dbus_fast.aio import MessageBus
from dbus_fast.errors import DBusError

from . import bluez
from .adapter_slots import AdapterSlots
from .bluez_client import BluezClient
from .classic_scanner import ClassicScanner
from .name_match import match_name
from .pairing import Pairing
from .pipewire_utils import resolve_bluez_output_node

_LOGGER = logging.getLogger(__name__)

# How long a connection may look stale before it is dropped, unless BlueZ
# reports it disconnected. PipeWire can briefly lose the nodes of healthy
# links, e.g. when another Bluetooth adapter is unplugged.
STALE_CONNECTION_GRACE = 15.0
# Stale checks further apart than this (e.g. while the scanner was paused
# for playback) don't count as one stale period
STALE_CHECK_MAX_GAP = 60.0
# D-Bus match rule for the signal BlueZ sends when a device's properties,
# such as Connected, change
_DEVICE_CHANGED_RULE = (
    "type='signal',sender='org.bluez',"
    "interface='org.freedesktop.DBus.Properties',"
    "member='PropertiesChanged',arg0='org.bluez.Device1'"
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


def _not_paired_error(mac: str, pin: str) -> RuntimeError:
    """Log and return the error for connecting a device that isn't paired."""
    error_msg = (
        f"Device {mac} is NOT paired. You must manually pair it first "
        f"(typically via bluetoothctl -> pair {mac} -> enter PIN: {pin} when prompted)"
    )
    _LOGGER.error(error_msg)
    return RuntimeError(error_msg)


class BluetoothManager:
    """Manager for Bluetooth classic device connections via dbus_fast."""

    def __init__(self, allow_scanner: bool = True) -> None:
        """Initialize the Bluetooth manager.

        Args:
            allow_scanner: Whether to allow background scanner (False for subprocess operations)
        """
        self._slots = AdapterSlots()
        self._bluez = BluezClient(self._slots)
        self._scanner = ClassicScanner(
            self._bluez, self._async_validate_connected_devices, allowed=allow_scanner
        )
        self._pairing = Pairing(
            self._bluez,
            self._slots,
            self._scanner,
            describe_device=self._describe_device,
            drop_connection=self._drop_connection,
        )
        # Upper-case MAC -> DeviceInfo
        self._connected_devices: dict[str, DeviceInfo] = {}
        # MAC -> (first, latest) check that found the connection stale
        self._stale_since: dict[str, tuple[float, float]] = {}
        # Awaited with a device's MAC once its tracked link has dropped
        self._on_link_lost: Callable[[str], Awaitable[None]] | None = None
        # Bus the link watch listens on, while it runs
        self._link_watch_bus: MessageBus | None = None
        self._link_lost_tasks: set[asyncio.Task] = set()

    def _drop_connection(self, mac: str) -> None:
        """Forget the device's link, e.g. because it was unpaired."""
        self._connected_devices.pop(mac, None)
        self._slots.free(mac)

    async def start_background_scanner(self) -> None:
        """Start background Bluetooth scanning to populate device cache."""
        await self._scanner.start()

    async def stop_background_scanner(self) -> None:
        """Stop background Bluetooth scanning."""
        await self._scanner.stop()

    async def pause_background_scanner(self) -> None:
        """Stop the background scanner until resume_background_scanner().

        Pauses are counted (playback and BLE connects can overlap), so each
        call needs one resume_background_scanner().
        """
        await self._scanner.pause()

    async def resume_background_scanner(self) -> None:
        """Restart the background scanner if pause_background_scanner() stopped it."""
        await self._scanner.resume()

    async def pair_and_trust_by_mac(
        self,
        mac: str,
        pin: str,
        timeout: float = 30.0,
        *,
        adapter_path: str | None = None,
        preferred_adapter: str | None = None,
    ) -> bool:
        """Pair and trust a device; see Pairing.pair()."""
        return await self._pairing.pair(
            mac,
            pin,
            timeout,
            adapter_path=adapter_path,
            preferred_adapter=preferred_adapter,
        )

    async def repair_stale_bond(self, mac: str, adapter_path: str, pin: str) -> bool:
        """Remove a device's stale bond on an adapter and pair it there again."""
        return await self._pairing.repair_stale_bond(mac, adapter_path, pin)

    def _describe_device(self, normalized_mac: str) -> str:
        """Return "Name (MAC)" for a connected device, else just the MAC."""
        info = self._connected_devices.get(normalized_mac)
        if info is not None and info.name:
            return f"{info.name} ({normalized_mac})"
        return normalized_mac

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
        bus = await self._bluez.bus()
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
        if connected is None or bluez.variant_value(connected):
            return
        for mac, info in self._connected_devices.items():
            if message.path == bluez.device_path(info.adapter_path, mac):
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
        async with self._slots.device_lock(mac):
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
        async with self._slots.device_lock(mac):
            info = self._connected_devices.get(mac)
            if info is None or info.adapter_path != adapter_path:
                return
            try:
                _, device_props = await self._bluez.device_interfaces(
                    mac, adapter_path=adapter_path, ensure_discovered=False
                )
                connected = bool(await bluez.device_property(device_props, "Connected"))
            except (RuntimeError, DBusError):
                # BlueZ removed the device object, or can't say: gone either way
                connected = False
            if connected:
                return
            _LOGGER.warning(
                "Live link to %s on %s dropped",
                mac,
                bluez.describe_adapter(adapter_path),
            )
            self._connected_devices.pop(mac, None)
            self._stale_since.pop(mac, None)
            self._slots.free(mac)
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

    async def _async_validate_connected_devices(self) -> None:
        """Ensure tracked connections remain active at both PipeWire and DBus levels.

        A link BlueZ still reports connected (or whose state can't be read)
        is only dropped once it has looked stale for STALE_CONNECTION_GRACE.
        """

        tracked = {mac.upper() for mac in self._connected_devices}
        for stale_mac in list(self._stale_since):
            if stale_mac not in tracked:
                del self._stale_since[stale_mac]

        for mac, info in list(self._connected_devices.items()):
            normalized_mac = mac.upper()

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
                _, device_props = await self._bluez.device_interfaces(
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
                        await bluez.device_property(device_props, "Connected")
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
        return await self._by_name(
            device_name,
            "pair",
            lambda mac: self.pair_and_trust_by_mac(
                mac,
                pin,
                timeout,
                adapter_path=adapter_path,
                preferred_adapter=preferred_adapter,
            ),
        )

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
        return await self._by_name(
            device_name,
            "connect",
            lambda mac: self.connect_by_mac(
                mac, pin, preferred_adapter=preferred_adapter
            ),
        )

    async def _by_name(
        self,
        device_name: str,
        action: str,
        by_mac: Callable[[str], Awaitable[bool]],
    ) -> tuple[bool, str | None]:
        """Look up the device's MAC by name, then run by_mac with it.

        action names what by_mac does, for logs ("pair", "connect"). Returns
        (success, the MAC if successful).
        """
        _LOGGER.info("Attempting to %s device by name: %s", action, device_name)
        try:
            mac_address = await self._scanner.mac_by_name(device_name)
            success = await by_mac(mac_address)
        except RuntimeError:
            # Already an error for the caller; DiscoveryTimeoutError is also a
            # TimeoutError (an OSError), which the next clause would wrap
            raise
        except (DBusError, OSError) as exc:
            _LOGGER.exception("Failed to %s by name", action)
            raise RuntimeError(f"Failed to {action} by name") from exc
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
        async with self._slots.device_lock(mac.upper()):
            return await self._async_connect_by_mac(
                mac, pin, preferred_adapter=preferred_adapter
            )

    async def _async_connect_by_mac(
        self, mac: str, pin: str, *, preferred_adapter: str | None = None
    ) -> bool:
        """Connect to a paired device; the caller holds the device's lock."""
        _LOGGER.info("Attempting to connect to device by MAC: %s", mac)
        normalized_mac = mac.upper()

        await self._bluez.refresh_adapters()
        if not self._slots.known(normalized_mac):
            await self._bluez.paired_adapter(normalized_mac)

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
                raise _not_paired_error(mac, pin)

            if preferred_adapter in ordered_candidates:
                ordered_candidates.remove(preferred_adapter)
                ordered_candidates.insert(0, preferred_adapter)
            adapter_path = ordered_candidates[0]
            async with self._slots.adapter_lock(adapter_path):
                if adapter_path not in self._slots.known(
                    normalized_mac
                ) or not self._slots.available(adapter_path, normalized_mac):
                    continue
                device, device_props = candidate_interfaces[adapter_path]
                return await self._async_connect_on_adapter(
                    normalized_mac, mac, pin, adapter_path, device, device_props
                )
        raise RuntimeError(
            f"Could not get an adapter for {mac}: the adapters it is paired on "
            "kept changing; try connecting again"
        )

    async def _async_get_paired_adapter_interfaces(
        self, normalized_mac: str
    ) -> tuple[list[str], dict[str, tuple[Any, Any]]]:
        """Return adapters and cached interfaces for paired-but-idle adapters."""

        ordered: list[str] = []
        interfaces: dict[str, tuple[Any, Any]] = {}
        for adapter_path in self._slots.idle_known(normalized_mac):
            try:
                interface_pair = await self._bluez.device_interfaces(
                    normalized_mac,
                    adapter_path=adapter_path,
                    ensure_discovered=False,
                )
            except RuntimeError as exc:
                adapter_label = bluez.adapter_name(adapter_path)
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

    async def _async_confirm_existing_connection(
        self,
        normalized_mac: str,
        mac: str,
    ) -> bool:
        """Return True if the device is already connected via a known adapter."""

        existing_connection = self._slots.connected_adapter(normalized_mac)
        if not existing_connection:
            return False

        adapter_display = bluez.describe_adapter(existing_connection)
        try:
            _, device_props = await self._bluez.device_interfaces(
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
            self._slots.free(normalized_mac)
            return False

        try:
            already_connected = await bluez.device_property(device_props, "Connected")
        except DBusError as exc:
            _LOGGER.debug("Failed to read Connected state for %s: %s", mac, exc)
            already_connected = False

        if not already_connected:
            self._slots.free(normalized_mac)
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
        adapter_display = bluez.describe_adapter(adapter_path)

        try:
            paired = await bluez.device_property(device_props, "Paired")
        except DBusError as exc:
            raise RuntimeError(
                f"Failed to determine paired state for {mac}: {exc}"
            ) from exc

        if not paired:
            raise _not_paired_error(mac, pin)

        already_connected = False
        try:
            already_connected = await bluez.device_property(device_props, "Connected")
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
            if await bluez.ensure_trusted(device_props):
                _LOGGER.debug("Trusted device %s", mac)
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
                connected = await bluez.device_property(device_props, "Connected")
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
        adapter_display = bluez.describe_adapter(adapter_path)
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

        self._slots.occupy(adapter_path, normalized_mac)
        # A new connection starts with a clean record
        self._stale_since.pop(normalized_mac, None)

        device_name: str | None = None
        try:
            device_name = await bluez.device_property(device_props, "Name")
        except DBusError as exc:
            _LOGGER.debug("Failed to read device name for %s: %s", mac, exc)

        self._connected_devices[normalized_mac] = DeviceInfo(
            name=device_name,
            mac=normalized_mac,
            adapter_path=adapter_path,
            pipewire_node=pipewire_node,
        )
        return device_name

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

        normalized_mac = mac.upper()
        async with self._slots.device_lock(normalized_mac):
            return await self._async_disconnect(normalized_mac)

    async def _async_disconnect(self, mac: str) -> bool:
        """Disconnect one device; the caller holds the device's lock."""
        device_info = self._connected_devices.get(mac)

        if device_info is None:
            _LOGGER.info("Device %s not in connected list", mac)
            self._slots.free(mac)
            return True

        _LOGGER.info("Disconnecting device: %s", mac)

        # BlueZ has a device object on every adapter that has seen the
        # device; only the one on the adapter it is connected on can end the
        # link (Disconnect on another one does nothing)
        try:
            device, _ = await self._bluez.device_interfaces(
                mac, adapter_path=device_info.adapter_path, ensure_discovered=False
            )
        except RuntimeError:
            _LOGGER.info("Device %s unknown to BlueZ, assuming disconnected", mac)
            self._connected_devices.pop(mac, None)
            self._slots.free(mac)
            return True

        try:
            await device.call_disconnect()
            _LOGGER.info("Successfully disconnected device: %s", mac)
        except DBusError as exc:
            _LOGGER.debug("Disconnect call failed for %s: %s", mac, exc)

        self._connected_devices.pop(mac, None)
        self._slots.free(mac)
        return True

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
        return self._connected_devices.get(mac.upper())

    def get_devices_by_name(self, name: str) -> list[DeviceInfo]:
        """Return the connected devices with this name (see match_name).

        More than one means the name is ambiguous.
        """
        return match_name(
            name, ((device.name, device) for device in self._connected_devices.values())
        )

    def get_device_by_name(self, name: str) -> DeviceInfo | None:
        """Return the one connected device with this name, if exactly one has it."""
        devices = self.get_devices_by_name(name)
        return devices[0] if len(devices) == 1 else None

    def get_device_adapter_path(self, mac: str | None) -> str | None:
        """Return the adapter path mapped to the provided MAC if known."""

        if not mac:
            return None
        adapters = self._slots.known(mac.upper())
        return adapters[0] if adapters else None
