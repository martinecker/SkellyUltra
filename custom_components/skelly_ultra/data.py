"""Per-entry runtime data of the Skelly Ultra integration."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .const import CONF_LIVE_MODE_MAC, DOMAIN

if TYPE_CHECKING:
    from .client_adapter import SkellyClientAdapter
    from .coordinator import SkellyCoordinator
    from .media_player import SkellyLiveMediaPlayer
    from .perform import PerformManager
    from .sensor import SkellyFileTransferProgressSensor


class SkellyNotFoundError(HomeAssistantError):
    """The Skelly an action or message targets couldn't be found."""


@dataclass
class SkellyData:
    """What a set-up Skelly entry keeps in entry.runtime_data."""

    adapter: SkellyClientAdapter
    coordinator: SkellyCoordinator
    perform: PerformManager
    # Registered by the entities when they're added, so a disabled one
    # (never added) isn't used
    live_media_player: SkellyLiveMediaPlayer | None = None
    transfer_sensor: SkellyFileTransferProgressSensor | None = None
    # Set at the start of tearing down, after the platforms unloaded; the
    # entry no longer counts as set up from then on
    unloading: bool = False


type SkellyConfigEntry = ConfigEntry[SkellyData]


def _active_data(entry: ConfigEntry) -> SkellyData | None:
    data = getattr(entry, "runtime_data", None)
    if not isinstance(data, SkellyData) or data.unloading:
        return None
    return data


def skelly_entries(hass: HomeAssistant) -> list[SkellyConfigEntry]:
    """Return the Skelly entries that are set up and not being torn down.

    This includes an entry still setting up its platforms, and one whose
    platforms failed to unload.
    """
    return [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if _active_data(entry) is not None
    ]


def get_skelly_data(hass: HomeAssistant, entry_id: str) -> SkellyData | None:
    """Return the runtime data of a set-up Skelly entry, or None."""
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN:
        return None
    return _active_data(entry)


def skelly_data(hass: HomeAssistant, entry_id: str) -> SkellyData:
    """Return the runtime data of a set-up Skelly entry.

    Raises SkellyNotFoundError if the entry isn't set up.
    """
    data = get_skelly_data(hass, entry_id)
    if data is None:
        raise SkellyNotFoundError(f"Config entry {entry_id} is not a loaded Skelly")
    return data


def live_mode_mac_owner(
    hass: HomeAssistant,
    mac: str,
    *,
    exclude: str | None = None,
    live_name: str | None = None,
) -> ConfigEntry | None:
    """Return the Skelly entry whose live mode uses mac, if any.

    An entry uses a MAC that its live mode is connected to, connecting to or
    connected to before (kept in its data, also while it isn't set up). The
    entry with the id exclude doesn't count. With live_name, an entry set up
    under another live name doesn't count either: the device at mac carries
    live_name now, so that entry's claim is out of date.
    """
    mac = mac.upper()
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.entry_id == exclude:
            continue
        data = _active_data(entry)
        saved = (entry.data.get(CONF_LIVE_MODE_MAC) or "").upper() == mac
        in_use = data is not None and mac in data.adapter.client.live_macs_in_use
        if not (saved or in_use):
            continue
        if live_name is not None and data is not None and data.coordinator.data:
            other_name = data.coordinator.data.get("live_name")
            if other_name and other_name.casefold() != live_name.casefold():
                continue
        return entry
    return None
