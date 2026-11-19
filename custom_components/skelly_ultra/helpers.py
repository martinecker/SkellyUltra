"""Helper functions for Skelly Ultra integration."""

from __future__ import annotations

import logging
from collections.abc import Collection
from pathlib import Path
from typing import Any, cast

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ADDRESS
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo

from .const import (
    CONF_DEVICE_TYPE,
    CONF_SERVER_URL,
    CONF_USE_BLE_PROXY,
    DEVICE_PROFILES,
    DEVICE_TYPE_SKELLY,
    DOMAIN,
)
from .data import SkellyNotFoundError, get_skelly_data, skelly_entries


def device_config_entry_ids(device: dr.DeviceEntry) -> set[str]:
    """Return the IDs of the config entries a device belongs to.

    Newer HA has config_entry_id (one entry per device) and deprecates
    config_entries; older HA has only config_entries. A device ID from
    before HA split shared devices still finds a stand-in whose
    config_entry_id is only the old primary entry, so all its entries are
    used then (HA doesn't warn about config_entries for those).
    """
    if hasattr(device, "config_entry_id") and not getattr(
        device, "is_composite_device", False
    ):
        return {device.config_entry_id} if device.config_entry_id else set()
    return set(device.config_entries)


def resolve_skelly(
    hass: HomeAssistant,
    *,
    device_id: str | None = None,
    entity_id: str | None = None,
    entry_id: str | None = None,
    loaded: Collection[str] | None = None,
) -> tuple[str, str | None]:
    """Return the config entry ID and device ID of the Skelly a call targets.

    The target is a device_id, an entity_id (of an entity on the Skelly's
    device) or a config entry_id, tried in that order. Without any, the only
    loaded Skelly is used. Only loaded Skellys count: by default the
    entries that are set up (skelly_entries), or the IDs in loaded. The
    device ID is None when the target was an entry_id or the only Skelly. Raises
    SkellyNotFoundError saying why the target couldn't be found.
    """
    if loaded is None:
        loaded = [entry.entry_id for entry in skelly_entries(hass)]
    if not device_id and entity_id:
        entity = er.async_get(hass).async_get(entity_id)
        if entity is None:
            raise SkellyNotFoundError(f"Entity {entity_id} not found")
        if not entity.device_id:
            raise SkellyNotFoundError(f"Entity {entity_id} has no device")
        device_id = entity.device_id

    if device_id:
        device = dr.async_get(hass).async_get(device_id)
        if device is None:
            raise SkellyNotFoundError(f"Device {device_id} not found")
        for candidate in sorted(device_config_entry_ids(device)):
            if candidate in loaded:
                return candidate, device_id
        raise SkellyNotFoundError(f"Device {device_id} is not a loaded Skelly")

    if entry_id:
        if entry_id not in loaded:
            raise SkellyNotFoundError(f"Config entry {entry_id} is not a loaded Skelly")
        return entry_id, None

    if len(loaded) == 1:
        return next(iter(loaded)), None
    if not loaded:
        raise SkellyNotFoundError("No Skelly is loaded")
    raise SkellyNotFoundError(
        "More than one Skelly is loaded; give a device_id or entity_id"
    )


class DeviceLoggerAdapter(logging.LoggerAdapter):
    """Logger adapter that prefixes messages with the device name."""

    def process(
        self, msg: str, kwargs: dict[str, Any]
    ) -> tuple[str, dict[str, Any]]:  # pragma: no cover - standard logging behavior
        extra = cast(dict[str, Any], self.extra or {})
        device_name = extra.get("device_name") or "Unknown Skelly"
        return f"[{device_name}] {msg}", kwargs


def get_device_profile(entry: ConfigEntry) -> dict:
    """Return the DEVICE_PROFILES entry for a config entry, defaulting to Skelly."""
    device_type = entry.data.get(CONF_DEVICE_TYPE, DEVICE_TYPE_SKELLY)
    return DEVICE_PROFILES.get(device_type, DEVICE_PROFILES[DEVICE_TYPE_SKELLY])


# Light effect speed scales. The UI scale (Effect Speed number entities and
# edit_file) runs from 0 slowest to MAX_UI_EFFECT_SPEED fastest. The device
# uses the inverse, 0 fastest to 10 slowest, the range the manufacturer's app
# uses. The device takes values up to 254, and also reports 255 for fastest.
MAX_UI_EFFECT_SPEED = 10


def ui_speed_to_device(speed: int) -> int:
    """Convert an effect speed from the UI scale to the device's scale."""
    return MAX_UI_EFFECT_SPEED - speed


def device_speed_to_ui(speed: int) -> int:
    """Convert an effect speed from the device's scale to the UI scale.

    A device speed slower than the UI's slowest (11-254, set by older
    versions or other tools) shows as the slowest, 0.
    """
    if speed >= 255:  # also fastest, like 0
        return MAX_UI_EFFECT_SPEED
    return max(0, MAX_UI_EFFECT_SPEED - speed)


def movement_bits(profile: dict, parts: list[str]) -> int:
    """Return the movement bitfield for a list of the profile's parts."""
    bits_by_part = {m["part"]: m["bit"] for m in profile["movements"]}
    unknown = [part for part in parts if part not in bits_by_part]
    if unknown:
        raise HomeAssistantError(
            f"Unknown movement part(s) {', '.join(unknown)} for this device; "
            f"use {', '.join(bits_by_part)}"
        )
    bits = 0
    for part in parts:
        bits |= bits_by_part[part]
    return bits


def movement_parts(profile: dict, bits: int) -> list[str]:
    """Return the profile's movement parts set in a movement bitfield.

    The inverse of movement_bits. A part with bit 255 ("all") is returned
    alone, and only when the bitfield is exactly 255, as the movement
    switches do.
    """
    movements = profile["movements"]
    if bits == 255 and any(m["bit"] == 255 for m in movements):
        return [m["part"] for m in movements if m["bit"] == 255]
    return [m["part"] for m in movements if m["bit"] != 255 and bits & m["bit"]]


def files_updated_signal(entry_id: str) -> str:
    """Return the dispatcher signal sent when an entry's file state changes.

    Sent by the file transfer progress sensor; the files websocket
    subscription listens for it next to the coordinator's updates.
    """
    return f"{DOMAIN}_files_updated_{entry_id}"


def get_eye_icon_path(profile: dict, eye_icon: int) -> Path | None:
    """Return the image path for a 1-based eye icon index, or None if out of range."""
    if not profile.get("image_folder") or not 1 <= eye_icon <= len(
        profile.get("eye_icons", [])
    ):
        return None
    return (
        Path(__file__).parent
        / "images"
        / profile["image_folder"]
        / f"eye_icon_{eye_icon}.png"
    )


def device_type_from_ble_name(name: str) -> str | None:
    """Return the device type key whose ble_names substring matches name, or None."""
    name_lower = name.lower()
    for device_type, profile in DEVICE_PROFILES.items():
        if any(f in name_lower for f in profile["ble_names"]):
            return device_type
    return None


def build_device_identifier(
    device_name: str, address: str, server_url: str | None = None
) -> str:
    """Build a consistent device identifier for Skelly Ultra devices.

    Args:
        device_name: The BLE device name (e.g., "Animated Skelly")
        address: The BLE MAC address
        server_url: Optional REST server URL (used when in BLE proxy mode)

    Returns:
        A formatted identifier string:
        - BLE proxy mode: "<name> (<address> via <server_url>)"
        - Direct BLE mode: "<name> (<address>)"
    """
    if server_url:
        # BLE proxy mode: include server URL in the identifier
        return f"{device_name} ({address} via {server_url})"
    # Direct BLE mode: just name and address
    return f"{device_name} ({address})"


def get_device_info(hass: HomeAssistant, entry: ConfigEntry) -> DeviceInfo | None:
    """Create DeviceInfo for a Skelly device from config entry.

    Args:
        hass: HomeAssistant instance to access integration data.
        entry: ConfigEntry containing device configuration.

    Returns:
        DeviceInfo with device name and address identifier, or None if address is None.

    Note:
        For BLE proxy connections, the identifier includes both the address and server URL
        to differentiate between the same device accessed via different proxies.
        For direct BLE connections, only the MAC address is used as the identifier.
    """
    # Get address from entry data or the entry's adapter
    address = entry.data.get(CONF_ADDRESS)
    if not address and (data := get_skelly_data(hass, entry.entry_id)) is not None:
        address = data.adapter.address

    if not address:
        return None

    # Check if using BLE proxy mode
    use_ble_proxy = entry.data.get(CONF_USE_BLE_PROXY, False)

    # Create different identifiers for proxy vs direct connections
    # Note: This is the device registry identifier, not the user-facing title
    if use_ble_proxy:
        # Include server URL in identifier for proxy connections
        server_url = entry.data.get(CONF_SERVER_URL, "")
        # Use a composite identifier: "proxy:{address}@{server_url}"
        identifier = f"proxy:{address}@{server_url}"
    else:
        # Direct BLE connection - use MAC address only
        identifier = address

    # Always use entry.title for device name, with fallback to identifier-based name
    device_name = entry.title or f"Skelly Ultra {identifier}"

    profile = get_device_profile(entry)
    model_name = profile["display_name"]

    return DeviceInfo(
        name=device_name,
        identifiers={(DOMAIN, identifier)},
        manufacturer="Seasonal Visions International/Home Depot",
        model=model_name,
    )


def get_device_name(entry: ConfigEntry, device_info: DeviceInfo | None) -> str:
    """Derive a device-friendly name for logging and display."""

    if device_info:
        # DeviceInfo is a TypedDict (a plain dict at runtime, no attribute
        # access), so it must be read via mapping access.
        device_name = device_info.get("name")
        if device_name:
            return cast(str, device_name)

    if entry.title:
        return entry.title

    return "Skelly Ultra"
