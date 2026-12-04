"""Background discovery of classic devices, for looking them up by name."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable

from dbus_fast.errors import DBusError

from .bluez_client import BluezClient
from .bluez_discovery import run_discovery_call
from .name_match import match_name

_LOGGER = logging.getLogger(__name__)

# How long each background discovery runs, and the pause between them
SCAN_DURATION = 15.0
SCAN_INTERVAL = 5.0
# How long a lookup by name discovers when the name isn't cached
NAME_LOOKUP_SCAN_DURATION = 5.0
# How long a device's name stays cached after a discovery last listed it.
# BlueZ lists paired devices even when they are out of range, so theirs stay.
NAME_CACHE_TIMEOUT = 300.0


class ClassicScanner:
    """Discovers on all adapters in turns and caches device names.

    Before each discovery it awaits on_cycle (the manager's check of its
    connections).
    """

    def __init__(
        self,
        client: BluezClient,
        on_cycle: Callable[[], Awaitable[None]],
        *,
        allowed: bool = True,
    ) -> None:
        """Scan through client once start() is called, if allowed."""
        self._client = client
        self._on_cycle = on_cycle
        self._allowed = allowed
        self._task: asyncio.Task | None = None
        self._running = False
        self._paused = False
        self._holds = 0  # Pending pauses (playback, BLE connects, pairing)
        # MAC address -> (device name, loop time a discovery last listed it)
        self._names: dict[str, tuple[str, float]] = {}
        self._background_tasks: set[asyncio.Task] = set()

    async def start(self) -> None:
        """Start scanning in the background."""
        if not self._allowed:
            _LOGGER.debug("Background scanner disabled for this instance")
            return
        self._running = True
        if self._task and not self._task.done():
            return

        self._task = asyncio.create_task(self._scan_loop())
        self._task.add_done_callback(self._on_task_done)
        _LOGGER.info("Started background Bluetooth scanner")

    async def stop(self) -> None:
        """Stop scanning."""
        task = self._task
        if task:
            self._running = False
            task.cancel()
            try:
                # wait() doesn't raise the scanner's own CancelledError, so
                # only a cancellation of the caller (e.g. an abandoned
                # request) ends it early. Checking current_task().cancelling()
                # instead misfired at shutdown: aiohttp runs the app's
                # cleanup in its main task after cancelling that task.
                await asyncio.wait({task})
            finally:
                self._task = None
            if not task.cancelled() and (exc := task.exception()) is not None:
                _LOGGER.debug("Background Bluetooth scanner had failed: %s", exc)
            _LOGGER.info("Stopped background Bluetooth scanner")

    async def pause(self) -> None:
        """Stop scanning until resume().

        Pauses are counted (playback and BLE connects can overlap), so each
        call needs one resume().
        """
        self._holds += 1
        if self._task and not self._task.done():
            _LOGGER.info("Pausing background Bluetooth scanner")
            # Set first, so resume restarts it even if stopping raises
            self._paused = True
            await self.stop()

    async def resume(self) -> None:
        """Restart scanning if pause() stopped it."""
        self._holds = max(0, self._holds - 1)
        if self._holds:
            return
        if self._paused:
            self._paused = False
            _LOGGER.info("Resuming background Bluetooth scanner")
            await self.start()

    def _on_task_done(self, task: asyncio.Task) -> None:
        """Restart scanner if it unexpectedly stops while allowed to run."""
        if not self._allowed or not self._running:
            return

        if task.cancelled():
            _LOGGER.debug("Background scanner task cancelled")
            return

        exc = task.exception()
        if exc:
            _LOGGER.warning("Background scanner stopped due to error: %s", exc)

        # Best effort restart
        restart_task = asyncio.create_task(self.start())
        restart_task.add_done_callback(self._background_tasks.discard)
        self._background_tasks.add(restart_task)

    async def _scan(self, duration: float) -> None:
        """Discover on all adapters for duration and cache the names seen."""
        adapter_paths = await self._client.refresh_adapters()

        _LOGGER.debug(
            "Discovering on %d adapter(s) for %.1f seconds",
            len(adapter_paths),
            duration,
        )
        started = await self._client.start_discovery(adapter_paths)
        try:
            await asyncio.sleep(duration)
            devices = await self._client.discovered_devices()
            now = asyncio.get_running_loop().time()
            for mac_address, device_name in devices.items():
                if not device_name:
                    continue
                self._names[mac_address] = (device_name, now)
                _LOGGER.debug("Cached device: %s -> %s", device_name, mac_address)
        finally:
            await self._client.stop_discovery(started)

    async def _scan_loop(self) -> None:
        """Check the connections and discover, until stopped."""
        _LOGGER.info("Background Bluetooth scanner started")
        self._running = True

        try:
            while self._running:
                try:
                    # Connections first, to catch stale ones quickly
                    await self._on_cycle()
                    await self._scan(SCAN_DURATION)
                    await asyncio.sleep(SCAN_INTERVAL)

                except asyncio.CancelledError:
                    _LOGGER.info("Background scanner cancelled")
                    raise
                except Exception:
                    _LOGGER.exception("Error in background scanner, will retry")
                    await asyncio.sleep(10)
        finally:
            # Cleanup: stop scanning
            try:
                adapter_paths = await self._client.adapter_paths()
            except Exception:  # noqa: BLE001 - best-effort cleanup
                adapter_paths = []

            for adapter_path in adapter_paths:
                with contextlib.suppress(DBusError, RuntimeError, TimeoutError):
                    adapter = await self._client.adapter(adapter_path)
                    await run_discovery_call(adapter.call_stop_discovery)

            _LOGGER.info("Background Bluetooth scanner stopped")

    def _cached_mac(self, device_name: str) -> str | None:
        """Return the MAC of the cached device with this name (see match_name).

        Drops expired entries first, unless scanning is paused: nothing
        refreshes them then, and a lookup would have to discover during
        playback, which the pause avoids.

        Raises:
            RuntimeError: If several cached devices have the name
        """
        if not self._holds:
            oldest = asyncio.get_running_loop().time() - NAME_CACHE_TIMEOUT
            self._names = {
                mac: (name, seen)
                for mac, (name, seen) in self._names.items()
                if seen >= oldest
            }
        macs = match_name(
            device_name, ((name, mac) for mac, (name, _) in self._names.items())
        )
        if len(macs) > 1:
            raise RuntimeError(
                f"Several devices are named {device_name}: {', '.join(sorted(macs))}"
                "; use the MAC"
            )
        return macs[0] if macs else None

    async def mac_by_name(self, device_name: str) -> str:
        """Return the MAC of the device with this name (see match_name).

        Waits up to 10 s for the background scan if it runs, then discovers
        on its own.

        Raises:
            RuntimeError: If no device or several devices have the name, or
                discovery fails
        """
        _LOGGER.debug("Looking up device by name: %s", device_name)

        if mac_address := self._cached_mac(device_name):
            _LOGGER.info(
                "Found device %s in cache with MAC: %s", device_name, mac_address
            )
            return mac_address

        if self._running:
            _LOGGER.info(
                "Device %s not in cache, waiting up to 10 seconds for background scan",
                device_name,
            )
            for i in range(20):  # Check every 0.5 seconds for 10 seconds
                await asyncio.sleep(0.5)
                if mac_address := self._cached_mac(device_name):
                    _LOGGER.info(
                        "Found device %s in cache with MAC: %s (after %s seconds)",
                        device_name,
                        mac_address,
                        (i + 1) * 0.5,
                    )
                    return mac_address

        _LOGGER.info(
            "Device %s not found in cache, performing manual scan", device_name
        )

        try:
            await self._scan(NAME_LOOKUP_SCAN_DURATION)
        except RuntimeError:
            # Already an error for the caller; DiscoveryTimeoutError is also a
            # TimeoutError (an OSError), which the next clause would wrap
            raise
        except (DBusError, OSError) as exc:
            _LOGGER.exception("Failed to discover device by name")
            raise RuntimeError("Failed to discover device by name") from exc

        if mac_address := self._cached_mac(device_name):
            _LOGGER.info("Found device %s with MAC: %s", device_name, mac_address)
            return mac_address

        error_msg = f"Could not find device with name: {device_name}"
        _LOGGER.error(error_msg)
        raise RuntimeError(error_msg)
