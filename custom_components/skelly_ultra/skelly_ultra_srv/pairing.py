"""Pairing classic devices: the BlueZ agent, sudo pairing and adapter choice."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import os
import sys
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from dbus_fast import BusType
from dbus_fast.aio import MessageBus
from dbus_fast.errors import DBusError
from dbus_fast.service import ServiceInterface, method

from . import bluez, pair_cli
from .adapter_slots import AdapterSlots
from .bluez_client import BluezClient
from .bluez_discovery import run_discovery_call
from .classic_scanner import ClassicScanner

_LOGGER = logging.getLogger(__name__)

# How much longer than pair_cli's own limit a sudo pairing may take before
# it is stopped. The HA client's PAIRING_HTTP_MARGIN must cover
# PAIRING_OVERHEAD plus this.
SUDO_PAIRING_MARGIN = 15.0
# Longest discovery before pairing a device that isn't paired yet
PAIRING_DISCOVERY_TIME = 8.0
AGENT_PATH = "/org/bluez/agent_skelly"
_ADAPTERS_BUSY_ERROR = (
    "All Bluetooth adapters are currently connected to other devices. "
    "Disconnect one before pairing another speaker."
)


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


class Pairing:
    """Pairs and trusts devices, choosing the adapter for each.

    Runs pair_cli through sudo when the server isn't root.
    """

    def __init__(
        self,
        client: BluezClient,
        slots: AdapterSlots,
        scanner: ClassicScanner,
        *,
        describe_device: Callable[[str], str],
        drop_connection: Callable[[str], None],
    ) -> None:
        """Pair through client and slots, pausing scanner for sudo pairings.

        describe_device names a connected device for errors, and
        drop_connection forgets the link of a device that gets unpaired.
        """
        self._client = client
        self._slots = slots
        self._scanner = scanner
        self._describe_device = describe_device
        self._drop_connection = drop_connection

    async def pair(
        self,
        mac: str,
        pin: str,
        timeout: float = 30.0,
        *,
        adapter_path: str | None = None,
        preferred_adapter: str | None = None,
    ) -> bool:
        """Pair and trust a device; see _async_pair_and_trust_by_mac()."""
        async with self._slots.device_lock(mac.upper()), self._slots.pairing_lock:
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
        async with self._slots.device_lock(mac.upper()), self._slots.pairing_lock:
            await self.remove_bond(mac, adapter_path)
            return await self._async_pair_and_trust_with_takeover(
                mac, pin, adapter_path=adapter_path
            )

    async def remove_bond(self, mac: str, adapter_path: str) -> None:
        """Remove a device's bond on one adapter, so it can pair there again.

        Unlike _async_unpair_device, this removes the device object on the
        given adapter even if the device is known on other adapters too.

        Raises:
            RuntimeError: If BlueZ refuses to remove the device
        """
        normalized_mac = mac.upper()
        device_path = bluez.device_path(adapter_path, normalized_mac)
        adapter = await self._client.adapter(adapter_path)
        try:
            await adapter.call_remove_device(device_path)
        except DBusError as exc:
            raise RuntimeError(
                f"Failed to remove the bond of {mac} on "
                f"{bluez.describe_adapter(adapter_path)}: {exc}"
            ) from exc
        _LOGGER.info(
            "Removed the bond of %s on %s",
            normalized_mac,
            bluez.describe_adapter(adapter_path),
        )
        self._slots.forget(normalized_mac, adapter_path)
        self._slots.free(normalized_mac, adapter_path)

    async def _async_unpair_device(
        self, mac: str, adapter_path: str | None = None
    ) -> None:
        """Remove a paired device from BlueZ and clear internal mappings."""

        normalized_mac = mac.upper()
        device_path = await self._client.find_device_path(normalized_mac)
        if device_path is None:
            self._slots.forget(normalized_mac)
            return

        target_adapter = adapter_path
        if target_adapter is None:
            adapters = self._slots.known(normalized_mac)
            target_adapter = adapters[0] if adapters else None
        if target_adapter is None:
            self._slots.forget(normalized_mac)
            return

        try:
            adapter = await self._client.adapter(target_adapter)
        except RuntimeError:
            self._slots.forget(normalized_mac, target_adapter)
        else:
            # The object on the target adapter: RemoveDevice ignores another
            # adapter's (the device may be paired on several)
            with contextlib.suppress(DBusError):
                await adapter.call_remove_device(
                    bluez.device_path(target_adapter, normalized_mac)
                )

        self._slots.forget(normalized_mac, target_adapter)
        # Unpaired, it can't stay connected
        self._drop_connection(normalized_mac)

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
        normalized_mac = mac.upper()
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
                        bluez.describe_adapter(adapter),
                        other_mac,
                    )
                    self._slots.forget(other_mac, adapter)
        return paired

    def _select_pairing_adapter(
        self,
        normalized_mac: str,
        adapter_path: str | None,
        preferred_adapter: str | None,
        takeover: list[tuple[str, list[str]]] | None,
    ) -> str:
        """Choose the adapter to pair a device on."""
        reserved_adapters = self._slots.reserved_for_others(normalized_mac)

        target_adapter: str | None
        if adapter_path:
            if adapter_path not in self._slots.paths:
                raise RuntimeError(f"Adapter {adapter_path} is not available")
            occupant = self._slots.occupant(adapter_path)
            if occupant and occupant != normalized_mac:
                raise RuntimeError(
                    f"{bluez.describe_adapter(adapter_path)} is connected to "
                    f"{self._describe_device(occupant)}. Disconnect it before "
                    "pairing another speaker there."
                )
            if adapter_path in reserved_adapters:
                adapter_label = bluez.adapter_name(adapter_path)
                raise RuntimeError(
                    f"{adapter_label} ({adapter_path}) is reserved for another speaker. "
                    "Disconnect and unpair it before pairing a new device."
                )
            target_adapter = adapter_path
        else:
            candidate: str | None = None
            if preferred_adapter and preferred_adapter in self._slots.paths:
                if self._slots.available(preferred_adapter, normalized_mac):
                    candidate = preferred_adapter
                    reserving = self._slots.reserving(preferred_adapter, normalized_mac)
                    if reserving and takeover is not None:
                        # Idle devices give it up once the pairing succeeds
                        takeover.append((preferred_adapter, reserving))
                else:
                    _LOGGER.info(
                        "%s can't use %s like its BLE link: it is in use",
                        normalized_mac,
                        bluez.describe_adapter(preferred_adapter),
                    )
            if candidate is None:
                idle = self._slots.idle_known(normalized_mac)
                candidate = (
                    idle[0] if idle else self._slots.find_available(normalized_mac)
                )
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
        normalized_mac = mac.upper()
        await self._client.refresh_adapters()

        existing_adapter = await self._client.paired_adapter(normalized_mac)

        # Another device's connect may take the chosen adapter while this
        # waits for its lock: then choose again
        for _attempt in range(len(self._slots.paths) + 1):
            if takeover is not None:
                takeover.clear()
            target_adapter = self._select_pairing_adapter(
                normalized_mac, adapter_path, preferred_adapter, takeover
            )
            slot_lock = self._slots.adapter_lock(target_adapter)
            await slot_lock.acquire()
            if self._slots.occupant(target_adapter) in (
                None,
                normalized_mac,
            ):
                hold.callback(slot_lock.release)
                break
            slot_lock.release()
        else:
            raise RuntimeError(_ADAPTERS_BUSY_ERROR)

        adapter_label = bluez.adapter_name(target_adapter)
        if existing_adapter and existing_adapter != target_adapter:
            old_label = bluez.adapter_name(existing_adapter)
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

        agent_path = AGENT_PATH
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
            device_path = bluez.device_path(target_adapter, normalized_mac)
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
            try:
                await bluez.ensure_trusted(device_props)
            except DBusError as exc:
                _LOGGER.warning(
                    "Failed to set device %s as trusted: %s", normalized_mac, exc
                )

            _LOGGER.info(
                "Successfully paired and trusted device: %s on %s (%s)",
                normalized_mac,
                adapter_label,
                target_adapter,
            )
        except RuntimeError:
            # Already an error for the caller; DiscoveryTimeoutError is also a
            # TimeoutError (an OSError), which the next clause would wrap
            raise
        except (DBusError, OSError, TimeoutError) as exc:
            _LOGGER.exception("D-Bus pairing failed")
            raise RuntimeError("D-Bus pairing failed") from exc
        else:
            self._slots.remember(normalized_mac, target_adapter)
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
            bluez.describe_adapter(adapter_path),
            " ".join(command),
        )

        # Pause background scanner during sudo pairing to avoid discovery
        # conflicts. Counted like other pauses, so pairing during playback
        # or a BLE connect doesn't restart it early. Inside the try, so a
        # cancellation while stopping still resumes it.
        try:
            _LOGGER.debug("Pausing background scanner during sudo pairing")
            await self._scanner.pause()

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
            await self._scanner.resume()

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
            _, device_props = await self._client.device_interfaces(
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
                paired = await bluez.device_property(device_props, "Paired")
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
                        await bluez.ensure_trusted(device_props)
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
            self._slots.remember(normalized_mac, adapter_path)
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
            agent_manager = bluez.proxy_interface(proxy_obj, "org.bluez.AgentManager1")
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
            adapter = bluez.proxy_interface(proxy_obj, "org.bluez.Adapter1")
        except RuntimeError as exc:
            raise RuntimeError(
                f"Bluetooth adapter {adapter_label} is not available. "
                "Ensure Bluetooth hardware is available and enabled."
            ) from exc
        adapter_props = bluez.proxy_interface(
            proxy_obj, "org.freedesktop.DBus.Properties"
        )

        try:
            await bluez.power_on(bus, adapter_path)
        except (DBusError, TimeoutError) as exc:
            _LOGGER.warning(
                "Failed to power on adapter %s (%s) (may already be on): %s",
                adapter_label,
                adapter_path,
                str(exc) or type(exc).__name__,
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
        if objects is not None and bluez.variant_value(
            objects.get(device_path, {}).get(bluez.DEVICE_INTERFACE, {}).get("Paired")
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
        await run_discovery_call(adapter.call_start_discovery, run_if_abandoned=False)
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

        device_paths = [device.path for device in bluez.devices(objects)]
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
            return await bluez.managed_objects(bus)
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

        adapter = bluez.proxy_interface(proxy_obj, "org.bluez.Device1")
        adapter_props = bluez.proxy_interface(
            proxy_obj, "org.freedesktop.DBus.Properties"
        )
        _LOGGER.debug(
            "Got device object for path: %s on %s", device_path, adapter_label
        )
        return adapter, adapter_props

    async def _async_log_available_device_paths(self, bus: MessageBus) -> None:
        """Log available device paths to help debug discovery issues."""

        objects = await self._async_pairing_bus_objects(bus)
        if objects is None:
            return
        device_paths = [device.path for device in bluez.devices(objects)]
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

        adapter_label = bluez.adapter_name(adapter_path)

        try:
            paired = await bluez.device_property(device_props, "Paired")
        except DBusError as exc:
            _LOGGER.debug("Could not check paired status: %s", exc)
            return False

        if not paired:
            return False

        _LOGGER.info(
            "Device %s is already paired on %s (%s)",
            normalized_mac,
            adapter_label,
            adapter_path,
        )
        if await bluez.ensure_trusted(device_props):
            _LOGGER.info(
                "Device %s trusted on %s (%s)",
                normalized_mac,
                adapter_label,
                adapter_path,
            )
        self._slots.remember(normalized_mac, adapter_path)
        return True

    async def _async_pair_device(self, device: Any, timeout: float) -> None:
        """Run the BlueZ pair command with a timeout."""

        try:
            await asyncio.wait_for(device.call_pair(), timeout=timeout)
        except TimeoutError as exc:
            raise RuntimeError(f"Pairing timed out after {timeout} seconds") from exc
        except DBusError as exc:
            raise RuntimeError(f"Pairing failed: {exc}") from exc
