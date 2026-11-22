"""REST API server for Skelly Ultra Bluetooth and audio management."""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
import re
import shutil
import tempfile

from aiohttp import web

from .adapter_selection import LiveConstraints
from .audio_player import AudioPlayer, PlayResult
from .ble_session_manager import BLESessionManager
from .bluetooth_manager import BluetoothManager, DeviceInfo, StaleBondError
from .link_quality import MgmtPermissionError, async_get_link_info
from .pair_cli import check_adapter_path, check_mac, check_pin, check_timeout
from .pipewire_utils import resolve_bluez_output_node, set_node_volume

_LOGGER = logging.getLogger(__name__)

# Largest audio upload accepted by /classic/play. The upload is streamed to
# disk and checked against this limit by the handler, so it is not limited by
# aiohttp's 1 MB client_max_size, which still applies to all other requests.
MAX_UPLOAD_SIZE = 50 * 1024 * 1024

_MAC_RE = re.compile(r"[0-9A-F]{2}(:[0-9A-F]{2}){5}")


@web.middleware
async def cors_middleware(request, handler):
    """Add CORS headers to all responses."""
    if request.method == "OPTIONS":
        # Handle preflight requests
        response = web.Response()
    else:
        response = await handler(request)

    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    response.headers["Access-Control-Max-Age"] = "3600"

    return response


class SkellyUltraServer:
    """REST server for managing Bluetooth connections and audio playback."""

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 8765,
        debug_json: bool = False,
        keepalive: bool = False,
    ) -> None:
        """Initialize the server.

        Args:
            host: Host address to bind to
            port: Port to listen on
            debug_json: Enable debug logging of JSON requests/responses
            keepalive: Keep each live-mode sink awake with a silence stream
        """
        self.host = host
        self.port = port
        self.debug_json = debug_json
        self.bt_manager = BluetoothManager()
        self.audio_player = AudioPlayer(
            on_active_change=self._on_playback_active_change, keepalive=keepalive
        )
        self._shutting_down = False
        self._volume_tasks: set[asyncio.Task] = set()
        self.ble_manager = BLESessionManager()
        # A Skelly's BLE address -> its live mode (classic) address, learned
        # from requests that name both. Used to keep both links on one adapter.
        self._live_addresses: dict[str, str] = {}
        self.ble_manager.set_live_constraints_provider(self._live_constraints)
        self.app = web.Application(middlewares=[cors_middleware])
        self.app["upload_dir"] = Path(tempfile.mkdtemp(prefix="skelly_audio_"))
        # Uploaded files whose play request is still being handled
        self._pending_uploads: set[Path] = set()
        # /link_quality is polled, so its permission warning is logged once
        # and other errors only when they change
        self._link_quality_denied_logged = False
        self._link_quality_last_error: str | None = None
        self.app.on_startup.append(self._on_startup)
        self.app.on_cleanup.append(self._on_cleanup)
        self._setup_routes()

    @staticmethod
    def _adapter_name(adapter_path: str | None) -> str | None:
        """Return "hci0" for "/org/bluez/hci0"."""
        return adapter_path.rsplit("/", 1)[-1] if adapter_path else None

    def _remember_live_address(
        self, ble_address: str | None, live_address: str | None
    ) -> None:
        """Remember that a BLE address and a live address are one Skelly."""
        if not isinstance(ble_address, str) or not isinstance(live_address, str):
            return
        ble_address = ble_address.upper()
        live_address = live_address.upper()
        if not (_MAC_RE.fullmatch(ble_address) and _MAC_RE.fullmatch(live_address)):
            return
        if self._live_addresses.get(ble_address) == live_address:
            return
        # A live address belongs to one Skelly only
        for other, live in list(self._live_addresses.items()):
            if live == live_address:
                del self._live_addresses[other]
        self._live_addresses[ble_address] = live_address
        _LOGGER.info(
            "BLE device %s and live mode device %s are one Skelly",
            ble_address,
            live_address,
        )

    def _connected_live_adapter(self, live_address: str) -> str | None:
        """Return the adapter of live_address's classic link if it is up."""
        for mac, info in self.bt_manager.get_connected_devices().items():
            if mac.upper() == live_address:
                return self._adapter_name(info.adapter_path)
        return None

    def _live_constraints(self, ble_address: str) -> LiveConstraints:
        """Tell a BLE connect where this Skelly's live link is or may go.

        See adapter_selection: a Skelly's links share one adapter, and
        Skellys using live mode each need an adapter of their own.
        """
        ble_address = ble_address.upper()
        live = self._live_addresses.get(ble_address)
        constraints = LiveConstraints(needs_slot=live is not None)
        if live:
            constraints.pinned = self._connected_live_adapter(live)
            constraints.previous = self._adapter_name(
                self.bt_manager.get_device_adapter_path(live)
            )

        for other_ble, other_live in self._live_addresses.items():
            if other_ble == ble_address:
                continue
            # A connected Skelly keeps its adapter: its live link's, or its
            # BLE link's (where its live link will go)
            taken = self._connected_live_adapter(
                other_live
            ) or self.ble_manager.connected_adapter(other_ble)
            if taken:
                constraints.blocked.add(taken)
                continue
            rssi = self.ble_manager.adapter_rssi(other_ble)
            if rssi:
                constraints.rivals = [*constraints.rivals, rssi]

        # Live links of devices not tied to a BLE address hold their adapter too
        known_live = set(self._live_addresses.values())
        for mac, info in self.bt_manager.get_connected_devices().items():
            name = self._adapter_name(info.adapter_path)
            if mac.upper() not in known_live and name:
                constraints.blocked.add(name)
        return constraints

    def _preferred_live_adapter(self, ble_address: str | None) -> str | None:
        """Return the adapter path a live link should use: its BLE link's."""
        if not isinstance(ble_address, str) or not ble_address:
            return None
        ble_address = ble_address.upper()
        adapter = self.ble_manager.connected_adapter(ble_address)
        if not adapter:
            return None
        # BLE links can share an adapter, live links can't: leave it to
        # another live mode Skelly whose BLE link is on it too
        for other_ble in self._live_addresses:
            if (
                other_ble != ble_address
                and self.ble_manager.connected_adapter(other_ble) == adapter
            ):
                _LOGGER.info(
                    "Not pairing %s's live link on %s: %s's BLE link is there",
                    ble_address,
                    adapter,
                    other_ble,
                )
                return None
        return f"/org/bluez/{adapter}"

    def _log_request(self, endpoint: str, data: dict | None) -> None:
        """Log incoming request data in debug mode.

        Args:
            endpoint: The endpoint name
            data: The request data (JSON body or query params)
        """
        if self.debug_json and data:
            _LOGGER.debug("📥 REQUEST to %s:\n%s", endpoint, json.dumps(data, indent=2))

    def _log_response(self, endpoint: str, data: dict) -> None:
        """Log outgoing response data in debug mode.

        Args:
            endpoint: The endpoint name
            data: The response data
        """
        if self.debug_json:
            _LOGGER.debug(
                "📤 RESPONSE from %s:\n%s", endpoint, json.dumps(data, indent=2)
            )

    def _json_error(
        self,
        endpoint: str,
        error: str,
        status: int,
        *,
        extra: dict | None = None,
    ) -> web.Response:
        """Build, log, and return a standard {"success": False, "error": ...} response."""
        response_data: dict = {"success": False, "error": error}
        if extra:
            response_data.update(extra)
        self._log_response(endpoint, response_data)
        return web.json_response(response_data, status=status)

    def _cleanup_uploads(self) -> None:
        """Delete uploaded files that are no longer playing or being handled.

        Best effort: cleanup runs after every play request, so a problem here
        is logged but never turns a successful play into an error.
        """
        in_use = {str(path) for path in self._pending_uploads}
        in_use.update(
            file_path
            for file_path, playing in self.audio_player.get_all_sessions().values()
            if playing
        )
        try:
            paths = list(self.app["upload_dir"].iterdir())
        except OSError as exc:
            _LOGGER.warning("Could not list upload directory: %s", exc)
            return
        for path in paths:
            if str(path) in in_use:
                continue
            try:
                if path.is_file() or path.is_symlink():
                    path.unlink(missing_ok=True)
            except OSError as exc:
                _LOGGER.warning("Could not delete uploaded file %s: %s", path, exc)

    def _resolve_single_session_id(
        self, session_id: str | None
    ) -> tuple[str | None, str | None]:
        """Resolve session_id when omitted and exactly one session is active.

        Returns (session_id, error_message). If session_id is already set, it
        is returned unchanged with no error. If not, and there is exactly one
        active session, that session's id is returned. Otherwise, an error
        message is returned instead.
        """
        if session_id:
            return session_id, None

        sessions = self.ble_manager.list_sessions()
        if len(sessions) == 1:
            return sessions[0]["session_id"], None

        return None, "session_id required when multiple sessions exist"

    @staticmethod
    def _pairing_error_status(error_str: str) -> int:
        """Map a pair_and_trust RuntimeError message to an HTTP status code.

        RuntimeError from bt_manager.pair_and_trust_by_* contains one of:
        - Device not found
        - D-Bus not available
        - Not running as root (and device not paired)
        - Pairing failed
        """
        if "root privileges" in error_str or "not paired" in error_str.lower():
            return 403  # Forbidden
        if "not available" in error_str or "not found" in error_str:
            return 503  # Service Unavailable
        return 400  # Bad Request

    @staticmethod
    def _serialize_device_info(device: DeviceInfo | None) -> dict[str, str | None]:
        """Return a JSON-friendly representation of a DeviceInfo."""

        return {
            "name": device.name if device else None,
            "mac": device.mac if device else None,
            "adapter_path": device.adapter_path if device else None,
            "pipewire_node": device.pipewire_node if device else None,
        }

    async def _disconnect_targets(self, macs: list[str]) -> None:
        """Best-effort disconnect for targets after playback failure."""

        for mac in macs:
            try:
                await self.audio_player.stop_keepalive(mac)
                await self.bt_manager.disconnect(mac)
            except (OSError, RuntimeError, asyncio.CancelledError) as exc:
                _LOGGER.debug(
                    "Failed to disconnect target %s after playback failure: %s",
                    mac,
                    exc,
                    exc_info=True,
                )

    def _validate_connected_targets(self, targets: list[str] | None) -> str | None:
        """Return an error message if any requested targets are disconnected."""

        if not targets:
            return None

        connected_devices = self.bt_manager.get_connected_devices()
        connected_macs = {
            dev_mac.upper()
            for dev_mac in (
                device.mac for device in connected_devices.values() if device.mac
            )
        }

        missing: list[str] = []
        seen: set[str] = set()
        for mac in targets:
            if not mac:
                continue
            normalized = mac.upper()
            if normalized in seen:
                continue
            seen.add(normalized)
            if normalized not in connected_macs:
                missing.append(normalized)

        if missing:
            missing.sort()
            return "The following devices are not connected: " + ", ".join(missing)

        return None

    async def _play_and_build_response(
        self,
        path_str: str,
        final_targets: list[str] | None,
        source_field: dict[str, str],
    ) -> dict:
        """Play `path_str` on `final_targets` and build the common response dict.

        Shared by handle_play and handle_play_filename, which only differ in
        how the file is obtained (multipart upload vs. a path in the JSON
        body) and which field name identifies it in the response
        (`source_field`, e.g. {"filename": ...} or {"file_path": ...}).
        """
        play_result = await self.audio_player.play(path_str, targets=final_targets)

        success = play_result.result is PlayResult.SUCCESS
        error: str | None = None

        if play_result.result is PlayResult.TARGET_UNREACHABLE:
            await self._disconnect_targets(play_result.unreachable_targets)
            unreachable_sorted = sorted(set(play_result.unreachable_targets))
            unreachable_list = ", ".join(unreachable_sorted)
            error = (
                "The following devices are not reachable: " + unreachable_list
                if unreachable_sorted
                else "Playback target is not reachable"
            )
        elif play_result.result is PlayResult.ERROR:
            error = "Playback failed to start"

        response_data = {
            "success": success,
            **source_field,
            "is_playing": self.audio_player.is_playing(),
            "sessions": self.audio_player.get_all_sessions(),
        }
        if error:
            response_data["error"] = error
        return response_data

    def _resolve_play_targets(
        self,
        *,
        target: str | None,
        targets: list[str] | None,
        play_all: bool,
    ) -> tuple[list[str] | None, str | None]:
        """Normalize requested playback targets and ensure they are connected."""

        resolved_targets: list[str] | None
        if play_all:
            connected = self.bt_manager.get_connected_devices()
            resolved_targets = [dev.mac for dev in connected.values() if dev.mac]
            _LOGGER.info("Playing on all %d connected devices", len(resolved_targets))
        elif targets:
            resolved_targets = list(targets)
            _LOGGER.info("Playing on %d specified targets", len(resolved_targets))
        elif target:
            resolved_targets = [target]
        else:
            resolved_targets = None

        validation_error = self._validate_connected_targets(resolved_targets)
        if validation_error:
            return resolved_targets, validation_error

        return resolved_targets, None

    def _setup_routes(self) -> None:
        """Set up API routes."""
        # Classic Bluetooth A2DP speaker endpoints
        self.app.router.add_post(
            "/classic/pair_and_trust_by_name", self.handle_pair_and_trust_by_name
        )
        self.app.router.add_post(
            "/classic/pair_and_trust_by_mac", self.handle_pair_and_trust_by_mac
        )
        self.app.router.add_post(
            "/classic/connect_by_name", self.handle_connect_by_name
        )
        self.app.router.add_post("/classic/connect_by_mac", self.handle_connect_by_mac)
        self.app.router.add_get("/classic/name", self.handle_get_name)
        self.app.router.add_get("/classic/mac", self.handle_get_mac)
        self.app.router.add_post("/classic/play", self.handle_play)
        self.app.router.add_post("/classic/play_filename", self.handle_play_filename)
        self.app.router.add_post("/classic/stop", self.handle_stop)
        self.app.router.add_post("/classic/disconnect", self.handle_disconnect)
        self.app.router.add_get("/classic/status", self.handle_status)

        self.app.router.add_get("/health", self.handle_health)
        self.app.router.add_get("/link_quality", self.handle_link_quality)

        # BLE proxy endpoints
        self.app.router.add_get("/ble/scan_devices", self.handle_ble_scan_devices)
        self.app.router.add_post("/ble/connect", self.handle_ble_connect)
        self.app.router.add_post("/ble/send_command", self.handle_ble_send_command)
        self.app.router.add_get("/ble/notifications", self.handle_ble_notifications)
        self.app.router.add_post("/ble/disconnect", self.handle_ble_disconnect)
        self.app.router.add_get("/ble/sessions", self.handle_ble_sessions)

    async def _handle_connect(
        self, request: web.Request, *, by_name: bool
    ) -> web.Response:
        """Shared implementation for connect_by_name and connect_by_mac.

        The only real differences between the two endpoints are which field
        identifies the device, which bt_manager method resolves it, and
        whether a fallback device_name is available for the response when no
        device_info is found yet.
        """
        endpoint = "connect_by_name" if by_name else "connect_by_mac"
        try:
            data = await request.json()
            self._log_request(endpoint, data)

            pin = data.get("pin", "1234")
            # The Skelly's BLE address: its live link goes on the same adapter
            ble_address = data.get("ble_address")
            preferred_adapter = self._preferred_live_adapter(ble_address)

            if by_name:
                device_name = data.get("device_name")
                if not device_name:
                    return self._json_error(endpoint, "device_name is required", 400)
                _LOGGER.info("Received %s request for: %s", endpoint, device_name)
            else:
                mac = data.get("mac")
                if not mac:
                    return self._json_error(endpoint, "mac is required", 400)
                _LOGGER.info("Received %s request for: %s", endpoint, mac)
                device_name = None

            async def connect() -> tuple[bool, str | None]:
                if by_name:
                    return await self.bt_manager.connect_by_name(
                        device_name, pin, preferred_adapter=preferred_adapter
                    )
                connected = await self.bt_manager.connect_by_mac(
                    mac, pin, preferred_adapter=preferred_adapter
                )
                return connected, mac

            try:
                success, mac = await connect()
            except StaleBondError as exc:
                # The device forgot the pairing: pair it again once, on the
                # same adapter, and retry. A second stale bond fails the call.
                _LOGGER.warning("%s: %s; pairing it again", endpoint, exc)
                await self._repair_stale_bond(exc, pin)
                success, mac = await connect()
            if success:
                self._remember_live_address(ble_address, mac)

            device_info = self.bt_manager.get_device_by_mac(mac) if mac else None
            if success and mac:
                node = device_info.pipewire_node if device_info else None
                task = asyncio.create_task(self._set_sink_volume_when_ready(mac))
                self._volume_tasks.add(task)
                task.add_done_callback(self._volume_tasks.discard)
                # A keep-alive left from before a drop may be stuck on the old sink
                await self.audio_player.stop_keepalive(mac)
                await self.audio_player.start_keepalive(mac, node)
            adapter_path = (
                device_info.adapter_path
                if device_info
                else self.bt_manager.get_device_adapter_path(mac)
            )

            response_data = {
                "success": success,
                "device_name": device_info.name if device_info else device_name,
                "mac": mac,
                "adapter_path": adapter_path,
            }
            self._log_response(endpoint, response_data)
            return web.json_response(response_data)

        except ValueError:
            return self._json_error(endpoint, "Invalid JSON", 400)
        except RuntimeError as exc:
            # RuntimeError contains the specific error message from bluetooth_manager
            _LOGGER.warning("%s failed: %s", endpoint, exc)
            return self._json_error(endpoint, str(exc), 400)
        except Exception as exc:
            _LOGGER.exception("Unexpected error in %s", endpoint)
            return self._json_error(endpoint, str(exc), 500)

    async def _repair_stale_bond(self, exc: StaleBondError, pin: str) -> None:
        """Remove a stale bond and pair the device again on the same adapter."""
        # Pairing discovers on a D-Bus connection of its own, so keep the BLE
        # scanner's discovery calls out of its way (see bluez_discovery)
        try:
            await self.ble_manager.pause_scanning()
            await self.bt_manager.remove_bond(exc.mac, exc.adapter_path)
            await self.bt_manager.pair_and_trust_by_mac(
                exc.mac, pin, adapter_path=exc.adapter_path
            )
        finally:
            await self.ble_manager.resume_scanning()

    async def handle_connect_by_name(self, request: web.Request) -> web.Response:
        """Handle POST /connect_by_name endpoint.

        Expected JSON body:
        {
            "device_name": "Skelly Speaker",
            "pin": "1234"
        }

        Returns:
        {
            "success": true/false,
            "device_name": "Skelly Speaker",
            "mac": "AA:BB:CC:DD:EE:FF",
            "adapter_path": "/org/bluez/hci0",
            "error": "error message if failed"
        }
        """
        return await self._handle_connect(request, by_name=True)

    async def handle_connect_by_mac(self, request: web.Request) -> web.Response:
        """Handle POST /classic/connect_by_mac endpoint.

        Expected JSON body:
        {
            "mac": "AA:BB:CC:DD:EE:FF",
            "pin": "1234"
        }

        Returns:
        {
            "success": true/false,
            "device_name": "Skelly Speaker",
            "mac": "AA:BB:CC:DD:EE:FF",
            "adapter_path": "/org/bluez/hci0",
            "error": "error message if failed"
        }
        """
        return await self._handle_connect(request, by_name=False)

    async def _handle_pair_and_trust(
        self, request: web.Request, *, by_name: bool
    ) -> web.Response:
        """Shared implementation for pair_and_trust_by_name and pair_and_trust_by_mac.

        Uses D-Bus agent to automatically pair and trust a Bluetooth device.
        Requires root privileges to register D-Bus agent.
        """
        endpoint = "pair_and_trust_by_name" if by_name else "pair_and_trust_by_mac"
        try:
            data = await request.json()
            self._log_request(endpoint, data)

            try:
                pin = check_pin(data.get("pin", "1234"))
                # Goes on to a pairing subprocess that runs as root
                timeout = check_timeout(data.get("timeout", 30.0))
                adapter_path = data.get("adapter_path")
                if adapter_path is not None:
                    adapter_path = check_adapter_path(adapter_path)
            except ValueError as exc:
                return self._json_error(endpoint, str(exc), 400)
            # The Skelly's BLE address: its live link goes on the same adapter
            ble_address = data.get("ble_address")

            if by_name:
                device_name = data.get("device_name")
                if not device_name:
                    return self._json_error(endpoint, "device_name is required", 400)
            else:
                mac = data.get("mac")
                if not mac:
                    return self._json_error(endpoint, "mac is required", 400)
                try:
                    mac = check_mac(mac)
                except ValueError as exc:
                    return self._json_error(endpoint, str(exc), 400)

            # Pairing discovers on a D-Bus connection of its own (or in a sudo
            # subprocess), so keep the BLE scanner's discovery calls out of
            # its way (see bluez_discovery)
            preferred_adapter = self._preferred_live_adapter(ble_address)
            try:
                await self.ble_manager.pause_scanning()
                if by_name:
                    _LOGGER.info("Received %s request for: %s", endpoint, device_name)
                    success, mac = await self.bt_manager.pair_and_trust_by_name(
                        device_name,
                        pin,
                        timeout,
                        adapter_path=adapter_path,
                        preferred_adapter=preferred_adapter,
                    )
                else:
                    _LOGGER.info("Received %s request for: %s", endpoint, mac)
                    success = await self.bt_manager.pair_and_trust_by_mac(
                        mac,
                        pin,
                        timeout,
                        adapter_path=adapter_path,
                        preferred_adapter=preferred_adapter,
                    )
            finally:
                await self.ble_manager.resume_scanning()
            if success:
                self._remember_live_address(ble_address, mac)

            mapped_adapter = self.bt_manager.get_device_adapter_path(mac)

            response_data = {
                "success": success,
                "paired": success,
                "trusted": success,
            }
            if by_name:
                response_data["device_name"] = device_name
            response_data["mac"] = mac
            response_data["adapter_path"] = mapped_adapter
            self._log_response(endpoint, response_data)
            return web.json_response(response_data)

        except ValueError:
            return self._json_error(endpoint, "Invalid JSON", 400)
        except RuntimeError as exc:
            # RuntimeError contains specific error messages:
            # - Device not found (by_name only)
            # - D-Bus not available
            # - Not running as root (and device not paired)
            # - Pairing failed
            _LOGGER.warning("%s failed: %s", endpoint, exc)
            error_str = str(exc)
            status_code = self._pairing_error_status(error_str)
            return self._json_error(endpoint, error_str, status_code)
        except Exception as exc:
            _LOGGER.exception("Unexpected error in %s", endpoint)
            return self._json_error(endpoint, str(exc), 500)

    async def handle_pair_and_trust_by_name(self, request: web.Request) -> web.Response:
        """Handle POST /classic/pair_and_trust_by_name endpoint.

        Uses D-Bus agent to automatically pair and trust a Bluetooth device by name.
        Requires root privileges to register D-Bus agent.

        Expected JSON body:
        {
            "device_name": "Skelly Speaker",
            "pin": "1234",
            "timeout": 30,  # optional, default 30 seconds
            "adapter_path": "/org/bluez/hci0"  # optional adapter override
        }

        Returns:
        {
            "success": true/false,
            "error": "error message if failed",
            "paired": true/false,
            "trusted": true/false,
            "device_name": "Skelly Speaker",
            "mac": "AA:BB:CC:DD:EE:FF",
            "adapter_path": "/org/bluez/hci0"
        }
        """
        return await self._handle_pair_and_trust(request, by_name=True)

    async def handle_pair_and_trust_by_mac(self, request: web.Request) -> web.Response:
        """Handle POST /classic/pair_and_trust_by_mac endpoint.

        Uses D-Bus agent to automatically pair and trust a Bluetooth device by MAC.
        Requires root privileges to register D-Bus agent.

        Expected JSON body:
        {
            "mac": "AA:BB:CC:DD:EE:FF",
            "pin": "1234",
            "timeout": 30,  # optional, default 30 seconds
            "adapter_path": "/org/bluez/hci0"  # optional adapter override
        }

        Returns:
        {
            "success": true/false,
            "error": "error message if failed",
            "paired": true/false,
            "trusted": true/false,
            "mac": "AA:BB:CC:DD:EE:FF",
            "adapter_path": "/org/bluez/hci0"
        }
        """
        return await self._handle_pair_and_trust(request, by_name=False)

    async def handle_get_name(self, request: web.Request) -> web.Response:
        """Handle GET /classic/name endpoint.

        Returns names of all connected devices or a specific device.
        Query param: mac=<MAC> for specific device

        Returns:
        {
            "device_name": "Skelly Speaker",  # If mac param provided
            "mac": "AA:BB:CC:DD:EE:FF",
            "connected": true/false,
            "adapter_path": "/org/bluez/hci0"
        }
        or
        {
            "devices": [{"name": "...", "mac": "...", "adapter_path": "..."}],
            "count": 1
        }
        """
        mac = request.query.get("mac")
        query_params = {"mac": mac} if mac else {}
        self._log_request("get_name", query_params)

        if mac:
            device = self.bt_manager.get_device_by_mac(mac)
            response_data = {
                "device_name": device.name if device else None,
                "mac": mac,
                "connected": device is not None,
                "adapter_path": device.adapter_path if device else None,
            }
            self._log_response("get_name", response_data)
            return web.json_response(response_data)

        # Return all connected devices
        devices = self.bt_manager.get_connected_devices()
        response_data = {
            "devices": [self._serialize_device_info(dev) for dev in devices.values()],
            "count": len(devices),
        }
        self._log_response("get_name", response_data)
        return web.json_response(response_data)

    async def handle_get_mac(self, request: web.Request) -> web.Response:
        """Handle GET /classic/mac endpoint.

        Returns MAC addresses of all connected devices or search by name.
        Query param: name=<NAME> to search by device name

        Returns:
        {
            "mac": "AA:BB:CC:DD:EE:FF",  # If name param provided
            "device_name": "Skelly Speaker",
            "connected": true/false,
            "adapter_path": "/org/bluez/hci0"
        }
        or
        {
            "devices": [{"name": "...", "mac": "...", "adapter_path": "..."}],
            "count": 1
        }
        """
        name = request.query.get("name")
        query_params = {"name": name} if name else {}
        self._log_request("get_mac", query_params)

        if name:
            device = self.bt_manager.get_device_by_name(name)
            response_data = {
                "mac": device.mac if device else None,
                "device_name": name,
                "connected": device is not None,
                "adapter_path": device.adapter_path if device else None,
            }
            self._log_response("get_mac", response_data)
            return web.json_response(response_data)

        # Return all connected devices
        devices = self.bt_manager.get_connected_devices()
        response_data = {
            "devices": [self._serialize_device_info(dev) for dev in devices.values()],
            "count": len(devices),
        }
        self._log_response("get_mac", response_data)
        return web.json_response(response_data)

    async def handle_play(self, request: web.Request) -> web.Response:
        """Handle POST /classic/play endpoint with file upload.

        Expected multipart/form-data with:
        - file: The audio file (required)
        - mac: Optional single target device MAC
        - device_name: Optional device name to find
        - macs: Optional JSON array of target MACs
        - all: Optional "true" to play on all devices

        Returns:
        {
            "success": true/false,
            "filename": "name of the uploaded file",
            "is_playing": true/false,
            "sessions": {...},
            "error": "error message if failed"
        }
        """
        file_path: Path | None = None
        try:
            reader = await request.multipart()
            upload_dir = self.app["upload_dir"]

            file_size = 0
            filename = "audio"
            target = None
            targets = None
            play_all = False

            # Read multipart fields
            async for part in reader:
                if part.name == "file":
                    if file_path is not None:
                        return self._json_error(
                            "play", "Only one file can be uploaded per request", 400
                        )
                    # Stream the uploaded file to disk in chunks instead of
                    # holding it in memory. Each upload gets a unique name, so
                    # a new upload never overwrites a file that is still
                    # playing. The client's file name is only used for display.
                    filename = Path(part.filename or "").name or "audio"
                    # Recreate the upload directory in case something deleted
                    # it, e.g. a /tmp cleaner on a long-running server.
                    upload_dir.mkdir(parents=True, exist_ok=True)
                    fd, temp_path = tempfile.mkstemp(
                        dir=upload_dir, suffix=Path(filename).suffix
                    )
                    file_path = Path(temp_path)
                    self._pending_uploads.add(file_path)
                    too_large = False
                    with os.fdopen(fd, "wb") as file:
                        while chunk := await part.read_chunk():
                            file_size += len(chunk)
                            if file_size > MAX_UPLOAD_SIZE:
                                too_large = True
                                break
                            file.write(chunk)
                    if too_large:
                        return self._json_error(
                            "play",
                            f"Uploaded file is larger than the "
                            f"{MAX_UPLOAD_SIZE // (1024 * 1024)} MB limit",
                            413,
                        )
                elif part.name == "mac":
                    target = (await part.read()).decode()
                elif part.name == "device_name":
                    device_name = (await part.read()).decode()
                    # Find device by name
                    device = self.bt_manager.get_device_by_name(device_name)
                    if device:
                        target = device.mac
                        _LOGGER.info(
                            "Found device %s with MAC: %s", device_name, target
                        )
                    else:
                        return self._json_error(
                            "play", f"Device '{device_name}' not found", 404
                        )
                elif part.name == "macs":
                    macs_str = (await part.read()).decode()
                    targets = json.loads(macs_str)
                elif part.name == "all":
                    all_str = (await part.read()).decode()
                    play_all = all_str.lower() == "true"

            # Log request metadata (not binary file data)
            request_data = {
                "filename": filename,
                "file_size": file_size,
                "target": target,
                "targets": targets,
                "play_all": play_all,
            }
            self._log_request("play", request_data)

            if file_path is None or file_size == 0:
                return self._json_error("play", "No file uploaded", 400)

            _LOGGER.info("Saved uploaded file to: %s (%d bytes)", file_path, file_size)

            # Determine target(s)
            final_targets, validation_error = self._resolve_play_targets(
                target=target, targets=targets, play_all=play_all
            )
            if validation_error:
                return self._json_error("play", validation_error, 400)

            _LOGGER.info("Received play request for uploaded file: %s", filename)
            response_data = await self._play_and_build_response(
                str(file_path), final_targets, {"filename": filename}
            )
            self._log_response("play", response_data)
            return web.json_response(response_data)

        except ValueError as exc:
            return self._json_error("play", f"Invalid data: {exc}", 400)
        except Exception as exc:
            _LOGGER.exception("Error in play")
            return self._json_error("play", str(exc), 500)
        finally:
            # Deletes this upload unless it is now playing, plus any earlier
            # uploads that have finished playing.
            if file_path is not None:
                self._pending_uploads.discard(file_path)
            self._cleanup_uploads()

    async def handle_play_filename(self, request: web.Request) -> web.Response:
        """Handle POST /classic/play_filename endpoint with file path.

        Expected JSON body:
        {
            "file_path": "/path/to/audio.wav",
            "mac": "optional_bt_device_mac",  # Single target
            "device_name": "optional_device_name",  # Find by name
            "macs": ["mac1", "mac2"],  # Multiple targets
            "all": true  # Play on all connected devices
        }

        Returns:
        {
            "success": true/false,
            "file_path": "/path/to/audio.wav",
            "is_playing": true/false,
            "sessions": {...},
            "error": "error message if failed"
        }
        """
        try:
            data = await request.json()
            self._log_request("play_filename", data)

            file_path = data.get("file_path")

            if not file_path:
                return self._json_error("play_filename", "file_path is required", 400)

            # Determine target(s)
            target = None
            targets = None

            play_all = bool(data.get("all"))
            if not play_all and data.get("macs"):
                # Multiple specific targets
                targets = data["macs"]
            elif data.get("device_name"):
                # Find device by name
                device = self.bt_manager.get_device_by_name(data["device_name"])
                if device:
                    target = device.mac
                    _LOGGER.info(
                        "Found device %s with MAC: %s", data["device_name"], target
                    )
                else:
                    return self._json_error(
                        "play_filename",
                        f"Device '{data['device_name']}' not found",
                        404,
                    )
            elif data.get("mac"):
                # Single target by MAC
                target = data["mac"]

            final_targets, validation_error = self._resolve_play_targets(
                target=target, targets=targets, play_all=play_all
            )
            if validation_error:
                return self._json_error("play_filename", validation_error, 400)

            _LOGGER.info("Received play_filename request for: %s", file_path)
            response_data = await self._play_and_build_response(
                file_path, final_targets, {"file_path": file_path}
            )
            self._log_response("play_filename", response_data)
            return web.json_response(response_data)

        except ValueError:
            return self._json_error("play_filename", "Invalid JSON", 400)
        except Exception as exc:
            _LOGGER.exception("Error in play_filename")
            return self._json_error("play_filename", str(exc), 500)

    async def handle_stop(self, request: web.Request) -> web.Response:
        """Handle POST /classic/stop endpoint.

        Expected JSON body (optional):
        {
            "mac": "optional_device_mac",  # Stop specific device
            "device_name": "optional_device_name",  # Find by name
            "all": true  # Stop all (default if no params)
        }

        Returns:
        {
            "success": true/false,
            "is_playing": true/false,
            "sessions": {...},
            "error": "error message if failed"
        }
        """
        try:
            data = {}
            if request.body_exists:
                data = await request.json()

            self._log_request("stop", data if data else None)

            target = None
            if data.get("device_name"):
                # Find device by name
                device = self.bt_manager.get_device_by_name(data["device_name"])
                if device:
                    target = device.mac
                else:
                    return self._json_error(
                        "stop", f"Device '{data['device_name']}' not found", 404
                    )
            elif data.get("mac"):
                target = data["mac"]
            # If no target specified, stop all (target=None)

            _LOGGER.info("Received stop request for target: %s", target or "all")
            stop_result = await self.audio_player.stop(target)

            success = stop_result is PlayResult.SUCCESS
            response_data = {
                "success": success,
                "is_playing": self.audio_player.is_playing(),
                "sessions": self.audio_player.get_all_sessions(),
            }
            if not success:
                response_data["error"] = "Failed to stop playback"
            self._log_response("stop", response_data)
            return web.json_response(response_data)

        except ValueError:
            return self._json_error("stop", "Invalid JSON", 400)
        except Exception as exc:
            _LOGGER.exception("Error in stop")
            return self._json_error("stop", str(exc), 500)

    async def handle_disconnect(self, request: web.Request) -> web.Response:
        """Handle POST /classic/disconnect endpoint.

        Expected JSON body (optional):
        {
            "mac": "optional_device_mac",  # Disconnect specific device
            "device_name": "optional_device_name",  # Find by name
            "all": true  # Disconnect all (default if no params)
        }

        Returns:
        {
            "success": true/false,
            "connected": true/false,
            "error": "error message if failed"
        }
        """
        try:
            data = {}
            if request.body_exists:
                data = await request.json()

            self._log_request("disconnect", data if data else None)

            mac = None
            if data.get("device_name"):
                # Find device by name
                device = self.bt_manager.get_device_by_name(data["device_name"])
                if device:
                    mac = device.mac
                else:
                    return self._json_error(
                        "disconnect", f"Device '{data['device_name']}' not found", 404
                    )
            elif data.get("mac"):
                mac = data["mac"]
            # If no MAC specified, disconnect all (mac=None)

            _LOGGER.info("Received disconnect request for: %s", mac or "all devices")
            await self.audio_player.stop_keepalive(mac)
            success = await self.bt_manager.disconnect(mac)

            response_data = {
                "success": success,
                "connected": bool(self.bt_manager.get_connected_devices()),
            }
            self._log_response("disconnect", response_data)
            return web.json_response(response_data)

        except Exception as exc:
            _LOGGER.exception("Error in disconnect")
            return self._json_error("disconnect", str(exc), 500)

    async def handle_status(self, request: web.Request) -> web.Response:
        """Handle GET /classic/status endpoint.

        Returns comprehensive status of both Bluetooth and audio player.

        Returns:
        {
            "bluetooth": {
                "connected_count": 1,
                "devices": [{"name": "...", "mac": "...", "adapter_path": "...", "pipewire_node": "..."}]
            },
            "audio": {
                "is_playing": true/false,
                "active_sessions": 1,
                "sessions": [{"target": "...", "file_path": "...", "is_playing": true/false}]
            }
        }
        """
        self._log_request("status", None)

        connected_devices = self.bt_manager.get_connected_devices()
        playback_sessions = self.audio_player.get_all_sessions()

        response_data = {
            "bluetooth": {
                "connected_count": len(connected_devices),
                "devices": [
                    self._serialize_device_info(dev)
                    for dev in connected_devices.values()
                ],
            },
            "audio": {
                "is_playing": self.audio_player.is_playing(),
                "active_sessions": len(playback_sessions),
                "sessions": [
                    {
                        "target": target_key,
                        "file_path": file_path,
                        "is_playing": is_playing,
                    }
                    for target_key, (
                        file_path,
                        is_playing,
                    ) in playback_sessions.items()
                ],
            },
        }
        self._log_response("status", response_data)
        return web.json_response(response_data)

    async def handle_health(self, request: web.Request) -> web.Response:
        """Handle GET /health endpoint.

        Simple health check endpoint.

        Returns:
        {
            "status": "ok"
        }
        """
        self._log_request("health", None)

        response_data = {"status": "ok"}
        self._log_response("health", response_data)
        return web.json_response(response_data)

    async def handle_link_quality(self, request: web.Request) -> web.Response:
        """Handle GET /link_quality endpoint.

        Returns RSSI and TX power of the active Bluetooth links (LE and/or
        classic, on any adapter) to a device, read from the kernel.
        Query param: address=<MAC> (required)

        For classic (bredr) links, the controller reports RSSI relative to
        its golden receive power range (0 = good) instead of absolute dBm.

        Returns:
        {
            "address": "AA:BB:CC:DD:EE:FF",
            "connected": true,
            "links": [
                {
                    "adapter": "hci0",
                    "address": "AA:BB:CC:DD:EE:FF",
                    "address_type": "le_public",
                    "transport": "le",
                    "rssi": -62,
                    "tx_power": 4,
                    "max_tx_power": 4
                }
            ]
        }
        """
        address = request.query.get("address", "").strip().upper()
        self._log_request("link_quality", {"address": address})

        if len(address) != 17 or address.count(":") != 5:
            return web.json_response(
                {"error": "Query parameter 'address' must be a MAC address"},
                status=400,
            )

        try:
            links = await async_get_link_info(address)
        except ValueError:
            return web.json_response(
                {"error": "Query parameter 'address' must be a MAC address"},
                status=400,
            )
        except MgmtPermissionError:
            if not self._link_quality_denied_logged:
                self._link_quality_denied_logged = True
                _LOGGER.warning(
                    "Reading link quality needs root or CAP_NET_ADMIN "
                    "(run the server as root or in the privileged container)"
                )
            return web.json_response(
                {"error": "Server lacks permission to read link quality"},
                status=403,
            )
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            if error != self._link_quality_last_error:
                self._link_quality_last_error = error
                _LOGGER.warning(
                    "Failed to read link quality for %s: %s", address, error
                )
            _LOGGER.debug("Link quality error details", exc_info=True)
            return web.json_response({"error": str(exc)}, status=500)

        self._link_quality_last_error = None

        response_data = {
            "address": address,
            "connected": bool(links),
            "links": links,
        }
        self._log_response("link_quality", response_data)
        return web.json_response(response_data)

    async def handle_ble_scan_devices(self, request: web.Request) -> web.Response:
        """Handle GET /ble/scan_devices endpoint.

        Query parameters:
            name_filter: Optional name filter (case-insensitive substring match)
            timeout: Scan duration in seconds (default: 10.0)
                    - If name_filter is provided but no matching device in cache,
                      polls cache until timeout or device found
                    - If no name_filter and cache has 0-1 devices, waits full timeout
                      to collect more devices

        Returns:
        {
            "success": true/false,
            "devices": [
                {
                    "name": "Device Name",
                    "address": "AA:BB:CC:DD:EE:FF",
                    "rssi": -50
                },
                ...
            ],
            "error": "error message if failed"
        }
        """
        try:
            # Get query parameters
            name_filter = request.query.get("name_filter")
            timeout = float(request.query.get("timeout", "10.0"))

            self._log_request(
                "ble/scan_devices", {"name_filter": name_filter, "timeout": timeout}
            )

            devices = await self.ble_manager.scan_devices(
                name_filter=name_filter, timeout=timeout
            )

            response_data = {
                "success": True,
                "devices": devices,
                "count": len(devices),
            }
            self._log_response("ble/scan_devices", response_data)
            return web.json_response(response_data)

        except ValueError as exc:
            return self._json_error(
                "ble/scan_devices", f"Invalid parameter: {exc}", 400
            )
        except Exception as exc:
            _LOGGER.exception("Unexpected error in BLE scan")
            return self._json_error("ble/scan_devices", str(exc), 500)

    async def handle_ble_connect(self, request: web.Request) -> web.Response:
        """Handle POST /ble/connect endpoint.

        Expected JSON body:
        {
            "address": "AA:BB:CC:DD:EE:FF",  # optional
            "name_filter": "Animated Skelly",  # optional, defaults to "Animated Skelly"
            "timeout": 10.0,  # optional, defaults to 10.0
            "live_address": "AA:BB:CC:DD:EE:00"  # optional, the Skelly's live mode MAC
        }

        The adapter is chosen by signal strength, on the adapter of the
        Skelly's live link if that is up (see adapter_selection).

        Returns:
        {
            "success": true/false,
            "session_id": "sess-abc123",
            "address": "AA:BB:CC:DD:EE:FF",
            "adapter": "hci0",  # adapter the link uses, if known
            "mtu": 517,  # optional, BLE MTU size in bytes if available
            "error": "error message if failed"
        }
        """
        try:
            data = await request.json()
            self._log_request("ble/connect", data)

            address = data.get("address")
            name_filter = data.get("name_filter", "Animated Skelly")
            timeout = data.get("timeout", 10.0)
            self._remember_live_address(address, data.get("live_address"))

            # Classic discovery on the same adapter can hold up the LE
            # connect, so pause it like during playback
            try:
                await self.bt_manager.pause_background_scanner()
                session_id, device_address, mtu = (
                    await self.ble_manager.create_session(
                        address=address, name_filter=name_filter, timeout=timeout
                    )
                )
            finally:
                await self.bt_manager.resume_background_scanner()

            session_info = self.ble_manager.get_session_info(session_id) or {}
            response_data = {
                "success": True,
                "session_id": session_id,
                "address": device_address,
                "adapter": session_info.get("adapter"),
            }
            # Include MTU if available
            if mtu is not None:
                response_data["mtu"] = mtu
            self._log_response("ble/connect", response_data)
            return web.json_response(response_data)

        except ValueError:
            return self._json_error("ble/connect", "Invalid JSON", 400)
        except RuntimeError as exc:
            _LOGGER.warning("BLE connect failed: %s", exc)
            return self._json_error("ble/connect", str(exc), 400)
        except Exception as exc:
            _LOGGER.exception("Unexpected error in BLE connect")
            return self._json_error("ble/connect", str(exc), 500)

    async def handle_ble_send_command(self, request: web.Request) -> web.Response:
        """Handle POST /ble/send_command endpoint.

        Expected JSON body:
        {
            "session_id": "sess-abc123",  # optional if only one session
            "command": "AA E0 00 00 E0"  # hex string (spaces optional)
        }

        Returns:
        {
            "success": true/false,
            "error": "error message if failed"
        }
        """
        try:
            data = await request.json()
            self._log_request("ble/send_command", data)

            session_id = data.get("session_id")
            command_hex = data.get("command")

            if not command_hex:
                return self._json_error("ble/send_command", "command is required", 400)

            session_id, session_error = self._resolve_single_session_id(session_id)
            if session_error:
                return self._json_error("ble/send_command", session_error, 400)

            # Convert hex string to bytes (remove spaces and convert)
            try:
                cmd_bytes = bytes.fromhex(command_hex.replace(" ", ""))
            except ValueError as exc:
                return self._json_error(
                    "ble/send_command", f"Invalid hex string: {exc}", 400
                )

            await self.ble_manager.send_command(session_id, cmd_bytes)

            response_data = {"success": True}
            self._log_response("ble/send_command", response_data)
            return web.json_response(response_data)

        except ValueError as exc:
            return self._json_error("ble/send_command", str(exc), 400)
        except RuntimeError as exc:
            _LOGGER.warning("BLE send command failed: %s", exc)
            return self._json_error("ble/send_command", str(exc), 400)
        except Exception as exc:
            _LOGGER.exception("Unexpected error in BLE send command")
            return self._json_error("ble/send_command", str(exc), 500)

    async def handle_ble_notifications(self, request: web.Request) -> web.Response:
        """Handle GET /ble/notifications endpoint (long-polling).

        Expected query parameters:
        - session_id: Session identifier (optional if only one session)
        - since: Last sequence number received (default: 0)
        - timeout: Long-poll timeout in seconds (default: 30.0)

        Returns:
        {
            "notifications": [
                {
                    "sequence": 1,
                    "timestamp": "2025-11-14T10:30:00.123456",
                    "sender": "0000ffe1-0000-1000-8000-00805f9b34fb",
                    "data": "BB E0 32 00 01 00 00 00 00 00 00 00 00 00 00 00 00 00 FF"
                },
                ...
            ],
            "next_sequence": 2,
            "has_more": false,
            "error": "error message if failed"
        }
        """
        try:
            params = dict(request.query)
            self._log_request("ble/notifications", params)

            session_id = params.get("session_id")
            since = 0
            since = int(params.get("since", 0))
            timeout = float(params.get("timeout", 30.0))

            session_id, session_error = self._resolve_single_session_id(session_id)
            if session_error:
                response_data = {
                    "notifications": [],
                    "next_sequence": since,
                    "has_more": False,
                    "error": session_error,
                }
                self._log_response("ble/notifications", response_data)
                return web.json_response(response_data, status=400)

            response_data = await self.ble_manager.get_notifications(
                session_id, since, timeout
            )
            # Add success field for client compatibility
            response_data["success"] = True
            self._log_response("ble/notifications", response_data)
            return web.json_response(response_data)

        except (ValueError, RuntimeError) as exc:
            # Invalid session, or the BLE device disconnected
            response_data = {
                "notifications": [],
                "next_sequence": since,
                "has_more": False,
                "error": str(exc),
            }
            self._log_response("ble/notifications", response_data)
            return web.json_response(response_data, status=400)
        except Exception as exc:
            _LOGGER.exception("Unexpected error in BLE notifications")
            response_data = {
                "notifications": [],
                "next_sequence": since,
                "has_more": False,
                "error": str(exc),
            }
            self._log_response("ble/notifications", response_data)
            return web.json_response(response_data, status=500)

    async def handle_ble_disconnect(self, request: web.Request) -> web.Response:
        """Handle POST /ble/disconnect endpoint.

        Expected JSON body:
        {
            "session_id": "sess-abc123"  # optional if only one session
        }

        Returns:
        {
            "success": true/false,
            "error": "error message if failed"
        }
        """
        try:
            data = await request.json()
            self._log_request("ble/disconnect", data)

            session_id = data.get("session_id")

            session_id, session_error = self._resolve_single_session_id(session_id)
            if session_error:
                return self._json_error("ble/disconnect", session_error, 400)

            await self.ble_manager.disconnect_session(session_id)

            response_data = {"success": True}
            self._log_response("ble/disconnect", response_data)
            return web.json_response(response_data)

        except ValueError as exc:
            return self._json_error("ble/disconnect", str(exc), 400)
        except Exception as exc:
            _LOGGER.exception("Unexpected error in BLE disconnect")
            return self._json_error("ble/disconnect", str(exc), 500)

    async def handle_ble_sessions(self, request: web.Request) -> web.Response:
        """Handle GET /ble/sessions endpoint.

        Returns list of active BLE sessions.

        Returns:
        {
            "sessions": [
                {
                    "session_id": "sess-abc123",
                    "address": "AA:BB:CC:DD:EE:FF",
                    "created_at": "2025-11-14T10:00:00",
                    "last_activity": "2025-11-14T10:30:00",
                    "buffer_size": 5,
                    "is_connected": true
                },
                ...
            ]
        }
        """
        try:
            self._log_request("ble/sessions", None)

            sessions = self.ble_manager.list_sessions()

            response_data = {"sessions": sessions}
            self._log_response("ble/sessions", response_data)
            return web.json_response(response_data)

        except Exception as exc:
            _LOGGER.exception("Unexpected error in BLE sessions")
            response_data = {"sessions": [], "error": str(exc)}
            self._log_response("ble/sessions", response_data)
            return web.json_response(response_data, status=500)

    async def _on_startup(self, app: web.Application) -> None:
        """Called when application starts."""
        await self.ble_manager.start()
        _LOGGER.info("BLE session manager started")
        await self.bt_manager.start_background_scanner()
        _LOGGER.info("Bluetooth Classic background scanner started")

    async def _set_sink_volume_when_ready(self, mac: str) -> None:
        """Set the device's sink to full volume once PipeWire has set it up.

        Right after a classic connect the sink often has no ports yet, and
        WirePlumber applies its stored (or default 0.4) volume when it does,
        so setting it immediately gets overwritten.
        """
        try:
            node = await resolve_bluez_output_node(mac, attempts=15)
            if not node:
                _LOGGER.warning("Sink for %s never became ready, volume not set", mac)
                return
            # Give WirePlumber a moment to finish restoring its volume first
            await asyncio.sleep(2.0)
            await set_node_volume(node, 1.0)
        except Exception:
            _LOGGER.exception("Failed to set sink volume for %s", mac)

    async def _on_playback_active_change(self, active: bool) -> None:
        """Pause BLE and classic scanning while audio plays.

        Discovery on the adapter that carries the A2DP stream takes airtime
        from it, which makes playback stutter.
        """
        if self._shutting_down:
            return
        # Each manager separately: both count their pauses, so a failure in
        # one must not skip the other's pause (and unbalance its resume)
        if active:
            _LOGGER.info("Audio playback started, pausing background scanners")
            steps = (
                self.ble_manager.pause_scanning,
                self.bt_manager.pause_background_scanner,
            )
        else:
            _LOGGER.info("Audio playback finished, resuming background scanners")
            steps = (
                self.ble_manager.resume_scanning,
                self.bt_manager.resume_background_scanner,
            )
        for step in steps:
            try:
                await step()
            except Exception:
                _LOGGER.exception("Failed to pause/resume a background scanner")

    async def _on_cleanup(self, app: web.Application) -> None:
        """Called when application shuts down."""
        self._shutting_down = True
        # Audio first, so a failing Bluetooth or BLE shutdown can't leave
        # pw-play running or the upload directory behind
        try:
            await self.audio_player.stop()
            await self.audio_player.stop_keepalive()
        finally:
            shutil.rmtree(self.app["upload_dir"], ignore_errors=True)
        _LOGGER.info("Audio playback stopped and uploaded files deleted")
        await self.bt_manager.stop_background_scanner()
        _LOGGER.info("Bluetooth Classic background scanner stopped")
        await self.ble_manager.stop()
        _LOGGER.info("BLE session manager stopped")

    async def start(self) -> None:
        """Start the server."""
        runner = web.AppRunner(self.app)
        await runner.setup()
        site = web.TCPSite(runner, self.host, self.port)
        await site.start()
        _LOGGER.info("Skelly Ultra server started on %s:%d", self.host, self.port)

    def run(self) -> None:
        """Run the server (blocking call)."""
        web.run_app(self.app, host=self.host, port=self.port)


def main() -> None:
    """Main entry point for running the server."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    server = SkellyUltraServer()
    _LOGGER.info("Starting Skelly Ultra REST server")
    server.run()


if __name__ == "__main__":
    main()
