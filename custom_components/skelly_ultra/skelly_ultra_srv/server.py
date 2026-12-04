"""REST API server for Skelly Ultra Bluetooth and audio management."""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import math
import os
import re
import shutil
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Literal

from aiohttp import web

from . import bluez
from .adapter_selection import LiveConstraints
from .audio_player import AudioPlayer, PlayResult
from .ble_session_manager import BLESessionManager
from .bluetooth_manager import BluetoothManager, DeviceInfo, StaleBondError
from .link_quality import MgmtPermissionError, async_get_link_info
from .pair_cli import check_adapter_path, check_pin, check_timeout
from .pipewire_utils import resolve_bluez_output_node, set_node_volume

_LOGGER = logging.getLogger(__name__)

# Largest audio upload accepted by /classic/play. The upload is streamed to
# disk and checked against this limit by the handler, so it is not limited by
# aiohttp's 1 MB client_max_size, which still applies to all other requests.
MAX_UPLOAD_SIZE = 50 * 1024 * 1024

_MAC_RE = re.compile(r"[0-9A-F]{2}(:[0-9A-F]{2}){5}")

# Limits for the seconds a request may ask the server to wait
MAX_SCAN_TIMEOUT = 60.0
MAX_BLE_CONNECT_TIMEOUT = 120.0
MAX_POLL_TIMEOUT = 60.0


# Request fields. Each takes the field's name for its error message and
# raises ValueError (answered with 400) when the value is unusable. A
# missing field (None) gives the default.


def _mac_field(field: str, value: object) -> str | None:
    """Return a MAC address in upper case, or None if missing or empty."""
    if value is None or value == "":
        return None
    if isinstance(value, str) and _MAC_RE.fullmatch(value.strip().upper()):
        return value.strip().upper()
    raise ValueError(f"{field} must be a MAC address like AA:BB:CC:DD:EE:FF")


def _hint_mac_field(field: str, value: object) -> str | None:
    """Return an optional MAC address that is only a hint, None if unusable.

    For ble_address and live_address, which only help choose an adapter: a
    bad value is ignored, as before these fields were checked.
    """
    try:
        return _mac_field(field, value)
    except ValueError:
        _LOGGER.debug("Ignoring %s %r: not a MAC address", field, value)
        return None


def _mac_list_field(field: str, value: object) -> list[str] | None:
    """Return a list of upper-case MAC addresses, or None if missing or empty."""
    if value is None or value == []:
        return None
    macs = [_mac_field(field, mac) for mac in value] if isinstance(value, list) else []
    if not macs or None in macs:
        raise ValueError(f"{field} must be a list of MAC addresses")
    return macs  # type: ignore[return-value]


def _text_field(field: str, value: object) -> str | None:
    """Return a non-empty string, or None if missing or empty."""
    if value is None or value == "":
        return None
    if isinstance(value, str):
        return value
    raise ValueError(f"{field} must be a string")


def _bool_field(field: str, value: object) -> bool:
    """Return a JSON boolean, also accepting "true"/"false" (form fields)."""
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip().lower() in ("true", "false"):
        return value.strip().lower() == "true"
    raise ValueError(f"{field} must be true or false")


def _number_field(
    field: str, value: object, *, default: float, maximum: float
) -> float:
    """Return a number of seconds from 0 to maximum (also from a string)."""
    if value is None:
        return default
    try:
        # A JSON true/false is not a number of seconds
        number = math.nan if isinstance(value, bool) else float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        number = math.nan
    if not 0 <= number <= maximum:  # also refuses nan
        raise ValueError(f"{field} must be a number from 0 to {maximum:g}")
    return number


def _sequence_field(field: str, value: object) -> int:
    """Return a sequence number: a whole number, 0 or more (also from a string)."""
    if value is None:
        return 0
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]+", value.strip()):
        return int(value)
    raise ValueError(f"{field} must be a whole number, 0 or more")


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


class RequestError(Exception):
    """A request the server refuses; answered with a JSON error body."""

    def __init__(self, error: str, status: int = 400) -> None:
        """Store the error message and the HTTP status to answer with."""
        super().__init__(error)
        self.error = error
        self.status = status


async def _read_json_object(request: web.Request, *, optional: bool) -> dict:
    """Return the request's JSON body, which must be an object.

    An optional body that is missing reads as {}.
    """
    if optional and not request.body_exists:
        return {}
    try:
        data = await request.json()
    except ValueError:
        raise RequestError("Invalid JSON") from None
    if not isinstance(data, dict):
        raise RequestError("The JSON body must be an object")
    return data


def json_endpoint(
    name: str,
    *,
    body: Literal["json", "optional", "none"] = "json",
    runtime_status: Callable[[str], int] | None = None,
    runtime_log_level: int = logging.WARNING,
    error_fields: Callable[[web.Request], dict] | None = None,
) -> Callable[
    [Callable[[Any, web.Request, dict | None], Awaitable[dict]]],
    Callable[[Any, web.Request], Awaitable[web.Response]],
]:
    """Turn `handler(self, request, data) -> dict` into an aiohttp handler.

    The wrapper reads the JSON body (`body="json"`, or `"optional"` for an
    empty body as {}; `"none"` passes None and logs the query instead), logs
    request and response, and answers the returned dict with status 200.
    Errors become {"success": false, "error": ...} plus `error_fields`:
    RequestError with its status, aiohttp HTTPException (e.g. a body over
    1 MB) with its status, ValueError 400, RuntimeError 400 or
    `runtime_status(message)` (logged at `runtime_log_level`), anything
    else 500 (logged with its traceback).
    """

    def decorate(
        handler: Callable[[Any, web.Request, dict | None], Awaitable[dict]],
    ) -> Callable[[Any, web.Request], Awaitable[web.Response]]:
        @functools.wraps(handler)
        async def wrapper(
            self: SkellyUltraServer, request: web.Request
        ) -> web.Response:
            def error(message: str, status: int) -> web.Response:
                extra = error_fields(request) if error_fields else None
                return self._json_error(name, message, status, extra=extra)

            try:
                if body == "none":
                    data = None
                    self._log_request(name, dict(request.query))
                else:
                    data = await _read_json_object(request, optional=body == "optional")
                    self._log_request(name, data)
                response_data = await handler(self, request, data)
            except RequestError as exc:
                return error(exc.error, exc.status)
            except web.HTTPException as exc:
                return error(exc.reason, exc.status)
            except ValueError as exc:
                return error(str(exc), 400)
            except RuntimeError as exc:
                _LOGGER.log(runtime_log_level, "%s failed: %s", name, exc)
                status = runtime_status(str(exc)) if runtime_status else 400
                return error(str(exc), status)
            except Exception as exc:
                _LOGGER.exception("Unexpected error in %s", name)
                return error(str(exc), 500)
            self._log_response(name, response_data)
            return web.json_response(response_data)

        return wrapper

    return decorate


# Parts of pair_and_trust_by_* error messages, by the HTTP status they mean
_PAIRING_ERROR_STATUSES = (
    # Sudo can't run the pairing helper without a password
    (403, ("Sudo requires a password",)),
    # The device isn't there (wrong MAC or name, off, not in pairing mode,
    # out of range)
    (
        404,
        (
            "was not discovered",
            "not found at path",
            "Could not find device with name",
        ),
    ),
    # Bluetooth itself isn't usable: no BlueZ, D-Bus, sudo or adapter
    (
        503,
        (
            "BlueZ service not available",
            "Failed to connect to D-Bus system bus",
            "sudo command not found",
            "Bluetooth adapters found",
            "Ensure Bluetooth hardware is available",
        ),
    ),
)


def _pairing_error_status(error: str) -> int:
    """Map a pair_and_trust RuntimeError message to an HTTP status code.

    403 when sudo needs a password, 404 when the device isn't found, 503
    when Bluetooth isn't usable, and 400 for every other failure (pairing
    refused or timed out, adapters busy or reserved, bad PIN).
    """
    for status, parts in _PAIRING_ERROR_STATUSES:
        if any(part in error for part in parts):
            return status
    return 400


def _notifications_error_fields(request: web.Request) -> dict:
    """Fields an error answer of /ble/notifications carries besides the error."""
    try:
        since = _sequence_field("since", request.query.get("since"))
    except ValueError:
        since = 0
    return {"notifications": [], "next_sequence": since, "has_more": False}


class SkellyUltraServer:
    """REST server for managing Bluetooth connections and audio playback."""

    def __init__(
        self,
        *,
        debug_json: bool = False,
        keepalive: bool = False,
    ) -> None:
        """Initialize the server; main() runs its `app`.

        Args:
            debug_json: Enable debug logging of JSON requests/responses
            keepalive: Keep each live-mode sink awake with a silence stream
        """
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
        self.ble_manager.set_audio_adapters_provider(self._audio_adapters)
        self.bt_manager.set_link_lost_callback(self._on_live_link_lost)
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
        return bluez.adapter_name(adapter_path) if adapter_path else None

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

    def _audio_adapters(self) -> set[str]:
        """Return the adapters carrying a live (A2DP) link, e.g. {"hci0"}.

        All of them count, not only those playing right now: a play without
        targets goes to the default sink, whichever link that is.
        """
        return {
            name
            for info in self.bt_manager.get_connected_devices().values()
            if (name := self._adapter_name(info.adapter_path))
        }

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
        return bluez.adapter_path(adapter)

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
    def _serialize_device_info(device: DeviceInfo | None) -> dict[str, str | None]:
        """Return a JSON-friendly representation of a DeviceInfo."""

        return {
            "name": device.name if device else None,
            "mac": device.mac if device else None,
            "adapter_path": device.adapter_path if device else None,
            "pipewire_node": device.pipewire_node if device else None,
        }

    def _resolve_device_name(self, device_name: str) -> str:
        """Return the MAC of the connected device with this name.

        Raises RequestError: 404 when no connected device has the name, 409
        when several do.
        """
        devices = self.bt_manager.get_devices_by_name(device_name)
        if len(devices) > 1:
            raise RequestError(
                f"Several connected devices are named '{device_name}', use the MAC",
                409,
            )
        if not devices:
            raise RequestError(f"Device '{device_name}' not found", 404)
        device = devices[0]
        _LOGGER.info("Found device %s with MAC: %s", device_name, device.mac)
        return device.mac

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

    async def _connect(self, data: dict, *, by_name: bool, endpoint: str) -> dict:
        """Shared implementation for connect_by_name and connect_by_mac.

        The only real differences between the two endpoints are which field
        identifies the device, which bt_manager method resolves it, and
        whether a fallback device_name is available for the response when no
        device_info is found yet.
        """
        # Only used if the device has to be paired again (stale bond), and
        # pairing checks it then
        pin = data.get("pin", "1234")
        if isinstance(pin, int) and not isinstance(pin, bool):
            pin = str(pin)
        pin = _text_field("pin", pin) or "1234"
        # The Skelly's BLE address: its live link goes on the same adapter
        ble_address = _hint_mac_field("ble_address", data.get("ble_address"))
        preferred_adapter = self._preferred_live_adapter(ble_address)

        if by_name:
            device_name = _text_field("device_name", data.get("device_name"))
            if not device_name:
                raise RequestError("device_name is required")
            _LOGGER.info("Received %s request for: %s", endpoint, device_name)
        else:
            mac = _mac_field("mac", data.get("mac"))
            if not mac:
                raise RequestError("mac is required")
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

        return {
            "success": success,
            "device_name": device_info.name if device_info else device_name,
            "mac": mac,
            "adapter_path": adapter_path,
        }

    async def _repair_stale_bond(self, exc: StaleBondError, pin: str) -> None:
        """Remove a stale bond and pair the device again on the same adapter."""
        # Pairing discovers on a D-Bus connection of its own, so keep the BLE
        # scanner's discovery calls out of its way (see bluez_discovery)
        try:
            await self.ble_manager.pause_scanning()
            await self.bt_manager.repair_stale_bond(exc.mac, exc.adapter_path, pin)
        finally:
            await self.ble_manager.resume_scanning()

    @json_endpoint("connect_by_name")
    async def handle_connect_by_name(self, request: web.Request, data: dict) -> dict:
        """Handle POST /classic/connect_by_name endpoint.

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
        return await self._connect(data, by_name=True, endpoint="connect_by_name")

    @json_endpoint("connect_by_mac")
    async def handle_connect_by_mac(self, request: web.Request, data: dict) -> dict:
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
        return await self._connect(data, by_name=False, endpoint="connect_by_mac")

    async def _pair_and_trust(
        self, data: dict, *, by_name: bool, endpoint: str
    ) -> dict:
        """Shared implementation for pair_and_trust_by_name and pair_and_trust_by_mac.

        Pairs with a D-Bus agent that answers the PIN request: as root
        directly, otherwise through sudo (see the README).
        """
        pin = check_pin(data.get("pin", "1234"))
        # Goes on to a pairing subprocess that runs as root
        timeout = check_timeout(data.get("timeout", 30.0))
        adapter_path = data.get("adapter_path")
        if adapter_path is not None:
            adapter_path = check_adapter_path(adapter_path)
        # The Skelly's BLE address: its live link goes on the same adapter
        ble_address = _hint_mac_field("ble_address", data.get("ble_address"))

        if by_name:
            device_name = _text_field("device_name", data.get("device_name"))
            if not device_name:
                raise RequestError("device_name is required")
        else:
            mac = _mac_field("mac", data.get("mac"))
            if not mac:
                raise RequestError("mac is required")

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
        return response_data

    @json_endpoint("pair_and_trust_by_name", runtime_status=_pairing_error_status)
    async def handle_pair_and_trust_by_name(
        self, request: web.Request, data: dict
    ) -> dict:
        """Handle POST /classic/pair_and_trust_by_name endpoint.

        Pairs and trusts the device found by name, see _pair_and_trust.

        Expected JSON body:
        {
            "device_name": "Skelly Speaker",
            "pin": "1234",
            "timeout": 30,  # optional, default 30 seconds
            "adapter_path": "/org/bluez/hci0",  # optional adapter override
            "ble_address": "AA:BB:CC:DD:EE:00"  # optional, pair on its BLE adapter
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
        return await self._pair_and_trust(
            data, by_name=True, endpoint="pair_and_trust_by_name"
        )

    @json_endpoint("pair_and_trust_by_mac", runtime_status=_pairing_error_status)
    async def handle_pair_and_trust_by_mac(
        self, request: web.Request, data: dict
    ) -> dict:
        """Handle POST /classic/pair_and_trust_by_mac endpoint.

        Pairs and trusts the device, see _pair_and_trust.

        Expected JSON body:
        {
            "mac": "AA:BB:CC:DD:EE:FF",
            "pin": "1234",
            "timeout": 30,  # optional, default 30 seconds
            "adapter_path": "/org/bluez/hci0",  # optional adapter override
            "ble_address": "AA:BB:CC:DD:EE:00"  # optional, pair on its BLE adapter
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
        return await self._pair_and_trust(
            data, by_name=False, endpoint="pair_and_trust_by_mac"
        )

    @json_endpoint("get_name", body="none")
    async def handle_get_name(self, request: web.Request, data: None) -> dict:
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
        return self._lookup_connected(
            _mac_field("mac", request.query.get("mac")), by_name=False
        )

    @json_endpoint("get_mac", body="none")
    async def handle_get_mac(self, request: web.Request, data: None) -> dict:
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
        return self._lookup_connected(
            _text_field("name", request.query.get("name")), by_name=True
        )

    def _lookup_connected(self, key: str | None, *, by_name: bool) -> dict:
        """Answer /classic/name and /classic/mac.

        With a key (a MAC for /classic/name, a name for /classic/mac), look
        up that connected device; without one, list all connected devices.
        """
        if not key:
            devices = self.bt_manager.get_connected_devices()
            return {
                "devices": [
                    self._serialize_device_info(dev) for dev in devices.values()
                ],
                "count": len(devices),
            }
        if by_name:
            devices = self.bt_manager.get_devices_by_name(key)
            if len(devices) > 1:
                raise RequestError(
                    f"Several connected devices are named '{key}', use the MAC", 409
                )
            device = devices[0] if devices else None
            device_name, mac = key, device.mac if device else None
        else:
            device = self.bt_manager.get_device_by_mac(key)
            device_name, mac = device.name if device else None, key
        return {
            "device_name": device_name,
            "mac": mac,
            "connected": device is not None,
            "adapter_path": device.adapter_path if device else None,
        }

    @json_endpoint("play", body="none")
    async def handle_play(self, request: web.Request, data: None) -> dict:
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
        if not request.content_type.startswith("multipart/"):
            raise RequestError("Expected a multipart/form-data upload")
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
                        raise RequestError("Only one file can be uploaded per request")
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
                        raise RequestError(
                            f"Uploaded file is larger than the "
                            f"{MAX_UPLOAD_SIZE // (1024 * 1024)} MB limit",
                            413,
                        )
                elif part.name == "mac":
                    target = _mac_field("mac", await part.text())
                elif part.name == "device_name":
                    device_name = _text_field("device_name", await part.text())
                    if device_name:
                        target = self._resolve_device_name(device_name)
                elif part.name == "macs":
                    macs_str = await part.text()
                    try:
                        macs = json.loads(macs_str)
                    except ValueError:
                        macs = macs_str
                    targets = _mac_list_field("macs", macs)
                elif part.name == "all":
                    play_all = _bool_field("all", await part.text())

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
                raise RequestError("No file uploaded")

            _LOGGER.info("Saved uploaded file to: %s (%d bytes)", file_path, file_size)

            # Determine target(s)
            final_targets, validation_error = self._resolve_play_targets(
                target=target, targets=targets, play_all=play_all
            )
            if validation_error:
                raise RequestError(validation_error)

            _LOGGER.info("Received play request for uploaded file: %s", filename)
            return await self._play_and_build_response(
                str(file_path), final_targets, {"filename": filename}
            )
        finally:
            # Deletes this upload unless it is now playing, plus any earlier
            # uploads that have finished playing.
            if file_path is not None:
                self._pending_uploads.discard(file_path)
            self._cleanup_uploads()

    @json_endpoint("play_filename")
    async def handle_play_filename(self, request: web.Request, data: dict) -> dict:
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
        file_path = _text_field("file_path", data.get("file_path"))
        if not file_path:
            raise RequestError("file_path is required")

        # Determine target(s)
        target = None
        targets = None

        play_all = _bool_field("all", data.get("all"))
        macs = _mac_list_field("macs", data.get("macs"))
        device_name = _text_field("device_name", data.get("device_name"))
        mac = _mac_field("mac", data.get("mac"))
        if not play_all and macs:
            # Multiple specific targets
            targets = macs
        elif device_name:
            target = self._resolve_device_name(device_name)
        elif mac:
            # Single target by MAC
            target = mac

        final_targets, validation_error = self._resolve_play_targets(
            target=target, targets=targets, play_all=play_all
        )
        if validation_error:
            raise RequestError(validation_error)

        _LOGGER.info("Received play_filename request for: %s", file_path)
        return await self._play_and_build_response(
            file_path, final_targets, {"file_path": file_path}
        )

    @json_endpoint("stop", body="optional")
    async def handle_stop(self, request: web.Request, data: dict) -> dict:
        """Handle POST /classic/stop endpoint.

        Expected JSON body (optional):
        {
            "mac": "optional_device_mac",  # Stop specific device
            "device_name": "optional_device_name"  # Find by name
        }
        Without mac or device_name, playback stops on all devices.

        Returns:
        {
            "success": true/false,
            "is_playing": true/false,
            "sessions": {...},
            "error": "error message if failed"
        }
        """
        device_name = _text_field("device_name", data.get("device_name"))
        target = _mac_field("mac", data.get("mac"))
        if device_name:
            target = self._resolve_device_name(device_name)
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
        return response_data

    @json_endpoint("disconnect", body="optional")
    async def handle_disconnect(self, request: web.Request, data: dict) -> dict:
        """Handle POST /classic/disconnect endpoint.

        Expected JSON body (optional):
        {
            "mac": "optional_device_mac",  # Disconnect specific device
            "device_name": "optional_device_name"  # Find by name
        }
        Without mac or device_name, all devices are disconnected.

        Returns:
        {
            "success": true/false,
            "connected": true/false,
            "error": "error message if failed"
        }
        """
        device_name = _text_field("device_name", data.get("device_name"))
        mac = _mac_field("mac", data.get("mac"))
        if device_name:
            mac = self._resolve_device_name(device_name)
        # If no MAC specified, disconnect all (mac=None)

        _LOGGER.info("Received disconnect request for: %s", mac or "all devices")
        await self.audio_player.stop_keepalive(mac)
        success = await self.bt_manager.disconnect(mac)

        return {
            "success": success,
            "connected": bool(self.bt_manager.get_connected_devices()),
        }

    @json_endpoint("status", body="none")
    async def handle_status(self, request: web.Request, data: None) -> dict:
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
        connected_devices = self.bt_manager.get_connected_devices()
        playback_sessions = self.audio_player.get_all_sessions()

        return {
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

    @json_endpoint("health", body="none")
    async def handle_health(self, request: web.Request, data: None) -> dict:
        """Handle GET /health endpoint.

        Simple health check endpoint.

        Returns:
        {
            "status": "ok"
        }
        """
        return {"status": "ok"}

    @json_endpoint("link_quality", body="none")
    async def handle_link_quality(self, request: web.Request, data: None) -> dict:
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
        address = _mac_field("address", request.query.get("address"))
        if not address:
            raise RequestError("address is required")

        try:
            links = await async_get_link_info(address)
        except ValueError:
            raise RequestError(
                "Query parameter 'address' must be a MAC address"
            ) from None
        except MgmtPermissionError:
            if not self._link_quality_denied_logged:
                self._link_quality_denied_logged = True
                _LOGGER.warning(
                    "Reading link quality needs root or CAP_NET_ADMIN "
                    "(run the server as root or in the privileged container)"
                )
            raise RequestError(
                "Server lacks permission to read link quality", 403
            ) from None
        except Exception as exc:
            # Polled: log an error only when it changes
            error = f"{type(exc).__name__}: {exc}"
            if error != self._link_quality_last_error:
                self._link_quality_last_error = error
                _LOGGER.warning(
                    "Failed to read link quality for %s: %s", address, error
                )
            _LOGGER.debug("Link quality error details", exc_info=True)
            raise RequestError(str(exc), 500) from exc

        self._link_quality_last_error = None
        return {
            "address": address,
            "connected": bool(links),
            "links": links,
        }

    @json_endpoint("ble/scan_devices", body="none")
    async def handle_ble_scan_devices(self, request: web.Request, data: None) -> dict:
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
        name_filter = _text_field("name_filter", request.query.get("name_filter"))
        timeout = _number_field(
            "timeout",
            request.query.get("timeout"),
            default=10.0,
            maximum=MAX_SCAN_TIMEOUT,
        )

        devices = await self.ble_manager.scan_devices(
            name_filter=name_filter, timeout=timeout
        )
        return {
            "success": True,
            "devices": devices,
            "count": len(devices),
        }

    @json_endpoint("ble/connect")
    async def handle_ble_connect(self, request: web.Request, data: dict) -> dict:
        """Handle POST /ble/connect endpoint.

        Expected JSON body:
        {
            "address": "AA:BB:CC:DD:EE:FF",  # this or name_filter is required
            "name_filter": "Ultra Skelly",  # name substring, used without address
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
            "mtu": 517,  # BLE MTU size in bytes
            "error": "error message if failed"
        }
        """
        address = _mac_field("address", data.get("address"))
        name_filter = _text_field("name_filter", data.get("name_filter"))
        if not address and not name_filter:
            raise RequestError("address or name_filter is required")
        timeout = _number_field(
            "timeout",
            data.get("timeout"),
            default=10.0,
            maximum=MAX_BLE_CONNECT_TIMEOUT,
        )
        live_address = _hint_mac_field("live_address", data.get("live_address"))
        self._remember_live_address(address, live_address)

        # Classic discovery on the same adapter can hold up the LE
        # connect, so pause it like during playback
        try:
            await self.bt_manager.pause_background_scanner()
            session_id, device_address, mtu = await self.ble_manager.create_session(
                address=address, name_filter=name_filter, timeout=timeout
            )
        finally:
            await self.bt_manager.resume_background_scanner()

        session_info = self.ble_manager.get_session_info(session_id) or {}
        response_data = {
            "success": True,
            "session_id": session_id,
            "address": device_address,
            "adapter": session_info.get("adapter"),
            "mtu": mtu,
        }
        return response_data

    @json_endpoint("ble/send_command")
    async def handle_ble_send_command(self, request: web.Request, data: dict) -> dict:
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
        command_hex = _text_field("command", data.get("command"))
        if not command_hex:
            raise RequestError("command is required")

        session_id, session_error = self._resolve_single_session_id(
            _text_field("session_id", data.get("session_id"))
        )
        if session_error:
            raise RequestError(session_error)

        # Convert hex string to bytes (remove spaces and convert)
        try:
            cmd_bytes = bytes.fromhex(command_hex.replace(" ", ""))
        except ValueError as exc:
            raise RequestError(f"Invalid hex string: {exc}") from None

        await self.ble_manager.send_command(session_id, cmd_bytes)
        return {"success": True}

    @json_endpoint(
        "ble/notifications",
        body="none",
        # Polled: a dropped BLE link fails every poll until the client
        # reconnects
        runtime_log_level=logging.DEBUG,
        error_fields=_notifications_error_fields,
    )
    async def handle_ble_notifications(self, request: web.Request, data: None) -> dict:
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
        # A bad value, an unknown session or a disconnected BLE device is a
        # ValueError or RuntimeError: 400 with the empty notification fields
        since = _sequence_field("since", request.query.get("since"))
        timeout = _number_field(
            "timeout",
            request.query.get("timeout"),
            default=30.0,
            maximum=MAX_POLL_TIMEOUT,
        )

        session_id, session_error = self._resolve_single_session_id(
            _text_field("session_id", request.query.get("session_id"))
        )
        if session_error:
            raise RequestError(session_error)

        response_data = await self.ble_manager.get_notifications(
            session_id, since, timeout
        )
        # Add success field for client compatibility
        response_data["success"] = True
        return response_data

    @json_endpoint("ble/disconnect")
    async def handle_ble_disconnect(self, request: web.Request, data: dict) -> dict:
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
        session_id, session_error = self._resolve_single_session_id(
            _text_field("session_id", data.get("session_id"))
        )
        if session_error:
            raise RequestError(session_error)

        await self.ble_manager.disconnect_session(session_id)
        return {"success": True}

    @json_endpoint(
        "ble/sessions", body="none", error_fields=lambda request: {"sessions": []}
    )
    async def handle_ble_sessions(self, request: web.Request, data: None) -> dict:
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
                    "is_connected": true,
                    "adapter": "hci0"
                },
                ...
            ]
        }
        """
        return {"sessions": self.ble_manager.list_sessions()}

    async def _on_startup(self, app: web.Application) -> None:
        """Called when application starts."""
        await self.ble_manager.start()
        _LOGGER.info("BLE session manager started")
        await self.bt_manager.start_background_scanner()
        _LOGGER.info("Bluetooth Classic background scanner started")
        try:
            await self.bt_manager.start_link_watch()
        except Exception:
            # Then only the scanner's stale check notices dropped links
            _LOGGER.exception("Could not watch for dropped live links")

    async def _on_live_link_lost(self, mac: str) -> None:
        """End playback and the keep-alive on a Skelly whose live link dropped.

        pw-play doesn't notice its sink going away: it played the rest of the
        clip into nothing (or PipeWire moved it to another speaker), and
        status reported the Skelly as playing all that time.
        """
        if self._shutting_down:
            return
        if self.audio_player.is_playing(mac):
            _LOGGER.info("Stopping playback on %s, as its live link dropped", mac)
        await self.audio_player.stop(mac)
        await self.audio_player.stop_keepalive(mac)
        # A play without a target went to the default sink, which may well
        # have been this Skelly; there is no telling which speaker it was
        if self.audio_player.is_playing("default"):
            _LOGGER.info(
                "Stopping playback on the default sink, as the live link of %s dropped",
                mac,
            )
            await self.audio_player.stop("default")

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
        """Called when application shuts down.

        Every step runs even if an earlier one fails: a skipped BLE stop
        leaves the devices' links up in BlueZ. Audio goes first, so pw-play
        and the uploads are gone whatever happens to Bluetooth.
        """
        self._shutting_down = True
        steps = (
            (self.bt_manager.stop_link_watch, "Live link watch stopped"),
            (self._cancel_volume_tasks, "Volume tasks ended"),
            (self._stop_audio, "Audio playback stopped and uploaded files deleted"),
            (
                self.bt_manager.stop_background_scanner,
                "Bluetooth Classic background scanner stopped",
            ),
            (self.ble_manager.stop, "BLE session manager stopped"),
        )
        cancelled = False
        for step, done_message in steps:
            try:
                await step()
            except asyncio.CancelledError:
                # Finish the cleanup first, then pass the cancellation on
                _LOGGER.warning("Shutdown step %s was cancelled", step.__name__)
                cancelled = True
            except Exception:
                _LOGGER.exception("Shutdown step %s failed", step.__name__)
            else:
                _LOGGER.info(done_message)
        if cancelled:
            raise asyncio.CancelledError

    async def _cancel_volume_tasks(self) -> None:
        """End the volume tasks: they may poll PipeWire for a while yet."""
        volume_tasks = list(self._volume_tasks)
        for task in volume_tasks:
            task.cancel()
        await asyncio.gather(*volume_tasks, return_exceptions=True)

    async def _stop_audio(self) -> None:
        """Stop playback and keep-alives and delete the uploaded files."""
        try:
            await self.audio_player.close()
        finally:
            shutil.rmtree(self.app["upload_dir"], ignore_errors=True)


if __name__ == "__main__":
    # `python -m skelly_ultra_srv.server`, as older setups start it. This
    # file then runs as __main__, and cli imports it a second time as
    # skelly_ultra_srv.server; only that second copy is used.
    from .cli import main

    main()
