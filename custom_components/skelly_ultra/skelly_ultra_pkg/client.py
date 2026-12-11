"""SkellyClient: high-level async client wrapping Bleak, using commands and parser modules."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
import contextlib
import logging
from typing import Any

import aiohttp
from bleak import BleakClient, BleakScanner

from . import commands, parser
from .events import ConnectionLostError, EventDispatcher, EventStream

logger = logging.getLogger(__name__)

# Consecutive REST errors (server unreachable) after which the notification
# poll loop gives up on its proxy session and reports a drop.
PROXY_POLL_ERROR_LIMIT = 3

# Seconds a pairing request may take beyond its own timeout. The REST
# server allows a sudo pairing timeout + 45 s, so this must be more.
PAIRING_HTTP_MARGIN = 60

# Seconds a connect request may take beyond its own timeout. The REST server
# runs one pairing or connect per Bluetooth adapter, so a connect may first
# wait behind another Skelly's pairing (30 s pairing timeout + 45 s) or
# connect on the same adapter.
CONNECT_HTTP_MARGIN = 90


__all__ = ["ConnectionLostError", "SkellyClient"]


def _is_proxy_session_lost(error: str) -> bool:
    """Check whether a REST BLE proxy error means our session is gone.

    "disconnected": the server's BLE link to the device dropped.
    "invalid session_id" / "not found": the server no longer knows the session
    (e.g. it restarted, or cleaned up the session as idle).
    """
    error = error.lower()
    return any(
        s in error for s in ("disconnected", "invalid session_id", "not found")
    )


class LiveModeDeviceTakenError(RuntimeError):
    """The classic BT device found by live name belongs to another Skelly."""


def _is_bluez_backend(client: BleakClient) -> bool:
    """Check whether a connected BleakClient is using the BlueZ backend.

    BlueZ requires an explicit MTU acquisition workaround (see get_mtu_size
    and connect) that other backends don't need.
    """
    return hasattr(client, "_backend") and "bluez" in type(
        client._backend  # noqa: SLF001
    ).__module__.lower()


class SkellyClient:
    def __init__(
        self,
        address: str | None = None,
        name_filter: str = "Animated Skelly",
        server_url: str = "http://localhost:8765",
        use_ble_proxy: bool = False,
        session: aiohttp.ClientSession | None = None,
    ) -> None:
        """Set up the client; nothing connects yet.

        session is the HTTP session for the REST server (in Home Assistant,
        its shared one). It is used as is and never closed here. Without
        one, the client makes its own and closes it in disconnect().
        """
        self.address = address
        self.name_filter = name_filter
        self.server_url = server_url
        self.use_ble_proxy = use_ble_proxy
        self._client: BleakClient | None = None
        self._live_mode_client_address: str | None = None
        # The classic BT MAC live mode connected to before (see
        # set_live_mode_mac_memory). Live names aren't unique: two Skellys
        # can share one, so the MAC is tried first.
        self._remembered_live_mac: str | None = None
        self._live_mac_taken: Callable[[str, str | None], str | None] | None = None
        self._save_live_mac: Callable[[str | None], None] | None = None
        # The MAC found by name while live mode connects to it, so another
        # Skelly connecting at the same time doesn't take it too
        self._pending_live_mac: str | None = None
        self._notification_handler: Callable[[Any, bytes], None] = (
            parser.handle_notification
        )
        self._parsed_handler: Callable[[Any, Any], None] | None = None
        self._disconnected_handler: Callable[[], None] | None = None
        self._reconnect_handler: Callable[[], Awaitable[bool]] | None = None
        # Parsed notifications go to whoever waits for them (see events.py)
        self._events = EventDispatcher()
        # Set when the current connection is lost; replaced once each new
        # connection is up, so waiters can tell a drop of their connection from
        # a later one.
        self._connection_lost = asyncio.Event()
        self._rest_session: aiohttp.ClientSession | None = session
        self._owns_rest_session = session is None
        # BLE proxy mode tracking
        self._ble_session_id: str | None = None
        self._polling_task: asyncio.Task | None = None
        self._ble_proxy_mtu: int | None = None
        # Proxy sessions dropped while the server was unreachable; the server
        # may still hold them (and the BLE link), so they are closed before
        # the next connect.
        self._stale_proxy_sessions: list[str] = []

    def register_notification_handler(
        self,
        handler: Callable[[Any, bytes], None],
    ) -> None:
        self._notification_handler = handler

    def register_parsed_notification_handler(
        self,
        handler: Callable[[Any, Any], None],
    ) -> None:
        self._parsed_handler = handler

    def register_disconnected_handler(
        self,
        handler: Callable[[], None],
    ) -> None:
        """Register a callback for when the BLE link drops unexpectedly.

        Not called for disconnects requested through disconnect().
        """
        self._disconnected_handler = handler

    def register_reconnect_handler(
        self,
        handler: Callable[[], Awaitable[bool]],
    ) -> None:
        """Register a coroutine that restores the connection after a drop.

        send_command awaits it once when it finds the connection gone, then
        retries. It should return True once connected, and False when it
        can't (or won't) reconnect. Without one, send_command raises "Not
        connected", and proxy mode reconnects through _connect_via_proxy.
        """
        self._reconnect_handler = handler

    async def _try_reconnect(self) -> bool:
        """Ask the reconnect handler to restore the connection."""
        if self._reconnect_handler is None:
            if self.use_ble_proxy:
                return await self._connect_via_proxy(timeout=10.0)
            return False
        try:
            ok = await self._reconnect_handler()
        except Exception:
            logger.exception("Error in reconnect handler")
            return False
        return bool(ok) and self.is_connected

    def handle_ble_disconnect(self, client: BleakClient) -> None:
        """Disconnected callback to pass to BleakClient / establish_connection.

        Ignores callbacks from clients we no longer own (e.g. after disconnect()
        or a reconnect replaced the client).
        """
        if client is not self._client:
            return
        if self._connection_lost.is_set():
            # Already handled, e.g. by send_command after a failed write.
            return

        logger.warning("BLE connection to Skelly device lost")
        self._discard_pending_events()
        self._notify_disconnected()

    def _discard_pending_events(self) -> None:
        """Drop buffered replies and wake anyone waiting for one.

        Replies to queries sent on a lost connection will never arrive, and
        any already received must not be taken for replies on the next one.
        """
        self._connection_lost.set()
        self._events.clear()

    def _notify_disconnected(self) -> None:
        """Call the registered disconnected handler, if any."""
        if self._disconnected_handler:
            try:
                self._disconnected_handler()
            except Exception:
                logger.exception("Error in disconnected handler")

    def subscribe(
        self, predicate: Callable[[Any], bool]
    ) -> contextlib.AbstractContextManager[EventStream]:
        """Collect the device's events matching predicate, until the block ends.

        Use as a context manager, entered before sending the command whose
        replies are wanted.
        """
        return self._events.subscribe(predicate)

    def add_event_listener(self, listener: Callable[[Any], None]) -> Callable[[], None]:
        """Call listener(event) for each parsed event; returns a remover.

        For events nobody asked for, e.g. parser.PlaybackEvent when playback
        starts or ends on the device. The listener must not block.
        """
        return self._events.add_listener(listener)

    def _handle_parsed_event(self, sender: Any, parsed: Any) -> None:
        """Hand a parsed notification to its waiters and listeners."""
        self._events.dispatch(parsed)
        if self._parsed_handler:
            with contextlib.suppress(Exception):
                self._parsed_handler(sender, parsed)

    @property
    def is_connected(self) -> bool:
        """Check if the BLE client is currently connected.

        Returns:
            True if the underlying BleakClient is connected, False otherwise.
            In proxy mode, returns True if a BLE session exists.
        """
        if self.use_ble_proxy:
            return self._ble_session_id is not None
        return self._client is not None and getattr(self._client, "is_connected", False)

    async def connect(
        self,
        timeout: float = 10.0,
        client: BleakClient | None = None,
    ) -> bool:
        """Connect logic separated from notification registration.

        Args:
            timeout: discovery timeout when no client/address provided.
            client: optional already-constructed BleakClient (connected or not).

        Behavior:
            - If use_ble_proxy is True, connects via REST server proxy.
            - If `client` is provided and is connected, use it and optionally start notifications.
            - If `client` is provided but not connected, attempt to connect it.
            - If `self.address` is set and no client passed, find device by address.
            - Otherwise, perform discovery using BleakScanner and pick by `name_filter`.
        """
        # Use BLE proxy mode if enabled
        if self.use_ble_proxy:
            return await self._connect_via_proxy(timeout=timeout)

        device = None

        # If an explicit BleakClient was provided, prefer it.
        if client is not None:
            # use the provided client directly
            self._client = client
            try:
                if not self.is_connected:
                    await self._client.connect()
            except Exception:
                # failed to connect provided client
                return False
        else:
            # No client passed; perform discovery by address or name
            if self.address and self.address != "None":
                device = await BleakScanner.find_device_by_address(self.address)
            else:
                devices = await BleakScanner.discover(timeout=timeout)
                for d in devices:
                    if d.name and self.name_filter.lower() in d.name.lower():
                        device = d
                        break

            if not device:
                return False

            self._client = BleakClient(
                device, disconnected_callback=self.handle_ble_disconnect
            )
            try:
                await self._client.connect()
            except Exception:
                return False

        # At this point, self._client should be set and connected
        if self.is_connected:
            # Initialize MTU to prevent warning on first access
            # For BlueZ backend, set a temporary value that will be replaced by _acquire_mtu()
            if (
                _is_bluez_backend(self._client)
                and hasattr(self._client._backend, "_mtu_size")  # noqa: SLF001
                and self._client._backend._mtu_size is None  # noqa: SLF001
            ):
                self._client._backend._mtu_size = 23  # noqa: SLF001
                logger.debug("Initialized MTU to default value to prevent warning")

            # Only now, once the link is up: a late disconnect callback from a
            # previous or failed client must not mark this connection as lost.
            self._connection_lost = asyncio.Event()
            await self._start_notifications()
            return True
        return False

    async def _start_notifications(self) -> None:
        """Register the notification callback on an already-connected client.

        This can be called directly by an integration that manages the BleakClient
        connection itself (e.g. Home Assistant's BLE stack). It is safe to call
        multiple times; redundant registrations are ignored.
        """
        if not self.is_connected:
            raise RuntimeError("Client not connected")

        def _notif_cb(sender, data):
            try:
                if self._notification_handler:
                    self._notification_handler(sender, data)
            except Exception:
                pass
            try:
                parsed = parser.parse_notification(sender, data)
                if parsed is not None:
                    self._handle_parsed_event(sender, parsed)
            except Exception:
                # e.g. a frame too short to parse; seen before, so not an error
                logger.debug(
                    "Couldn't handle notification %s", data.hex(), exc_info=True
                )

        try:
            await self._client.start_notify(commands.NOTIFY_UUID, _notif_cb)
        except Exception:
            # swallow notify registration errors; higher-level code can call again
            logger.exception("Failed to start notifications")

    async def disconnect(self) -> None:
        # Fail any pending queries now rather than letting them time out.
        self._discard_pending_events()

        # Stop polling task if running
        if self._polling_task and not self._polling_task.done():
            self._polling_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._polling_task
            self._polling_task = None

        # Disconnect BLE proxy session if active
        if self.use_ble_proxy and self._ble_session_id:
            try:
                session = self._get_rest_session()
                async with session.post(
                    f"{self.server_url}/ble/disconnect",
                    json={"session_id": self._ble_session_id},
                    timeout=aiohttp.ClientTimeout(total=5.0),
                ) as resp:
                    data = await resp.json()
                    if data.get("success"):
                        logger.info(
                            "Disconnected BLE proxy session %s",
                            self._ble_session_id,
                        )
                    else:
                        logger.warning(
                            "BLE proxy disconnect reported failure: %s",
                            data,
                        )
            except Exception:
                logger.exception("Failed to disconnect BLE proxy session")
            finally:
                self._ble_session_id = None
                self._ble_proxy_mtu = None

        if self.use_ble_proxy:
            await self._close_stale_proxy_sessions()

        # Disconnect direct BLE client if active. Clear self._client first so
        # handle_ble_disconnect ignores this intentional disconnect.
        if self._client:
            client = self._client
            self._client = None
            with contextlib.suppress(Exception):
                await client.stop_notify(commands.NOTIFY_UUID)
            with contextlib.suppress(Exception):
                await client.disconnect()

        # Close the REST session if it is our own
        if self._owns_rest_session and self._rest_session:
            with contextlib.suppress(Exception):
                await self._rest_session.close()
            self._rest_session = None

    def _get_rest_session(self) -> aiohttp.ClientSession:
        """Return the REST session: the one passed in, or our own.

        One persistent session, not one per request, which prevents premature
        disconnection warnings from the server.
        """
        if not self._owns_rest_session:
            return self._rest_session
        if self._rest_session is None or self._rest_session.closed:
            self._rest_session = aiohttp.ClientSession()
        return self._rest_session

    async def get_mtu_size(self) -> int | None:
        """Get the BLE MTU size if available.

        Returns:
            MTU size in bytes, or None if not available.

        Notes:
            In direct BLE mode: Available in Bleak 0.19.0+. Returns None if
            client is not connected or MTU information is unavailable.
            In proxy mode: Returns MTU size provided by the REST server during
            connection, or None if not available.
        """
        # In proxy mode, return the stored MTU from connection
        if self.use_ble_proxy:
            return self._ble_proxy_mtu

        # In direct BLE mode, query the client
        try:
            if self._client and hasattr(self._client, "mtu_size"):
                # Workaround for BlueZ backend: acquire MTU to get actual value
                if _is_bluez_backend(self._client):
                    # Workaround for BlueZ: _acquire_mtu() must be called to get actual MTU
                    # instead of the default value (23). Only call it once.
                    backend = self._client._backend  # noqa: SLF001
                    try:
                        # Check if MTU hasn't been properly acquired yet
                        # (_mtu_size is None or still at default value of 23)
                        if hasattr(backend, "_mtu_size") and (
                            backend._mtu_size is None or backend._mtu_size == 23
                        ):  # noqa: SLF001
                            # _acquire_mtu() requires services to be resolved first
                            # If services aren't ready, this will raise AssertionError
                            if self._client.services is None:
                                logger.debug("Resolving services before acquiring MTU")
                                await self._client.get_services()

                            # Acquire MTU to set _mtu_size to actual value
                            await backend._acquire_mtu()  # noqa: SLF001
                            logger.debug("Acquired MTU: %d", backend._mtu_size)  # noqa: SLF001
                    except AssertionError:
                        logger.debug("Cannot acquire MTU: services not available")
                    except Exception as e:
                        logger.debug("Could not acquire MTU: %s", e)

                # Return the MTU value (either acquired or default)
                return self._client.mtu_size
        except (AttributeError, TypeError):
            pass
        return None

    async def disconnect_live_mode(self) -> None:
        """Disconnect the separate classic (live-mode) client via REST server."""
        if not self._live_mode_client_address:
            logger.debug("No live mode device connected to disconnect")
            return

        try:
            session = self._get_rest_session()
            async with session.post(
                f"{self.server_url}/classic/disconnect",
                json={"mac": self._live_mode_client_address},
                timeout=aiohttp.ClientTimeout(total=10.0),
            ) as resp:
                data = await resp.json()
                if data.get("success"):
                    logger.info(
                        "Successfully disconnected live mode device %s via REST server",
                        self._live_mode_client_address,
                    )
                    self._live_mode_client_address = None
                else:
                    logger.warning("REST server reported disconnect failure: %s", data)
        except Exception:
            logger.exception("Failed to disconnect via REST server")
            # Clear the address anyway since we can't reliably maintain state
            self._live_mode_client_address = None

    async def play_audio_live_mode(
        self,
        file_data: bytes,
        filename: str = "audio.wav",
        mac: str | None = None,
        content_type: str = "audio/wav",
    ) -> dict[str, Any]:
        """Play audio file via REST server to classic BT device.

        Args:
            file_data: Audio file data as bytes.
            filename: Name of the file (for logging/identification). Its
                extension should match the audio format of file_data.
            mac: Optional MAC address target. If None, uses the stored live_mode_client_address.
            content_type: MIME type of file_data.

        Returns:
            Response data dict with 'success', 'error', 'is_playing', etc.

        Raises:
            RuntimeError: If no live mode device is connected.
            aiohttp.ClientError: On REST server communication errors.
        """
        if not mac and not self._live_mode_client_address:
            raise RuntimeError("No live mode device connected")

        # Use stored address if no mac specified
        target_mac = mac or self._live_mode_client_address

        try:
            # Create multipart form data
            data = aiohttp.FormData()
            data.add_field(
                "file",
                file_data,
                filename=filename,
                content_type=content_type,
            )
            if target_mac:
                data.add_field("mac", target_mac)

            session = self._get_rest_session()
            async with session.post(
                f"{self.server_url}/classic/play",
                data=data,
                timeout=aiohttp.ClientTimeout(total=30.0),
            ) as resp:
                return await resp.json()
        except aiohttp.ClientError:
            logger.exception("REST server communication error during play")
            raise
        except Exception:
            logger.exception("Unexpected error during play request")
            raise

    async def stop_audio_live_mode(self, mac: str | None = None) -> dict[str, Any]:
        """Stop audio playback via REST server.

        Args:
            mac: Optional specific MAC address to stop. If None, stops all playback.

        Returns:
            Response data dict with 'success', 'error', etc.

        Raises:
            aiohttp.ClientError: On REST server communication errors.
        """
        try:
            request_body = {}
            if mac:
                request_body["mac"] = mac

            session = self._get_rest_session()
            async with session.post(
                f"{self.server_url}/classic/stop",
                json=request_body if request_body else None,
                timeout=aiohttp.ClientTimeout(total=5.0),
            ) as resp:
                return await resp.json()
        except aiohttp.ClientError:
            logger.exception("REST server communication error during stop")
            raise
        except Exception:
            logger.exception("Unexpected error during stop request")
            raise

    async def get_audio_status_live_mode(self) -> dict[str, Any]:
        """Get current audio playback status via REST server.

        Returns:
            Status data dict with 'bluetooth' and 'audio' keys containing
            device and playback session information.

        Raises:
            aiohttp.ClientError: On REST server communication errors.
        """
        try:
            session = self._get_rest_session()
            async with session.get(
                f"{self.server_url}/classic/status",
                timeout=aiohttp.ClientTimeout(total=5.0),
            ) as resp:
                return await resp.json()
        except aiohttp.ClientError:
            logger.exception("REST server communication error during status check")
            raise
        except Exception:
            logger.exception("Unexpected error during status request")
            raise

    async def get_link_quality(self, address: str) -> list[dict[str, Any]]:
        """Get RSSI/TX power of the REST server's links to a device.

        Covers both the BLE link (proxy mode) and the classic live-mode link.
        Each link dict has adapter, transport ("le" or "bredr"), rssi,
        tx_power and max_tx_power; it's empty if the server has no link to
        the address.

        Raises:
            aiohttp.ClientError: On REST server communication errors,
                including error responses (e.g. 403 when the server lacks
                permission to read link quality).
        """
        session = self._get_rest_session()
        async with session.get(
            f"{self.server_url}/link_quality",
            params={"address": address},
            timeout=aiohttp.ClientTimeout(total=5.0),
        ) as resp:
            resp.raise_for_status()
            data = await resp.json()
            return data.get("links", [])

    @property
    def client(self) -> BleakClient | None:
        return self._client

    @property
    def live_mode_client_address(self) -> str | None:
        """Return the MAC address of the connected classic BT device."""
        return self._live_mode_client_address

    async def _post_send_command(self, cmd_bytes: bytes) -> dict[str, Any]:
        """POST a command to the REST server's BLE proxy send_command endpoint."""
        session = self._get_rest_session()
        async with session.post(
            f"{self.server_url}/ble/send_command",
            json={
                "session_id": self._ble_session_id,
                "command": cmd_bytes.hex(),
            },
            timeout=aiohttp.ClientTimeout(total=5.0),
        ) as resp:
            return await resp.json()

    async def send_command(self, cmd_bytes: bytes) -> None:
        # A command issued right after a drop reconnects first instead of
        # failing until the next coordinator poll reconnects.
        if not self.is_connected and (
            self._reconnect_handler is None or not await self._try_reconnect()
        ):
            raise RuntimeError("Not connected")

        # Log raw outgoing bytes as a space-separated hex string for debugging
        try:
            raw_hex = " ".join(f"{b:02X}" for b in cmd_bytes)
        except Exception:
            raw_hex = cmd_bytes.hex().upper()
        logger.debug("[RAW SEND] (%d bytes): %s", len(cmd_bytes), raw_hex)

        # Route via BLE proxy if enabled
        if self.use_ble_proxy:
            if not self._ble_session_id:
                raise RuntimeError("BLE proxy session not established")

            # The session this command is sent on; another caller may replace
            # it while the request is in flight.
            session_id = self._ble_session_id
            try:
                data = await self._post_send_command(cmd_bytes)
                if not data.get("success"):
                    error = data.get("error", "unknown")
                    # Check if the device disconnected or the session is gone -
                    # attempt reconnection once
                    if _is_proxy_session_lost(error):
                        if self._ble_session_id == session_id:
                            logger.warning(
                                "BLE proxy session lost (%s), attempting automatic reconnection",
                                error,
                            )
                            # Clear old session
                            self._ble_session_id = None
                            if self._polling_task and not self._polling_task.done():
                                self._polling_task.cancel()
                            self._discard_pending_events()
                            # Report the drop, so entities go unavailable and
                            # are refreshed from the device after the
                            # reconnect (the device may have restarted).
                            self._notify_disconnected()

                        # Try to reconnect (returns right away if another
                        # caller already replaced the session)
                        if await self._try_reconnect():
                            logger.info(
                                "Reconnected successfully, retrying command",
                            )
                            # Retry the command once after reconnection
                            retry_data = await self._post_send_command(cmd_bytes)
                            if not retry_data.get("success"):
                                raise RuntimeError(
                                    f"BLE proxy send failed after reconnect: {retry_data.get('error', 'unknown')}",
                                )
                            return  # Command succeeded after reconnection
                        logger.error("Failed to reconnect to BLE device")

                    raise RuntimeError(f"BLE proxy send failed: {error}")
            except aiohttp.ClientError as err:
                logger.exception("BLE proxy communication error during send_command")
                raise RuntimeError(f"BLE proxy communication error: {err}") from err
        else:
            # Direct BLE write
            if not self._client:
                raise RuntimeError("BLE client not connected")
            client = self._client
            try:
                await client.write_gatt_char(commands.WRITE_UUID, cmd_bytes)
            except Exception:
                # The link can drop before bleak's disconnected callback has
                # run. Report the drop now and reconnect once, like proxy
                # mode does for a lost session.
                if client.is_connected or client is not self._client:
                    raise
                self.handle_ble_disconnect(client)
                if not await self._try_reconnect():
                    raise
                logger.info("Reconnected after a failed write, retrying command")
                await self._client.write_gatt_char(commands.WRITE_UUID, cmd_bytes)

    # convenience wrappers
    async def enable_classic_bt(self) -> None:
        await self.send_command(commands.enable_classic_bt())

    async def set_pin_and_name(
        self, pin: str, name: str, wifi_password: str | None = None
    ) -> None:
        """Set the classic Bluetooth (live mode) PIN and name (FB).

        See commands.set_pin_and_name. The device sends no reply.
        """
        await self.send_command(commands.set_pin_and_name(pin, name, wifi_password))

    async def query_live_mode(self) -> None:
        await self.send_command(commands.query_live_mode())

    async def query_file_order(self) -> None:
        await self.send_command(commands.query_file_order())

    async def query_volume(self) -> None:
        await self.send_command(commands.query_volume())

    async def query_live_name(self) -> None:
        await self.send_command(commands.query_live_name())

    async def query_version(self) -> None:
        await self.send_command(commands.query_version())

    async def query_capacity(self) -> None:
        await self.send_command(commands.query_capacity())

    async def query_device_params(self) -> None:
        await self.send_command(commands.query_device_params())

    async def query_file_list(self) -> None:
        await self.send_command(commands.query_file_list())

    async def set_volume(self, vol: int) -> None:
        await self.send_command(commands.set_volume(vol))

    async def play(self) -> None:
        await self.send_command(commands.play())

    async def pause(self) -> None:
        await self.send_command(commands.pause())

    async def play_file(self, file_index: int) -> None:
        await self.send_command(commands.play_file(file_index))

    async def stop_file(self, file_index: int) -> None:
        await self.send_command(commands.stop_file(file_index))

    # RGB / light convenience wrappers
    async def set_all_lights(
        self,
        lights: Sequence[parser.LightInfo],
        cluster: int = 0,
        scene: int = 0,
    ) -> None:
        """F1: every light channel and the scene in one write.

        Only for firmware with the set_all_lights capability.
        """
        await self.send_command(commands.set_all_lights(lights, cluster, scene))

    async def set_light_rgb(
        self,
        channel: int,
        r: int,
        g: int,
        b: int,
        color_cycle: int = 0,
        cluster: int = 0,
        name: str = "",
    ) -> None:
        await self.send_command(
            commands.set_light_rgb(channel, r, g, b, color_cycle, cluster, name),
        )

    async def set_light_brightness(
        self,
        channel: int,
        brightness: int,
        cluster: int = 0,
        name: str = "",
    ) -> None:
        await self.send_command(
            commands.set_light_brightness(channel, brightness, cluster, name),
        )

    async def set_light_mode(
        self,
        channel: int,
        mode: int,
        cluster: int = 0,
        name: str = "",
    ) -> None:
        await self.send_command(commands.set_light_mode(channel, mode, cluster, name))

    async def set_light_speed(
        self,
        channel: int,
        speed: int,
        cluster: int = 0,
        name: str = "",
    ) -> None:
        await self.send_command(commands.set_light_speed(channel, speed, cluster, name))

    async def set_movement_action(
        self, action: int, cluster: int = 0, name: str = ""
    ) -> None:
        """Set movement action bitfield.

        Action is a bitfield where bit 0 = head, bit 1 = arm, bit 2 = torso.
        If a bit is set, movement for that body part is enabled, otherwise disabled.
        Value of 255 enables all (head+arm+torso).
        """
        await self.send_command(commands.set_movement_action(action, cluster, name))

    async def select_rgb_channel(self, channel: int) -> None:
        await self.send_command(commands.select_rgb_channel(channel))

    async def set_eye_icon(self, icon: int, cluster: int = 0, name: str = "") -> None:
        await self.send_command(commands.set_eye_icon(icon, cluster, name))

    # File transfer convenience wrappers
    async def start_send_data(self, size: int, chunk_count: int, filename: str) -> None:
        await self.send_command(commands.start_send_data(size, chunk_count, filename))

    async def send_data_chunk(self, index: int, data: bytes) -> None:
        await self.send_command(commands.send_data_chunk(index, data))

    async def end_send_data(self) -> None:
        await self.send_command(commands.end_send_data())

    async def confirm_file(self, filename: str) -> None:
        await self.send_command(commands.confirm_file(filename))

    async def cancel_send(self) -> None:
        await self.send_command(commands.cancel_send())

    async def delete_file(self, file_index: int, cluster: int) -> None:
        await self.send_command(commands.delete_file(file_index, cluster))

    async def delete_file_with_confirmation(
        self,
        file_index: int,
        cluster: int,
        timeout: float = 5.0,
    ) -> bool:
        """Delete a file and wait for confirmation from the device.

        Sends a delete command and waits for a DeleteFileEvent response.

        Args:
            file_index: Index of the file to delete
            cluster: Cluster value of the file to delete
            timeout: Maximum time to wait for delete confirmation (default 5 seconds)

        Returns:
            True if the delete was successful, False otherwise

        Raises:
            TimeoutError: If no confirmation is received within the timeout period
        """
        ev = await self._request(
            commands.delete_file(file_index, cluster), parser.DeleteFileEvent, timeout
        )
        return ev.success

    async def format_device(self, timeout: float = 30.0) -> bool:
        """Format the device's storage and wait for it to report the result.

        See commands.format_device for what a format does. Returns True if
        the device reports it done.

        Raises:
            TimeoutError: If no result arrives within the timeout
            ConnectionLostError: If the connection drops while waiting
        """
        ev = await self._request(commands.format_device(), parser.FormatEvent, timeout)
        return ev.result == 0

    async def get_file_list(self, timeout: float = 10.0) -> list[parser.FileInfoEvent]:
        """Query list of files and await all FileInfoEvents from the device.

        The device responds with multiple FileInfoEvent notifications. The first
        event's total_files field indicates how many events will be sent in total.
        This function collects all events with a timeout.

        Args:
            timeout: Maximum time to wait for all file info events (default 10 seconds)

        Returns:
            List of FileInfoEvent objects received from the device

        Only file info that arrives after the query is sent counts. A file
        reported twice is counted once, its later report winning, and a report
        with a different total (a late reply to an earlier read that timed
        out, or the files changed) starts the count over, so the list has each
        file once.

        Raises:
            TimeoutError: If not all events are received within the timeout period
        """
        loop = asyncio.get_running_loop()
        # By file_index, in the order first reported
        by_index: dict[int, parser.FileInfoEvent] = {}
        expected_count = None

        async with self._events.reply_lock(parser.FileInfoEvent):
            with self.subscribe(
                lambda e: isinstance(e, parser.FileInfoEvent)
            ) as stream:
                await self.query_file_list()
                # Like _request: the time counts from the query, and a
                # reconnect while sending gives a new connection_lost
                deadline = loop.time() + timeout
                connection_lost = self._connection_lost
                while expected_count is None or len(by_index) < expected_count:
                    remaining = deadline - loop.time()
                    try:
                        if remaining <= 0:
                            raise TimeoutError
                        ev = await stream.next(remaining, connection_lost)
                    except ConnectionLostError:
                        # (A TimeoutError too, but not this timeout)
                        raise
                    except TimeoutError:
                        raise TimeoutError(
                            f"Timeout waiting for file info events. "
                            f"Expected {expected_count}, received {len(by_index)}",
                        ) from None

                    if expected_count is not None and ev.total_files != expected_count:
                        # A late reply to an earlier read, or the files changed
                        # meanwhile: count again from this report on
                        logger.debug(
                            "FileInfoEvent total changed from %d to %d, starting over",
                            expected_count,
                            ev.total_files,
                        )
                        by_index.clear()
                        expected_count = None
                    if ev.file_index in by_index:
                        logger.debug(
                            "Repeated FileInfoEvent for file %d", ev.file_index
                        )
                    by_index[ev.file_index] = ev
                    # The first report tells how many to expect
                    if expected_count is None:
                        expected_count = ev.total_files
                        logger.debug(
                            "Expecting %d total FileInfoEvents", expected_count
                        )

        logger.debug("Collected all %d FileInfoEvents", len(by_index))
        return list(by_index.values())

    async def set_file_order(
        self,
        total: int,
        index: int,
        file_serial: int,
        filename: str,
    ) -> None:
        await self.send_command(
            commands.set_file_order(total, index, file_serial, filename),
        )

    # Awaitable helpers that send a query and wait for its reply
    async def _request(self, command: bytes, reply_type: type, timeout: float) -> Any:
        """Send command and return the first reply_type event that follows.

        One query per reply type waits at a time, since replies can't be told
        apart. Raises TimeoutError, or ConnectionLostError as soon as the
        connection drops.
        """
        async with self._events.reply_lock(reply_type):
            with self.subscribe(lambda e: isinstance(e, reply_type)) as stream:
                await self.send_command(command)
                # After sending: a reconnect while sending gives a new one
                ev = await stream.next(timeout, self._connection_lost)
        logger.debug("Matched event: %s", ev)
        return ev

    async def get_volume(self, timeout: float = 2.0) -> int:
        """Query volume and await a VolumeEvent; returns the numeric volume."""
        ev = await self._request(commands.query_volume(), parser.VolumeEvent, timeout)
        return ev.volume

    async def get_live_name(self, timeout: float = 2.0) -> str:
        """Query the live name and await a LiveNameEvent; returns the name string."""
        ev = await self._request(
            commands.query_live_name(), parser.LiveNameEvent, timeout
        )
        return ev.name

    async def get_version(self, timeout: float = 2.0) -> int:
        """Query the firmware version and return its number (e.g. 68 for v68)."""
        ev = await self._request(commands.query_version(), parser.VersionEvent, timeout)
        return ev.version

    async def get_file_order(self, timeout: float = 2.0) -> parser.FileOrderEvent:
        """Query the play order: the serials the reply holds and the count.

        The reply holds at most 11 serials; count says how many the order
        really has.
        """
        return await self._request(
            commands.query_file_order(), parser.FileOrderEvent, timeout
        )

    async def get_eye_icon(self, timeout: float = 2.0) -> int:
        """Query the device live mode and return the eye_icon integer."""
        ev = await self._request(
            commands.query_live_mode(), parser.LiveModeEvent, timeout
        )
        return ev.eye_icon

    async def get_live_mode(self, timeout: float = 2.0) -> parser.LiveModeEvent:
        """Query the device live mode and return the parsed LiveModeEvent."""
        return await self._request(
            commands.query_live_mode(), parser.LiveModeEvent, timeout
        )

    async def get_light_info(
        self,
        channel: int,
        timeout: float = 2.0,
    ) -> parser.LightInfo:
        """Query the device live mode and return the LightInfo for the specified channel index.

        Channel is zero-based and valid values are 0..5. Raises IndexError if
        the channel is out of range.
        """
        ev = await self._request(
            commands.query_live_mode(), parser.LiveModeEvent, timeout
        )
        lights = ev.lights
        if channel < 0 or channel >= len(lights):
            raise IndexError("Channel out of range")
        return lights[channel]

    async def get_capacity(self, timeout: float = 2.0) -> parser.CapacityEvent:
        return await self._request(
            commands.query_capacity(), parser.CapacityEvent, timeout
        )

    async def get_device_params(self, timeout: float = 2.0) -> parser.DeviceParamsEvent:
        """Query device parameters including PIN code, WiFi password, and channels.

        Returns:
            DeviceParamsEvent with device configuration parameters.
        """
        return await self._request(
            commands.query_device_params(), parser.DeviceParamsEvent, timeout
        )

    def set_live_mode_mac_memory(
        self,
        mac: str | None,
        *,
        is_taken: Callable[[str, str | None], str | None] | None = None,
        save: Callable[[str | None], None] | None = None,
    ) -> None:
        """Set the classic BT MAC that live mode connected to before.

        connect_live_mode tries that MAC first and pairs by live name only if
        it fails, or if the device there now has another name. is_taken(mac,
        live_name) returns the name of another Skelly the MAC belongs to, or
        None (a MAC found by that name is refused then; without live_name,
        any claim counts); save(mac) is called when the remembered MAC
        changes (None: forgotten).
        """
        self._remembered_live_mac = mac.upper() if mac else None
        self._live_mac_taken = is_taken
        self._save_live_mac = save

    @property
    def remembered_live_mac(self) -> str | None:
        """The classic BT MAC live mode connected to before, if any."""
        return self._remembered_live_mac

    @property
    def live_macs_in_use(self) -> set[str]:
        """The classic BT MACs this Skelly's live mode uses (upper case).

        The one connected, the one being connected to and the remembered one.
        """
        return {
            mac.upper()
            for mac in (
                self._live_mode_client_address,
                self._pending_live_mac,
                self._remembered_live_mac,
            )
            if mac
        }

    def _remember_live_mac(self, mac: str | None) -> None:
        mac = mac.upper() if mac else None
        if mac == self._remembered_live_mac:
            return
        self._remembered_live_mac = mac
        if self._save_live_mac is not None:
            try:
                self._save_live_mac(mac)
            except Exception:
                logger.exception("Failed to save the live-mode MAC")

    async def _live_device_name(self, mac: str) -> str | None:
        """The name the REST server shows for the connected device mac."""
        try:
            status = await self.get_audio_status_live_mode()
        except Exception:  # noqa: BLE001
            return None
        for device in status.get("bluetooth", {}).get("devices", []):
            if (device.get("mac") or "").upper() == mac.upper():
                return device.get("name")
        return None

    async def _connect_live_mac(
        self, mac_address: str, bt_pin: str, timeout: float
    ) -> str | None:
        """Connect live mode to mac_address, and remember it on success."""
        result = await self._connect_by_mac(mac_address, bt_pin, timeout)
        if result:
            self._remember_live_mac(result)
        return result

    # Private helper methods for connect_live_mode

    async def _get_live_name_for_connection(self) -> str | None:
        """Get device live name via BLE.

        Returns:
            Device name on success, None on failure.
        """
        try:
            return await self.get_live_name(timeout=5.0)
        except ConnectionLostError:
            logger.debug("Connection lost while querying live name")
            return None
        except TimeoutError:
            logger.debug("Timed out while querying live name")
            return None
        except Exception:
            logger.exception("Failed to query live name")
            return None

    async def _get_pin_code_for_connection(self) -> str | None:
        """Retrieve the PIN code from the device before pairing."""
        try:
            params = await self.get_device_params(timeout=5.0)
        except ConnectionLostError:
            logger.debug("Connection lost while querying device params for PIN code")
            return None
        except TimeoutError:
            logger.debug("Timed out while querying device params for PIN code")
            return None
        except Exception:
            logger.exception("Failed to query device params for PIN code")
            return None

        pin_code = getattr(params, "pin_code", None)
        if pin_code is None:
            logger.error("Device parameters did not include a PIN code")
            return None

        pin_str = str(pin_code)
        if not pin_str:
            logger.error("Retrieved empty PIN code from device")
            return None

        return pin_str

    async def _enable_bt_advertising(self) -> bool:
        """Enable classic Bluetooth advertising on device.

        Returns:
            True on success, False on failure.
        """
        try:
            await self.enable_classic_bt()
        except Exception:
            logger.exception("Failed to send enable_classic_bt command")
            return False
        else:
            return True

    async def _attempt_automated_pairing(
        self,
        live_name: str,
        bt_pin: str,
        timeout: float,
    ) -> str | None:
        """Attempt automated pairing via REST server with retry on timeout.

        Args:
            live_name: Device name to pair
            bt_pin: PIN code for pairing
            timeout: Server-side timeout for pairing operation

        Returns:
            MAC address on success, None on failure
        """

        async def _try_pairing() -> tuple[str | None, dict[str, Any] | None]:
            """Single pairing attempt. Returns (mac_address, response_data)."""
            try:
                logger.debug("Attempting to pair and trust device: %s", live_name)
                # Giving up before the server would start a second pairing
                # while the first still runs
                http_timeout = timeout + PAIRING_HTTP_MARGIN
                timeout_config = aiohttp.ClientTimeout(total=http_timeout)
                session = self._get_rest_session()
                async with session.post(
                    f"{self.server_url}/classic/pair_and_trust_by_name",
                    json={
                        "device_name": live_name,
                        "pin": bt_pin,
                        "timeout": timeout,
                        # Lets the server pair on the BLE link's adapter
                        "ble_address": self.address,
                    },
                    timeout=timeout_config,
                ) as resp:
                    pair_data = await resp.json()

                if pair_data.get("success"):
                    mac_address = pair_data.get("mac")
                    if mac_address:
                        logger.info(
                            "Successfully paired and trusted device %s (MAC: %s)",
                            live_name,
                            mac_address,
                        )
                        return mac_address, pair_data
                    logger.warning("Pairing succeeded but no MAC address returned")
                    return None, pair_data

                error_msg = pair_data.get("error", "Unknown error")
                logger.warning("Pairing failed: %s", error_msg)
                return None, pair_data

            except TimeoutError:
                logger.warning("Pairing request timed out")
                return None, None
            except aiohttp.ClientError as err:
                logger.warning("Pairing request communication error: %s", err)
                return None, None
            except Exception:
                logger.exception("Unexpected error during pairing attempt")
                return None, None

        # First attempt
        mac_address, response_data = await _try_pairing()
        if mac_address:
            return mac_address

        # If first attempt timed out, check status to see if pairing succeeded anyway
        if response_data is None:  # Timeout occurred
            logger.info(
                "Checking REST server status to verify if pairing succeeded despite timeout",
            )
            status_mac = await self._check_device_in_status(live_name)
            if status_mac:
                logger.info(
                    "Device %s found paired in status after timeout",
                    live_name,
                )
                return status_mac

            # Not found in status after timeout, retry once
            logger.info(
                "Device %s not found in status after timeout, retrying pairing",
                live_name,
            )
            mac_address, response_data = await _try_pairing()
            if mac_address:
                return mac_address

            # Check status again after retry timeout
            if response_data is None:
                logger.info(
                    "Checking REST server status after retry timeout",
                )
                status_mac = await self._check_device_in_status(live_name)
                if status_mac:
                    return status_mac

        logger.error(
            "Failed to pair device %s after all attempts",
            live_name,
        )
        return None

    async def _connect_by_mac(
        self,
        mac_address: str,
        bt_pin: str,
        timeout: float,
    ) -> str | None:
        """Connect to paired device by MAC address.

        Args:
            mac_address: MAC address of paired device
            bt_pin: PIN code for connection
            timeout: Server-side timeout for connection operation

        Returns:
            MAC address on success, None on failure.
        """
        try:
            logger.info("Connecting to paired device by MAC address: %s", mac_address)
            http_timeout = timeout + CONNECT_HTTP_MARGIN
            timeout_config = aiohttp.ClientTimeout(total=http_timeout)
            session = self._get_rest_session()
            async with session.post(
                f"{self.server_url}/classic/connect_by_mac",
                json={"mac": mac_address, "pin": bt_pin, "ble_address": self.address},
                timeout=timeout_config,
            ) as resp:
                connect_data = await resp.json()

            if connect_data.get("success"):
                logger.info(
                    "Successfully connected to classic BT device %s",
                    mac_address,
                )
                self._live_mode_client_address = mac_address
                return mac_address

            error_msg = (
                connect_data.get("error")
                or connect_data.get("message")
                or "Unknown error"
            )
            logger.error(
                "Failed to connect by MAC: %s",
                error_msg,
            )
            return None

        except (TimeoutError, aiohttp.ClientError) as err:
            logger.error(
                "Error connecting by MAC: %s",
                err,
            )
            return None
        except Exception:
            logger.exception("Unexpected error connecting by MAC")
            return None

    async def _check_device_in_status(self, live_name: str) -> str | None:
        """Check if device is connected by querying REST server status.

        Args:
            live_name: Device name to look for

        Returns:
            MAC address if device found and connected, None otherwise.
        """
        try:
            status_data = await self.get_audio_status_live_mode()
            bluetooth_info = status_data.get("bluetooth", {})
            connected_devices = bluetooth_info.get("devices", [])

            live_name_lower = live_name.lower()
            for device in connected_devices:
                device_name = device.get("name", "").lower()
                if device_name == live_name_lower:
                    mac_address = device.get("mac")
                    if mac_address:
                        logger.info(
                            "Found connected device %s with MAC %s in REST server status",
                            live_name,
                            mac_address,
                        )
                        self._live_mode_client_address = mac_address
                        return mac_address
        except Exception:
            logger.debug("Failed to check device status", exc_info=True)

        return None

    async def _connect_via_proxy(self, timeout: float = 10.0) -> bool:
        """Connect to BLE device via REST server proxy.

        Args:
            timeout: Connection timeout in seconds.

        Returns:
            True if connection successful, False otherwise.
        """
        if not self.address or self.address == "None":
            logger.error("BLE proxy mode requires a valid device address")
            return False

        await self._close_stale_proxy_sessions()

        try:
            session = self._get_rest_session()
            payload = {"address": self.address}
            if self._live_mode_client_address:
                # Lets the server keep the BLE link on the live link's adapter
                payload["live_address"] = self._live_mode_client_address
            async with session.post(
                f"{self.server_url}/ble/connect",
                json=payload,
                # The server may wait up to `timeout` for the device to show
                # up in its scan and then up to `timeout` again to connect.
                # Giving up earlier cancels a connect that might still work.
                timeout=aiohttp.ClientTimeout(total=2 * timeout + 10.0),
            ) as resp:
                data = await resp.json()

                if not data.get("success"):
                    logger.error(
                        "BLE proxy connection failed: %s",
                        data.get("error", "unknown error"),
                    )
                    return False

                self._ble_session_id = data["session_id"]
                self._connection_lost = asyncio.Event()

                # Store MTU size if provided by server
                self._ble_proxy_mtu = data.get("mtu")
                if self._ble_proxy_mtu:
                    logger.info(
                        "Connected to BLE device %s via proxy, session: %s, MTU: %d",
                        self.address,
                        self._ble_session_id,
                        self._ble_proxy_mtu,
                    )
                else:
                    logger.info(
                        "Connected to BLE device %s via proxy, session: %s",
                        self.address,
                        self._ble_session_id,
                    )

                # Start notification polling loop
                self._polling_task = asyncio.create_task(self._notification_poll_loop())
                return True

        except aiohttp.ClientError as err:
            logger.error("BLE proxy server communication error: %s", err)
            return False
        except Exception:
            logger.exception("Unexpected error connecting via BLE proxy")
            return False

    async def _close_stale_proxy_sessions(self) -> None:
        """Best effort: close proxy sessions dropped while the server was unreachable.

        Otherwise such a session keeps the server's BLE link to the device
        until its idle cleanup, and new connects fail meanwhile.
        """
        while self._stale_proxy_sessions:
            session_id = self._stale_proxy_sessions[0]
            try:
                session = self._get_rest_session()
                async with session.post(
                    f"{self.server_url}/ble/disconnect",
                    json={"session_id": session_id},
                    timeout=aiohttp.ClientTimeout(total=5.0),
                ) as resp:
                    await resp.read()
            except Exception:
                # Still unreachable; try again before the next connect.
                logger.debug(
                    "Couldn't close stale BLE proxy session %s", session_id, exc_info=True
                )
                return
            logger.info("Closed stale BLE proxy session %s", session_id)
            self._stale_proxy_sessions.remove(session_id)

    async def _notification_poll_loop(self) -> None:
        """Background task that polls for BLE notifications via REST API.

        This task runs continuously while connected in proxy mode, fetching
        raw notifications from the server and processing them locally through
        the same parser and event queue as direct BLE mode.
        """
        logger.info("Starting BLE notification polling loop")

        # This loop belongs to one session; stop if it is cleared or replaced.
        session_id = self._ble_session_id
        # Highest sequence number processed so far. Sent as `since` so the
        # server only returns newer notifications, and also used to skip any
        # it sends again (older servers can repeat buffered ones).
        last_sequence = 0
        # Consecutive REST errors; the server may be down or unreachable.
        poll_errors = 0
        while session_id and self._ble_session_id == session_id:
            try:
                session = self._get_rest_session()
                async with session.get(
                    f"{self.server_url}/ble/notifications",
                    params={
                        "session_id": session_id,
                        "since": last_sequence,
                        "timeout": 30,  # Long-poll timeout
                    },
                    timeout=aiohttp.ClientTimeout(total=35.0),
                ) as resp:
                    data = await resp.json()
                    poll_errors = 0

                    if not data.get("success"):
                        error = data.get("error", "unknown")
                        if _is_proxy_session_lost(error):
                            logger.error("BLE proxy session lost: %s", error)
                            if self._ble_session_id == session_id:
                                self._ble_session_id = None
                                self._discard_pending_events()
                                self._notify_disconnected()
                            break
                        logger.warning("BLE proxy notification poll failed: %s", error)
                        await asyncio.sleep(1.0)  # Brief pause before retry
                        continue

                    # Process any notifications received
                    notifications = data.get("notifications", [])
                    for notif in notifications:
                        try:
                            sequence = notif.get("sequence")
                            if isinstance(sequence, int):
                                if sequence <= last_sequence:
                                    continue
                                last_sequence = sequence

                            # Convert hex string back to bytes
                            raw_data = bytes.fromhex(notif["data"])
                            sender = notif["sender"]

                            # Log raw incoming bytes
                            try:
                                raw_hex = " ".join(f"{b:02X}" for b in raw_data)
                            except Exception:
                                raw_hex = raw_data.hex().upper()
                            logger.debug(
                                "[RAW RECV] (%d bytes) from %s: %s",
                                len(raw_data),
                                sender,
                                raw_hex,
                            )

                            # Call notification handler (if registered)
                            if self._notification_handler:
                                with contextlib.suppress(Exception):
                                    self._notification_handler(sender, raw_data)

                            # Parse and queue event
                            try:
                                parsed = parser.parse_notification(sender, raw_data)
                                if parsed is not None:
                                    self._handle_parsed_event(sender, parsed)
                            except Exception:
                                logger.debug(
                                    "Couldn't handle notification %s",
                                    raw_data.hex(),
                                    exc_info=True,
                                )

                        except Exception:
                            logger.exception("Error processing notification from proxy")

            except TimeoutError:
                # Long-poll timeout is expected, just retry
                logger.debug("BLE notification poll timeout, retrying")
                continue
            except asyncio.CancelledError:
                logger.info("BLE notification polling loop cancelled")
                raise
            except aiohttp.ClientError:
                logger.exception("BLE proxy communication error during polling")
                poll_errors += 1
                if poll_errors >= PROXY_POLL_ERROR_LIMIT:
                    # Treat an unreachable server like a drop, so the adapter
                    # reconnects once it is back instead of keeping a session
                    # that may be gone.
                    logger.error(
                        "BLE proxy server unreachable, giving up on session %s",
                        session_id,
                    )
                    if self._ble_session_id == session_id:
                        self._ble_session_id = None
                        self._stale_proxy_sessions.append(session_id)
                        self._discard_pending_events()
                        self._notify_disconnected()
                    break
                await asyncio.sleep(2.0)  # Pause before retry
            except Exception:
                logger.exception("Unexpected error in BLE notification polling loop")
                await asyncio.sleep(2.0)  # Pause before retry

        logger.info("BLE notification polling loop stopped")

    async def connect_live_mode(
        self,
        timeout: float = 30.0,
    ) -> str | None:
        """Enable classic BT and connect via REST server.

        Sequence:
        1. Query the device for its live name (uses the existing BLE connection)
        2. Retrieve the current PIN code from the device parameters
        3. Send the enable_classic_bt command to expose a classic Bluetooth device
        4. If live mode connected before, connect to that MAC again
        5. Otherwise, or if that fails, pair by live name via the REST server
           (requires root on server). A MAC that belongs to another Skelly
           (live names aren't unique) is refused.
        6. If pairing succeeds, connect by MAC address

        Args:
            timeout: Server-side timeout for pairing/connection operations (default 30s).
                    HTTP requests use timeout + buffer to allow for network overhead.

        Returns:
            The MAC address of the connected classic BT device on success,
            or None on failure.

        Raises:
            LiveModeDeviceTakenError: the device found by name belongs to
                another Skelly (see set_live_mode_mac_memory)

        Note:
            This method requires the Skelly device to be already connected via BLE
            so that get_live_name and enable_classic_bt commands can be sent.
        """
        # Validate BLE connection
        if not self.is_connected:
            raise RuntimeError("Not connected to device to request live-mode")

        # Step 1: Get device name via BLE
        live_name = await self._get_live_name_for_connection()
        if not live_name:
            logger.error("Failed to get device live name")
            return None

        # Step 2: Retrieve the PIN code from the device params
        bt_pin = await self._get_pin_code_for_connection()
        if not bt_pin:
            logger.error("Failed to retrieve PIN code for classic Bluetooth pairing")
            return None

        # Step 3: Enable classic Bluetooth advertising
        if not await self._enable_bt_advertising():
            logger.error("Failed to enable classic Bluetooth advertising")
            return None

        # Step 4: The MAC live mode connected to before
        remembered = self._remembered_live_mac
        if remembered:
            result = await self._connect_live_mac(remembered, bt_pin, timeout)
            if result:
                # The device may now be another Skelly's: it was renamed, or
                # this one got it by mistake. Keep it only if it carries this
                # Skelly's name (or the server doesn't say).
                name = await self._live_device_name(result)
                if not name or name.casefold() == live_name.casefold():
                    return result
                logger.warning(
                    "The classic BT device %s is now named %s, not %s; "
                    "forgetting it and looking for %s by name",
                    result,
                    name,
                    live_name,
                    live_name,
                )
                # Disconnected only if no other Skelly uses it
                if self._live_mac_taken is None or (
                    self._live_mac_taken(result.upper(), None) is None
                ):
                    await self.disconnect_live_mode()
                self._live_mode_client_address = None
                self._remember_live_mac(None)
            else:
                logger.warning(
                    "Couldn't connect live mode to %s again; looking for %s by name",
                    remembered,
                    live_name,
                )

        logger.info(
            "Requesting REST server to pair and connect to classic BT device: %s",
            live_name,
        )

        # Step 5: Attempt automated pairing (requires root privileges on server)
        mac_address = await self._attempt_automated_pairing(
            live_name,
            bt_pin,
            timeout,
        )
        if not mac_address:
            logger.error(
                "Failed to pair device %s. Ensure REST server has or can gain root privileges for pairing.",
                live_name,
            )
            return None
        owner = (
            self._live_mac_taken(mac_address.upper(), live_name)
            if self._live_mac_taken is not None
            else None
        )
        if owner is not None:
            # Found connected by name, it was taken as this Skelly's
            if self._live_mode_client_address == mac_address:
                self._live_mode_client_address = None
            raise LiveModeDeviceTakenError(
                f"The classic Bluetooth device {mac_address} named {live_name} "
                f"belongs to the Skelly {owner}. Give one of them another name "
                "(in the DecorPro app or the web controller), or remove that "
                "Skelly from Home Assistant if it's gone, then try again."
            )

        # Step 6: Connect by MAC address
        self._pending_live_mac = mac_address
        try:
            return await self._connect_live_mac(mac_address, bt_pin, timeout)
        finally:
            self._pending_live_mac = None
