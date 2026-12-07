"""Notification parser and event dataclasses for Skelly Ultra.

Pure parsing functions that convert BLE notification bytes into typed events.
"""

from dataclasses import dataclass
import logging
from typing import Any

from . import constants as const


@dataclass
class LightInfo:
    effect_mode: int  # light mode: 1 == static, 2 == strobe, 3 == pulsing
    brightness: int  # 0-255
    rgb: tuple
    color_cycle: int  # 0 == no color cycle, 1 == cycle all colors
    effect_speed: int  # 0-255, where 0 and 255 seem to represent the same (fast) speed and 0 is fastest and 254 is slowest; used by effect_mode 2 (strobe) and 3 (pulsing) only


@dataclass
class LiveModeEvent:
    action: int
    eye_icon: int
    lights: list[LightInfo]
    scene: const.LightScene | int | None = None # None when the firmware has no scenes


@dataclass
class VolumeEvent:
    volume: int


@dataclass
class LiveNameEvent:
    name: str


@dataclass
class VersionEvent:
    version: int  # firmware version number, e.g. 68 (shown as "v68")


@dataclass
class DeviceParamsEvent:
    channels: list[
        int
    ]  # list of active channels, will have 6 entries, for Ultra Skelly channel 0 and 1 are used and so will be 1 in the array, all others 0
    pin_code: str
    wifi_password: str
    show_mode: int  # 1 == show/demo mode is active, 0 == regular mode
    name: str  # BT classic name of the device, same as what LiveNameEvent returns


@dataclass
class StartTransferEvent:
    failed: int
    written: int


@dataclass
class ChunkDroppedEvent:
    dropped: int
    index: int


@dataclass
class TransferEndEvent:
    failed: int
    last_chunk_index: int = 0  # Last successfully received chunk index (for retry)


@dataclass
class TransferCancelEvent:
    failed: int


@dataclass
class TransferConfirmEvent:
    failed: int


@dataclass
class ResumeWriteEvent:
    written: int


@dataclass
class PlaybackEvent:
    file_index: int
    playing: bool
    duration: int  # seconds


@dataclass
class DeleteFileEvent:
    success: bool


@dataclass
class FormatEvent:
    success: int


@dataclass
class CapacityEvent:
    capacity_kb: int
    settings_record_count: int
    mode_str: str


@dataclass
class FileOrderEvent:
    # The serials the reply holds, in play order
    file_indices: list[int]
    # How many files the play order has, as the device reports it. The reply
    # has room for at most 11 serials, so with more than that file_indices
    # is shorter. More than MAX_PLAY_ORDER_LENGTH means the order was written
    # too long and the device's live settings are likely broken.
    count: int = 0


@dataclass
class FileInfoEvent:
    file_index: int
    cluster: int
    total_files: int
    action: int
    eye_icon: int
    db_pos: int
    name: str
    lights: list[LightInfo]
    scene: const.LightScene | int | None = None # None when the firmware has no scenes (e.g. the Ultra Skelly's v66)


@dataclass
class EnableClassicBTEvent:
    status: int


@dataclass
class KeepAliveEvent:
    payload: bytes


_FILENAME_MARKER = bytes.fromhex(const.PROTOCOL_MARKER_FILENAME)


# File info (BBD0) tail layouts, told apart by where the name marker sits:
# - scene firmware (12ft Skelly, Lethal Lily, Ultra Skelly v68): byte 56 light
#   scene, byte 57 position, marker at 58
# - older firmware (Ultra Skelly v66): byte 56 position, marker at 57
_MARKER_WITH_SCENE = 58
_MARKER_WITHOUT_SCENE = 57


def _light_scene(value: int) -> const.LightScene | int:
    """Return the LightScene for a scene byte; unknown values stay an int."""
    try:
        return const.LightScene(value)
    except ValueError:
        return value


def _find_filename_marker(data: bytes) -> int:
    """Return the offset of a file info response's name marker, or -1."""
    for offset in (_MARKER_WITH_SCENE, _MARKER_WITHOUT_SCENE):
        if data[offset : offset + 2] == _FILENAME_MARKER:
            return offset
    return data.find(_FILENAME_MARKER, 57)


def get_utf16le_from_bytes(b: bytes) -> str:
    try:
        return b.decode("utf-16le").strip("\x00")
    except Exception:
        return ""


def get_ascii(hexpart: str) -> str:
    try:
        return bytes.fromhex(hexpart).decode("ascii").strip()
    except Exception:
        return ""


def _parse_lights(hexstr: str, offset: int, count: int = 6) -> list[LightInfo]:
    """Parse `count` consecutive 14-hex-char light chunks starting at `offset`."""
    lights: list[LightInfo] = []
    for i in range(count):
        chunk = hexstr[offset + i * 14 : offset + (i + 1) * 14]
        if len(chunk) < 14:
            continue
        lights.append(
            LightInfo(
                effect_mode=int(chunk[0:2], 16),
                brightness=int(chunk[2:4], 16),
                rgb=(int(chunk[4:6], 16), int(chunk[6:8], 16), int(chunk[8:10], 16)),
                color_cycle=int(chunk[10:12], 16),
                effect_speed=int(chunk[12:14], 16),
            ),
        )
    return lights


def _parse_file_order(data: bytes) -> FileOrderEvent:
    """Parse BBD1: `BB D1 <count> <serial u16>... <pad> <crc>`.

    The device always sends 27 bytes: zero padding fills a short order, and a
    longer one is cut after 11 serials. The last byte is the CRC, so it is
    never read as part of a serial.
    """
    count = data[2] if len(data) > 2 else 0
    body = data[3:-1]  # without the CRC
    entries = min(count, len(body) // 2)
    file_indices = [
        int.from_bytes(body[i * 2 : i * 2 + 2], "big") for i in range(entries)
    ]
    return FileOrderEvent(file_indices=file_indices, count=count)


def parse_notification(
    sender: Any,
    data: bytes,
) -> (
    LiveModeEvent
    | VolumeEvent
    | LiveNameEvent
    | VersionEvent
    | DeviceParamsEvent
    | StartTransferEvent
    | ChunkDroppedEvent
    | TransferEndEvent
    | TransferCancelEvent
    | TransferConfirmEvent
    | ResumeWriteEvent
    | PlaybackEvent
    | DeleteFileEvent
    | FormatEvent
    | CapacityEvent
    | FileOrderEvent
    | FileInfoEvent
    | EnableClassicBTEvent
    | KeepAliveEvent
    | None
):
    hexstr = data.hex().upper()

    if hexstr.startswith(const.RESP_KEEP_ALIVE):
        # Keep alive message - strip frame markers (FEDC prefix, EF suffix)
        payload = data[2:-1]  # Skip first 2 bytes (FEDC) and last byte (EF)
        return KeepAliveEvent(payload=payload)

    if hexstr.startswith(const.RESP_LIVE_MODE):
        action = int(hexstr[4:6], 16)
        lights = _parse_lights(hexstr, offset=6)
        eye_icon = int(hexstr[90:92], 16)
        # Scene firmware adds the live light scene after the eye icon (the
        # phone app reads it only when the reply is longer than 47 bytes)
        scene = _light_scene(data[46]) if len(data) > 47 else None
        return LiveModeEvent(
            action=action,
            eye_icon=eye_icon,
            lights=lights,
            scene=scene,
        )

    if hexstr.startswith(const.RESP_VOLUME):
        volume = int(hexstr[4:6], 16)
        return VolumeEvent(volume=volume)

    if hexstr.startswith(const.RESP_LIVE_NAME):
        length = int(hexstr[4:6], 16)
        name_hex = hexstr[6 : 6 + length * 2]
        name = get_ascii(name_hex)
        return LiveNameEvent(name=name)

    if hexstr.startswith(const.RESP_VERSION):
        if len(data) < 3:
            return None
        return VersionEvent(version=data[2])

    if hexstr.startswith(const.RESP_DEVICE_PARAMS):
        channels = [int(hexstr[i : i + 2], 16) for i in range(4, 16, 2)]
        pin_code = get_ascii(hexstr[16:24])
        wifi_password = get_ascii(hexstr[24:40])
        show_mode = int(hexstr[40:42], 16)
        name_len = int(hexstr[56:58], 16)
        name = get_ascii(hexstr[58 : 58 + name_len * 2])
        return DeviceParamsEvent(
            channels=channels,
            pin_code=pin_code,
            wifi_password=wifi_password,
            show_mode=show_mode,
            name=name,
        )

    if hexstr.startswith(const.RESP_ENABLE_CLASSIC_BT):
        status = int(hexstr[4:6], 16)
        return EnableClassicBTEvent(status=status)

    if hexstr.startswith(const.RESP_START_TRANSFER):
        failed = int(hexstr[4:6], 16)
        written = int(hexstr[6:14], 16)
        return StartTransferEvent(failed=failed, written=written)

    if hexstr.startswith(const.RESP_CHUNK_DROPPED):
        dropped = int(hexstr[4:6], 16)
        index = int(hexstr[6:10], 16)
        return ChunkDroppedEvent(dropped=dropped, index=index)

    if hexstr.startswith(const.RESP_TRANSFER_END):
        failed = int(hexstr[4:6], 16)
        # Extract last successful chunk index if present (bytes 6-10)
        last_chunk_index = 0
        if len(hexstr) >= 10:
            last_chunk_index = int(hexstr[6:10], 16)
        return TransferEndEvent(failed=failed, last_chunk_index=last_chunk_index)

    if hexstr.startswith(const.RESP_TRANSFER_CONFIRM):
        failed = int(hexstr[4:6], 16)
        return TransferConfirmEvent(failed=failed)

    if hexstr.startswith(const.RESP_TRANSFER_CANCEL):
        failed = int(hexstr[4:6], 16)
        return TransferCancelEvent(failed=failed)

    if hexstr.startswith(const.RESP_RESUME_WRITE):
        written = int(hexstr[4:12], 16)
        return ResumeWriteEvent(written=written)

    if hexstr.startswith(const.RESP_PLAYBACK):
        file_index = int(hexstr[4:8], 16)
        playing = int(hexstr[8:10], 16)
        duration = int(hexstr[10:14], 16)
        return PlaybackEvent(
            file_index=file_index,
            playing=bool(playing),
            duration=duration,
        )

    if hexstr.startswith(const.RESP_DELETE_FILE):
        success = int(hexstr[4:6], 16)
        return DeleteFileEvent(success=(success == 0))

    if hexstr.startswith(const.RESP_FORMAT):
        success = int(hexstr[4:6], 16)
        return FormatEvent(success=success)

    if hexstr.startswith(const.RESP_CAPACITY):
        capacity = int(hexstr[4:12], 16)
        settings_record_count = int(hexstr[12:14], 16)
        action_mode = int(hexstr[14:16], 16)
        mode_str = "Set Action" if action_mode else "Transfer Mode"
        return CapacityEvent(
            capacity_kb=capacity,
            settings_record_count=settings_record_count,
            mode_str=mode_str,
        )

    if hexstr.startswith(const.RESP_FILE_ORDER):
        return _parse_file_order(bytes(data))

    if hexstr.startswith(const.RESP_FILE_INFO):
        file_index = int(hexstr[4:8], 16)
        cluster = int(hexstr[8:16], 16)
        total_files = int(hexstr[16:20], 16)
        # hexstr[20:24] is skipped: observed as always 0 on real devices.
        action = int(hexstr[24:26], 16)
        lights = _parse_lights(hexstr, offset=26)
        eye_icon = int(hexstr[110:112], 16)
        marker = _find_filename_marker(data)
        scene = None
        db_pos = 0
        if marker >= _MARKER_WITH_SCENE:
            scene = _light_scene(data[56])
            db_pos = data[57]
        elif marker == _MARKER_WITHOUT_SCENE:
            db_pos = data[56]
        name = get_utf16le_from_bytes(data[marker + 2 : -1]) if marker >= 0 else ""
        return FileInfoEvent(
            file_index=file_index,
            cluster=cluster,
            total_files=total_files,
            action=action,
            eye_icon=eye_icon,
            db_pos=db_pos,
            name=name,
            lights=lights,
            scene=scene,
        )

    return None


def handle_notification(sender: Any, data: bytes) -> None:
    """Shim: parse notification and emit debug logs for raw/parsed data.

    Returns the parsed event (or None) for backward compatibility.
    """
    logger = logging.getLogger(__name__)
    # Log raw received bytes as a space-separated hex string for debugging
    try:
        raw_hex = " ".join(f"{b:02X}" for b in data)
    except Exception:
        raw_hex = data.hex().upper()
    logger.debug("[RAW RECV] From %s (%d bytes): %s", sender, len(data), raw_hex)
    parsed = parse_notification(sender, data)
    if parsed is not None:
        logger.debug("[PARSED] %s", parsed)
    else:
        logger.debug("[NOTIFY] No parser match for incoming data")
    return parsed
