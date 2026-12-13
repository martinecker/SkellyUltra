"""Format the device: erase every file, the default sounds included.

The format_device action (which the Skelly panel's Format button calls)
and the Format Device button both come here. The
app calls this a factory reset (C8, PROTOCOL.md section 12). It can't be
undone, and the default sounds can't be downloaded from the device first.
"""

from __future__ import annotations

import logging

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .data import skelly_data
from .skelly_ultra_pkg.client import ConnectionLostError

_LOGGER = logging.getLogger(__name__)

# How long the Format Device button stays armed after its first press
FORMAT_CONFIRM_SECONDS = 30

FORMAT_WARNING = (
    "Formatting erases every file on the Skelly, the default sounds included, "
    "and can't be undone. Press Format Device again within "
    f"{FORMAT_CONFIRM_SECONDS} seconds to format it."
)


async def async_format_device(hass: HomeAssistant, entry_id: str) -> None:
    """Erase every file on the device and read the file list again.

    Refuses while the device plays a file and holds the action lock
    throughout. HA forgets the jaw settings it remembered for the erased
    files; the saved copies in the upload folder are kept, so the clips can
    be uploaded again. Raises HomeAssistantError on any failure.
    """
    data = skelly_data(hass, entry_id)
    adapter = data.adapter
    coordinator = data.coordinator

    try:
        async with coordinator.action_lock:
            if not adapter.client.is_connected:
                raise HomeAssistantError("The device is not connected")
            if coordinator.playback_active:
                raise HomeAssistantError(
                    "The device is playing a file, so it can't be formatted now. "
                    "Try again once playback has stopped."
                )
            # The files about to go, so their jaw settings can be forgotten
            await coordinator.async_refresh_file_list(lock_held=True)
            erased = [(f.cluster, f.name) for f in coordinator.file_list]

            _LOGGER.warning(
                "Formatting the device for entry %s: erasing %d listed files",
                entry_id,
                len(erased),
            )
            success = await adapter.client.format_device_with_confirmation(
                timeout=30.0
            )
            if not success:
                raise HomeAssistantError("The device reported the format failed")
            _LOGGER.warning("Device formatted for entry %s", entry_id)

            if data.jaw is not None:
                for cluster, name in erased:
                    await data.jaw.async_forget(cluster, name)

            # Read the file count first: with no files the device may send no
            # file info at all, and the list read would only time out
            cap = await coordinator.async_read_capacity()
            _LOGGER.warning(
                "After the format the device reports %d files and %d KB free",
                cap.file_count,
                cap.capacity_kb,
            )
            if cap.file_count:
                await coordinator.async_refresh_file_list(lock_held=True)
            else:
                coordinator.clear_file_list()

    except HomeAssistantError:
        raise
    except ConnectionLostError:
        raise HomeAssistantError(
            "Lost connection to the device while waiting for the format to finish"
        ) from None
    except TimeoutError:
        raise HomeAssistantError(
            "Timeout waiting for the device to confirm the format"
        ) from None
    except Exception as exc:
        _LOGGER.exception("Failed to format the device")
        raise HomeAssistantError(f"Failed to format the device: {exc}") from exc
