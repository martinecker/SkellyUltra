"""Websocket API for a Skelly Ultra file manager frontend.

skelly_ultra/files/list returns a device's files with their settings, the
play order, the free storage, the transfer state and the device profile
metadata a UI needs to edit files. skelly_ultra/files/subscribe sends the
same payload right away and again whenever it changes.
skelly_ultra/devices/list returns the loaded Skellies, for a device picker.

These commands only read. Changes go through the skelly_ultra.* actions,
so automations and the UI share one path. The exceptions are fixes and steps
no automation should take: skelly_ultra/files/shorten_play_order, and the
format of a device, which needs a code from skelly_ultra/device/format_code
(see device_format.py) and an admin.
"""

from __future__ import annotations

import hashlib
import logging
import time
from functools import partial
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import CONF_DEVICE_TYPE, DEVICE_TYPE_SKELLY, DOMAIN
from .skelly_ultra_pkg.constants import MAX_FILENAME_LENGTH, MAX_PLAY_ORDER_LENGTH
from .data import SkellyNotFoundError, get_skelly_data, skelly_data, skelly_entries
from .device_format import (
    FORMAT_CODE_SECONDS,
    async_format_device,
    async_new_format_code,
    async_use_format_code,
)
from .file_order import async_shorten_play_order
from .helpers import (
    MAX_UI_EFFECT_SPEED,
    device_speed_to_ui,
    files_updated_signal,
    get_device_profile,
    movement_parts,
    resolve_skelly,
)
from .light_scenes import LIGHT_SCENE_OPTIONS, scene_colors
from .select import BITRATE_OPTIONS
from .sensor import idle_transfer_state
from .skelly_ultra_pkg.audio_processor import AudioProcessor
from .skelly_ultra_pkg.file_transfer import FileTransferManager

_LOGGER = logging.getLogger(__name__)

# The images/ folder: eye icons (<image_folder>/eye_icon_<n>.png) and movement
# icons (<image_folder>/movement_<part>.png) of each device profile
IMAGE_URL = f"/{DOMAIN}/images"
IMAGE_DIR = Path(__file__).parent / "images"

# Folder in the "local" media directory (My media) that a UI uploads files to
# before sending them to a Skelly. Uploaded files stay there, so they can be
# sent again from the media library.
UPLOAD_FOLDER = DOMAIN
LOCAL_MEDIA_DIR = "local"

_REGISTERED_KEY = f"{DOMAIN}_websocket_registered"
# Media source ID of the upload folder, or None if there is none
_UPLOAD_TARGET_KEY = f"{DOMAIN}_upload_target"
# Image path (relative to IMAGE_DIR) -> short hash of its content
_IMAGE_VERSIONS_KEY = f"{DOMAIN}_image_versions"
# entry_id -> {subscription end callbacks}, to end them when the entry unloads
_SUBSCRIPTIONS_KEY = f"{DOMAIN}_file_subscriptions"

_TARGET_SCHEMA = {
    vol.Exclusive("entry_id", "target"): str,
    vol.Exclusive("device_id", "target"): str,
}


async def async_setup_websocket_api(hass: HomeAssistant) -> None:
    """Register the websocket commands and the images path, make the upload folder.

    None of these can be undone, so this runs once per Home Assistant run,
    on the first entry that is set up. The commands check that the entry
    they are asked about is loaded.
    """
    if hass.data.get(_REGISTERED_KEY):
        return
    hass.data[_REGISTERED_KEY] = True
    hass.data[_UPLOAD_TARGET_KEY] = None

    websocket_api.async_register_command(hass, ws_list_files)
    websocket_api.async_register_command(hass, ws_subscribe_files)
    websocket_api.async_register_command(hass, ws_list_devices)
    websocket_api.async_register_command(hass, ws_shorten_play_order)
    websocket_api.async_register_command(hass, ws_format_code)
    websocket_api.async_register_command(hass, ws_format_device)

    if await hass.async_add_executor_job(IMAGE_DIR.is_dir):
        hass.data[_IMAGE_VERSIONS_KEY] = await hass.async_add_executor_job(
            _image_versions
        )
        await hass.http.async_register_static_paths(
            [StaticPathConfig(IMAGE_URL, str(IMAGE_DIR), cache_headers=True)]
        )

    hass.data[_UPLOAD_TARGET_KEY] = await _async_make_upload_folder(hass)


async def _async_make_upload_folder(hass: HomeAssistant) -> str | None:
    """Create the upload folder in My media; return its media source ID.

    Return None if there is no "local" media directory (it can be configured
    away) or the folder can't be created.
    """
    media_dir = hass.config.media_dirs.get(LOCAL_MEDIA_DIR)
    if media_dir is None:
        _LOGGER.debug("No local media directory, so the UI can't upload files")
        return None
    folder = Path(media_dir) / UPLOAD_FOLDER
    try:
        await hass.async_add_executor_job(
            partial(folder.mkdir, parents=True, exist_ok=True)
        )
    except OSError as err:
        _LOGGER.warning(
            "Can't create the upload folder %s, so the UI can't upload files: %s",
            folder,
            err,
        )
        return None
    return f"media-source://media_source/{LOCAL_MEDIA_DIR}/{UPLOAD_FOLDER}"


def _resolve_entry(hass: HomeAssistant, msg: dict[str, Any]) -> ConfigEntry | None:
    """Return the loaded entry a message targets, or None.

    Without entry_id or device_id, the only loaded entry is used.
    """
    if any(key in msg and not msg[key] for key in ("entry_id", "device_id")):
        return None  # given, but blank
    # Only entries that finished setting up count; one keeps its runtime
    # data after a failed unload or setup
    loaded = [
        entry.entry_id
        for entry in skelly_entries(hass)
        if entry.state is ConfigEntryState.LOADED
    ]
    try:
        entry_id, _device_id = resolve_skelly(
            hass,
            device_id=msg.get("device_id"),
            entry_id=msg.get("entry_id"),
            loaded=loaded,
        )
    except SkellyNotFoundError:
        return None
    return hass.config_entries.async_get_entry(entry_id)


def _send_not_found(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict
) -> None:
    """Answer a message whose target couldn't be resolved."""
    if "entry_id" in msg or "device_id" in msg:
        message = "No loaded Skelly found for this entry_id or device_id"
    elif (
        sum(
            entry.state is ConfigEntryState.LOADED
            for entry in hass.config_entries.async_entries(DOMAIN)
        )
        > 1
    ):
        message = "More than one Skelly is set up; pass entry_id or device_id"
    else:
        message = "No loaded Skelly found"
    connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, message)


@callback
def async_end_file_subscriptions(hass: HomeAssistant, entry_id: str) -> None:
    """End an entry's files subscriptions; call when the entry starts unloading.

    Each subscriber gets a last event with unloaded set (and available
    cleared), so a UI knows to subscribe again once the entry is back.
    """
    for end in list(hass.data.get(_SUBSCRIPTIONS_KEY, {}).pop(entry_id, ())):
        end()


def _image_versions() -> dict[str, str]:
    """Return a short content hash of every image (does file I/O)."""
    return {
        path.relative_to(IMAGE_DIR).as_posix(): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()[:8]
        for path in IMAGE_DIR.rglob("*.png")
    }


def _light_scenes_payload(profile: dict) -> list[dict[str, Any]]:
    """Return the light scenes: value (as edit_file takes it), label and
    the color each of the profile's lights has in it (none for Custom)."""
    return [
        {
            "value": value,
            "label": label,
            "lights": [
                {"channel": channel, "rgb": list(rgb)}
                for channel, rgb in scene_colors(profile, value).items()
            ],
        }
        for value, label in enumerate(LIGHT_SCENE_OPTIONS)
    ]


def _profile_payload(
    entry: ConfigEntry,
    profile: dict,
    versions: dict[str, str] | None = None,
    light_scenes: bool = False,
) -> dict[str, Any]:
    """Return the profile metadata a UI needs to show and edit files.

    Image URLs carry versions[path] (a hash of the file) as ?v=, so a
    browser fetches an image again when a new release changes it: the
    images are served with long cache headers. light_scenes: whether the
    firmware has light scenes (else the list of scenes is empty).
    """
    folder = profile["image_folder"]

    def image_url(name: str) -> str:
        url = f"{IMAGE_URL}/{folder}/{name}"
        version = (versions or {}).get(f"{folder}/{name}")
        return f"{url}?v={version}" if version else url

    eye_icons = []
    if profile.get("has_eye_image"):
        eye_icons = [
            {
                "value": number,
                "label": label,
                "url": image_url(f"eye_icon_{number}.png"),
            }
            for number, label in enumerate(profile["eye_icons"], start=1)
        ]
    return {
        "type": entry.data.get(CONF_DEVICE_TYPE, DEVICE_TYPE_SKELLY),
        "display_name": profile["display_name"],
        "movements": [
            {
                "part": m["part"],
                "label": m["part"].capitalize(),
                "icon_url": image_url(f"movement_{m['part']}.png"),
            }
            for m in profile["movements"]
        ],
        "lights": [
            {"channel": light["channel"], "label": light["label"]}
            for light in profile["lights"]
        ],
        "light_modes": list(profile["light_modes"]),
        "eye_icons": eye_icons,
        "max_effect_speed": MAX_UI_EFFECT_SPEED,
        "max_filename_length": MAX_FILENAME_LENGTH,
        # Empty on firmware without light scenes (or before it is known)
        "light_scenes": _light_scenes_payload(profile) if light_scenes else [],
    }


def _file_payload(
    profile: dict, file_info: Any, enabled: bool, light_scenes: bool = False
) -> dict[str, Any]:
    """Return one file's entry, in the units edit_file takes.

    light_scenes: whether the firmware has light scenes; the file's scene is
    None without them, or if the file list didn't say it.
    """
    lights = []
    for light_def in profile["lights"]:
        channel = light_def["channel"]
        if channel >= len(file_info.lights):
            continue
        light = file_info.lights[channel]
        lights.append(
            {
                "channel": channel,
                "brightness": light.brightness,
                "effect_mode": light.effect_mode,
                "effect_speed": device_speed_to_ui(light.effect_speed),
                "rgb": list(light.rgb),
                "color_cycle": bool(light.color_cycle),
            }
        )
    return {
        "name": file_info.name,
        "file_index": file_info.file_index,
        "cluster": file_info.cluster,
        "enabled": enabled,
        "movements": movement_parts(profile, file_info.action),
        "movement_bits": file_info.action,
        "eye_icon": file_info.eye_icon if profile.get("has_eye_image") else None,
        "lights": lights,
        "light_scene": (
            int(file_info.scene)
            if light_scenes and getattr(file_info, "scene", None) is not None
            else None
        ),
    }


def _entry_device(hass: HomeAssistant, entry: ConfigEntry) -> dr.DeviceEntry | None:
    """Return the entry's device in the device registry."""
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    return devices[0] if devices else None


def _device_name(entry: ConfigEntry, device: dr.DeviceEntry | None) -> str:
    """Return the name the user sees for the device."""
    if device is not None:
        return device.name_by_user or device.name or entry.title
    return entry.title


def _entity_id(hass: HomeAssistant, domain: str, unique_id: str) -> str | None:
    """Return the entity_id of one of the integration's entities, if it exists."""
    return er.async_get(hass).async_get_entity_id(domain, DOMAIN, unique_id)


def _transfer_settings(
    hass: HomeAssistant, entry: ConfigEntry, data: dict[str, Any]
) -> dict[str, Any]:
    """Return the file transfer overrides and the entities that change them.

    A UI changes them through the entities (switch.turn_on, number.set_value,
    select.select_option), like any automation. The value entities only take
    a value while their override switch is on.
    """
    entry_id = entry.entry_id
    chunk_override = bool(data.get("override_chunk_size", False))
    delay_override = bool(data.get("override_chunk_delay", False))
    bitrate_override = bool(data.get("override_bitrate", False))
    return {
        "chunk_size": {
            "override": chunk_override,
            "value": data.get(
                "chunk_size_override", FileTransferManager.DEFAULT_CHUNK_SIZE
            ),
            # What the connection's MTU allows; used without the override
            "auto": data.get("mtu_chunk_size"),
            "min": FileTransferManager.MIN_CHUNK_SIZE,
            "max": FileTransferManager.MAX_CHUNK_SIZE,
            "switch_entity": _entity_id(
                hass, "switch", f"{entry_id}_override_chunk_size"
            ),
            "value_entity": _entity_id(hass, "number", f"{entry_id}_chunk_size"),
        },
        "chunk_delay": {
            "override": delay_override,
            "value": data.get(
                "chunk_delay_override", FileTransferManager.DEFAULT_CHUNK_DELAY_MS
            ),
            "default": FileTransferManager.DEFAULT_CHUNK_DELAY_MS,
            "min": FileTransferManager.MIN_CHUNK_DELAY_MS,
            "max": FileTransferManager.MAX_CHUNK_DELAY_MS,
            "switch_entity": _entity_id(
                hass, "switch", f"{entry_id}_override_chunk_delay"
            ),
            "value_entity": _entity_id(hass, "number", f"{entry_id}_chunk_delay"),
        },
        "bitrate": {
            "override": bitrate_override,
            "value": data.get("bitrate_override", AudioProcessor.MP3_BITRATE),
            "default": AudioProcessor.MP3_BITRATE,
            "options": list(BITRATE_OPTIONS),
            "switch_entity": _entity_id(hass, "switch", f"{entry_id}_override_bitrate"),
            "value_entity": _entity_id(hass, "select", f"{entry_id}_bitrate"),
        },
    }


def _live_controls(
    hass: HomeAssistant, entry: ConfigEntry, profile: dict
) -> dict[str, Any]:
    """Return the entities that change the Skelly right now, as available.

    A UI reads their states and calls their services (light.turn_on,
    select.select_option, number.set_value, switch.turn_on, button.press),
    like any automation. Each is None when it isn't in the entity registry;
    a disabled one is listed but has no state. Only what the device's
    profile has is listed: e.g. no eye icon on Lethal Lily or Ultra Santa.
    """
    entry_id = entry.entry_id
    return {
        "eye_icon_entity": (
            _entity_id(hass, "select", f"{entry_id}_eye_icon")
            if profile.get("has_eye_image")
            else None
        ),
        "volume_entity": _entity_id(hass, "number", f"{entry_id}_volume_number"),
        "movements": [
            {
                "part": m["part"],
                "entity": _entity_id(
                    hass, "switch", f"{entry_id}_movement_{m['part']}"
                ),
            }
            for m in profile["movements"]
        ],
        "trigger_movement_entity": _entity_id(
            hass, "button", f"{entry_id}_trigger_movement"
        ),
        # Added once the firmware is known to have light scenes; it stays
        # registered after that, so a UI also checks profile light_scenes
        "light_scene_entity": _entity_id(hass, "select", f"{entry_id}_light_scene"),
        "lights": [
            {
                "channel": light["channel"],
                "light_entity": _entity_id(
                    hass, "light", f"{entry_id}_light_{light['channel']}"
                ),
                "effect_mode_entity": _entity_id(
                    hass, "select", f"{entry_id}_effect_mode_{light['channel']}"
                ),
                "effect_speed_entity": _entity_id(
                    hass, "number", f"{entry_id}_effect_speed_{light['channel']}"
                ),
                "color_cycle_entity": _entity_id(
                    hass, "switch", f"{entry_id}_color_cycle_{light['channel']}"
                ),
            }
            for light in profile["lights"]
        ],
    }


def _stamped(payload: dict[str, Any]) -> dict[str, Any]:
    """Add sent_at, HA's clock (ms since the epoch) as the payload is sent.

    A UI compares it with its own clock to show playback.started in its
    time. It isn't part of the payload compared to skip unchanged ones.
    """
    return {**payload, "sent_at": int(time.time() * 1000)}


def build_files_payload(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, Any]:
    """Return the files payload of a loaded entry."""
    skelly = skelly_data(hass, entry.entry_id)
    coordinator = skelly.coordinator
    profile = get_device_profile(entry)
    data = coordinator.data or {}
    file_order = list(data.get("file_order") or [])
    enabled = set(file_order)
    transfer_sensor = skelly.transfer_sensor
    device = _entry_device(hass, entry)
    light_scenes = coordinator.supports_light_scenes()
    return {
        "entry_id": entry.entry_id,
        "device_id": device.id if device else None,
        "name": _device_name(entry, device),
        "unloaded": False,
        "device_profile": _profile_payload(
            entry, profile, hass.data.get(_IMAGE_VERSIONS_KEY), light_scenes
        ),
        "available": coordinator.last_update_success,
        # The file list is being read from the device, so it may be outdated
        "refreshing": coordinator.file_list_loading,
        # The file the Skelly reported playing: file_index, duration
        # (seconds, 0 if unknown), started (ms since the epoch) and report
        # (new for each report), or None
        "playback": coordinator.playback,
        "capacity": {
            "free_kb": data.get("capacity_kb"),
            "settings_record_count": data.get("settings_record_count"),
        },
        "file_order": file_order,
        # How many entries the device reports in its play order. More than
        # max_play_order_length means its live settings may be corrupted,
        # and file_order lists only the first 11.
        "file_order_length": data.get("file_order_length", len(file_order)),
        "max_play_order_length": MAX_PLAY_ORDER_LENGTH,
        # A too-long order was seen and the live settings weren't sent
        # again since (also after the order was cut, if that failed)
        "play_order_repair_needed": coordinator.live_settings_need_repair,
        "files": [
            _file_payload(profile, f, f.file_index in enabled, light_scenes)
            for f in coordinator.file_list
        ],
        "transfer": (
            transfer_sensor.transfer_state
            if transfer_sensor is not None
            else idle_transfer_state()
        ),
        "transfer_settings": _transfer_settings(hass, entry, data),
        # The live mode entities (None: not in the entity registry). A UI
        # reads their states: the switch is on while live mode is on (or
        # being restored), the speaker is available while it's connected.
        "live_mode": {
            "switch_entity": _entity_id(hass, "switch", f"{entry.entry_id}_live_mode"),
            "speaker_entity": _entity_id(
                hass, "media_player", f"{entry.entry_id}_live_mode_speaker"
            ),
        },
        "live_controls": _live_controls(hass, entry, profile),
    }


@websocket_api.websocket_command(
    {
        vol.Required("type"): "skelly_ultra/files/list",
        **_TARGET_SCHEMA,
        vol.Optional("refresh", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_list_files(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return a device's files, play order, capacity and transfer state.

    With refresh, the file list is read from the device first. That is
    skipped while the device is disconnected or playing a file.
    """
    entry = _resolve_entry(hass, msg)
    if entry is None:
        _send_not_found(hass, connection, msg)
        return
    if msg["refresh"]:
        coordinator = skelly_data(hass, entry.entry_id).coordinator
        await coordinator.async_refresh_file_list()
        # The entry may have been unloaded while the list was read
        if get_skelly_data(hass, entry.entry_id) is None:
            connection.send_error(
                msg["id"], websocket_api.ERR_NOT_FOUND, "No loaded Skelly found"
            )
            return
    connection.send_result(msg["id"], _stamped(build_files_payload(hass, entry)))


@websocket_api.websocket_command(
    {
        vol.Required("type"): "skelly_ultra/files/shorten_play_order",
        **_TARGET_SCHEMA,
    }
)
@websocket_api.async_response
async def ws_shorten_play_order(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Keep the first files of a too long play order and send the live settings.

    The same fix as the play order repair issue. Returns the new play order.
    """
    entry = _resolve_entry(hass, msg)
    if entry is None:
        _send_not_found(hass, connection, msg)
        return
    try:
        order = await async_shorten_play_order(hass, entry.entry_id)
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "shorten_failed", str(err))
        return
    connection.send_result(msg["id"], {"file_order": order})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "skelly_ultra/device/format_code",
        **_TARGET_SCHEMA,
    }
)
@websocket_api.require_admin
@callback
def ws_format_code(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return a one-time code for skelly_ultra/device/format.

    A UI asks for it once the person confirmed the format; it works for
    expires_in seconds.
    """
    entry = _resolve_entry(hass, msg)
    if entry is None:
        _send_not_found(hass, connection, msg)
        return
    connection.send_result(
        msg["id"],
        {
            "entry_id": entry.entry_id,
            "code": async_new_format_code(hass, entry.entry_id),
            "expires_in": FORMAT_CODE_SECONDS,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "skelly_ultra/device/format",
        vol.Required("entry_id"): str,
        vol.Required("code"): str,
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def ws_format_device(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Format a device with a code from skelly_ultra/device/format_code.

    Answers once the device has formatted and its files were read again.
    """
    entry = _resolve_entry(hass, msg)
    if entry is None:
        _send_not_found(hass, connection, msg)
        return
    if not async_use_format_code(hass, entry.entry_id, msg["code"]):
        connection.send_error(
            msg["id"],
            "invalid_code",
            "The format code is wrong or has expired. Confirm the format again.",
        )
        return
    try:
        await async_format_device(hass, entry.entry_id)
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "format_failed", str(err))
        return
    connection.send_result(msg["id"], {})


@websocket_api.websocket_command(
    {
        vol.Required("type"): "skelly_ultra/files/subscribe",
        **_TARGET_SCHEMA,
    }
)
@callback
def ws_subscribe_files(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send the files payload now and whenever it changes.

    Changes come from the coordinator (file list, order, capacity,
    availability) and from the transfer progress sensor. The payload is
    only sent when it differs from the last one sent.
    """
    entry = _resolve_entry(hass, msg)
    if entry is None:
        _send_not_found(hass, connection, msg)
        return
    entry_id = entry.entry_id
    coordinator = skelly_data(hass, entry_id).coordinator
    last_sent: dict[str, Any] | None = None
    unsubscribed = False

    @callback
    def send_if_changed() -> None:
        nonlocal last_sent
        # Also skip once the entry has started unloading
        if unsubscribed or get_skelly_data(hass, entry_id) is None:
            return
        payload = build_files_payload(hass, entry)
        if payload == last_sent:
            return
        last_sent = payload
        connection.send_message(
            websocket_api.event_message(msg["id"], _stamped(payload))
        )

    unsub_coordinator = coordinator.async_add_listener(send_if_changed)
    unsub_signal = async_dispatcher_connect(
        hass, files_updated_signal(entry_id), send_if_changed
    )
    subscriptions: set = hass.data.setdefault(_SUBSCRIPTIONS_KEY, {}).setdefault(
        entry_id, set()
    )

    @callback
    def unsubscribe() -> None:
        """Stop listening: the client unsubscribed or disconnected."""
        nonlocal unsubscribed
        if unsubscribed:
            return
        unsubscribed = True
        unsub_coordinator()
        unsub_signal()
        subscriptions.discard(end_for_unload)

    @callback
    def end_for_unload() -> None:
        """Tell the client the entry is unloading, then stop listening."""
        if not unsubscribed and last_sent is not None:
            connection.send_message(
                websocket_api.event_message(
                    msg["id"],
                    {
                        **_stamped(last_sent),
                        "unloaded": True,
                        "available": False,
                        "refreshing": False,
                        "playback": None,
                        "transfer": idle_transfer_state(),
                    },
                )
            )
        unsubscribe()
        connection.subscriptions.pop(msg["id"], None)

    subscriptions.add(end_for_unload)
    connection.subscriptions[msg["id"]] = unsubscribe
    connection.send_result(msg["id"])
    send_if_changed()


@websocket_api.websocket_command({vol.Required("type"): "skelly_ultra/devices/list"})
@callback
def ws_list_devices(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the loaded Skellies, for a UI's device picker.

    Unlike the device registry commands, this doesn't need an admin user.
    upload_target is the media source ID a UI uploads files to (the same for
    every Skelly), or None if Home Assistant has no local media directory.
    """
    upload_target = hass.data.get(_UPLOAD_TARGET_KEY)
    devices = []
    for entry in hass.config_entries.async_entries(DOMAIN):
        data = get_skelly_data(hass, entry.entry_id)
        if entry.state is not ConfigEntryState.LOADED or data is None:
            continue
        coordinator = data.coordinator
        device = _entry_device(hass, entry)
        devices.append(
            {
                "entry_id": entry.entry_id,
                "device_id": device.id if device else None,
                "name": _device_name(entry, device),
                "type": entry.data.get(CONF_DEVICE_TYPE, DEVICE_TYPE_SKELLY),
                "available": coordinator.last_update_success,
                "upload_target": upload_target,
            }
        )
    connection.send_result(msg["id"], devices)
