"""Formatting a Skelly's storage (C8), and the one-time codes that allow it.

A format can't be undone (see commands.format_device for what it does), so
it is no action: only a person can start it, from the panel's confirm dialog
or the Format step of the entry's Configure dialog. The panel first asks for
a code (websocket skelly_ultra/device/format_code), then formats with it
(skelly_ultra/device/format). A code works once, for one entry, and only for
FORMAT_CODE_SECONDS.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN
from .data import skelly_data
from .skelly_ultra_pkg.client import ConnectionLostError
from .uploads import FILE_TRANSFERS_KEY

_LOGGER = logging.getLogger(__name__)

# How long a format code works
FORMAT_CODE_SECONDS = 30.0
# How long the device may take to report the format done
FORMAT_TIMEOUT = 30.0
# How long to wait for other work with the device (a poll, a file list read)
# to end before formatting
LOCK_WAIT = 10.0

# entry_id -> (code, monotonic time it stops working)
_CODES_KEY = f"{DOMAIN}_format_codes"


@callback
def async_new_format_code(hass: HomeAssistant, entry_id: str) -> str:
    """Return a new code that allows one format of the entry's device.

    It replaces the entry's earlier code, if any.
    """
    code = secrets.token_urlsafe(16)
    codes: dict[str, tuple[str, float]] = hass.data.setdefault(_CODES_KEY, {})
    codes[entry_id] = (code, time.monotonic() + FORMAT_CODE_SECONDS)
    return code


@callback
def async_use_format_code(hass: HomeAssistant, entry_id: str, code: str) -> bool:
    """Return True if code is the entry's current code and still works.

    Any try uses the entry's code up, so a wrong guess needs a new code.
    """
    stored = hass.data.get(_CODES_KEY, {}).pop(entry_id, None)
    if stored is None:
        return False
    expected, expires = stored
    return (
        secrets.compare_digest(code.encode(), expected.encode())
        and time.monotonic() < expires
    )


async def async_format_device(hass: HomeAssistant, entry_id: str) -> None:
    """Format the entry's device, then read its files and state again.

    Refused while a file transfer runs or the device plays a file. Raises
    HomeAssistantError if refused, or if the format failed or its result
    didn't arrive.
    """
    data = skelly_data(hass, entry_id)
    adapter, coordinator = data.adapter, data.coordinator
    if hass.data.get(FILE_TRANSFERS_KEY, {}).get(entry_id) is not None:
        raise HomeAssistantError(
            "A file transfer is running. Try again once it has finished."
        )
    # Set once the device may have formatted: its state is read again then
    may_have_formatted = False
    try:
        await _async_format_locked(coordinator, adapter, entry_id)
        may_have_formatted = True
    except _MayHaveFormattedError:
        may_have_formatted = True
        raise
    finally:
        if may_have_formatted:
            # Show mode (on after a format), the names, the capacity and the
            # play order; the show mode issue says how to leave show mode
            await coordinator.async_request_refresh(force_immediate=True)


class _MayHaveFormattedError(HomeAssistantError):
    """The format's result is unknown: the device may have formatted."""


async def _async_format_locked(coordinator: Any, adapter: Any, entry_id: str) -> None:
    """Format while holding the action lock, then read the file list again."""
    # Keeps polls, file list reads and uploads out while the device formats.
    # Waits only briefly for it: an upload holds it for minutes, and a format
    # long after the person confirmed it could delete the file just sent.
    try:
        async with asyncio.timeout(LOCK_WAIT):
            await coordinator.action_lock.acquire()
    except TimeoutError:
        raise HomeAssistantError(
            "The device is busy (sending or reading files). Try again in a moment."
        ) from None
    try:
        if not adapter.client.is_connected:
            raise HomeAssistantError("The device is not connected")
        if coordinator.playback_active:
            raise HomeAssistantError(
                "The device is playing a file. Try again once playback has stopped."
            )
        _LOGGER.warning("Formatting the device of entry %s", entry_id)
        try:
            done = await adapter.client.format_device(timeout=FORMAT_TIMEOUT)
        except ConnectionLostError:
            raise _MayHaveFormattedError(
                "Lost the connection while the device formatted. It may have "
                "formatted anyway."
            ) from None
        except TimeoutError:
            # The files may be gone: show what the device has now
            await coordinator.async_refresh_file_list(lock_held=True)
            raise _MayHaveFormattedError(
                "The device didn't report the format's result. It may have "
                "formatted anyway."
            ) from None
        except HomeAssistantError:
            raise
        except Exception as err:
            _LOGGER.exception("Failed to format the device")
            raise _MayHaveFormattedError(
                f"Unexpected error: {err!r}. It may have formatted anyway."
            ) from err
        if not done:
            raise HomeAssistantError("The device reported that the format failed")
        _LOGGER.info("Formatted the device of entry %s", entry_id)
        await coordinator.async_refresh_file_list(lock_held=True)
    finally:
        coordinator.action_lock.release()
