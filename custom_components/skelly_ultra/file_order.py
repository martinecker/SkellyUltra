"""Set which files on the device are enabled for playback, and their order."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .data import skelly_data
from .file_settings import (
    async_current_light_scene,
    async_load_file_list_for_change,
    async_push_live_settings,
)
from .skelly_ultra_pkg import parser
from .skelly_ultra_pkg.constants import MAX_PLAY_ORDER_LENGTH, LightScene

_LOGGER = logging.getLogger(__name__)

# Delay between the per-file order writes, which the device doesn't acknowledge.
FILE_ORDER_WRITE_DELAY = 0.05


def _resolve_files(
    file_list: list[parser.FileInfoEvent],
    filenames: list[str] | None,
    file_indices: list[int] | None,
) -> list[parser.FileInfoEvent]:
    """Look up the requested files in order, by name or by file index."""
    if filenames is not None:
        # First match per name, like edit_file's lookup
        by_name: dict[str, parser.FileInfoEvent] = {}
        for f in file_list:
            by_name.setdefault(f.name, f)
        missing = [name for name in filenames if name not in by_name]
        if missing:
            raise HomeAssistantError(
                f"Files not found in device file list: {', '.join(missing)}"
            )
        return [by_name[name] for name in filenames]

    assert file_indices is not None
    by_index = {f.file_index: f for f in file_list}
    missing_indices = [i for i in file_indices if i not in by_index]
    if missing_indices:
        raise HomeAssistantError(
            "File indices not found in device file list: "
            + ", ".join(str(i) for i in missing_indices)
        )
    return [by_index[i] for i in file_indices]


async def async_set_file_order(
    hass: HomeAssistant, adapter: Any, entry_id: str, data: dict[str, Any]
) -> list[dict[str, Any]]:
    """Enable the given files for playback in the given order.

    `data` holds either `filenames` or `file_indices`. Files left out are
    disabled. Returns the play order the device reports afterwards, as
    {"file_index", "filename"} entries (filename None if it isn't in the
    file list).
    """
    # An empty field counts as left out (the UI sends [] for a cleared one)
    filenames: list[str] | None = data.get("filenames") or None
    file_indices: list[int] | None = data.get("file_indices") or None
    if filenames is not None and file_indices is not None:
        raise HomeAssistantError("Provide either filenames or file_indices, not both")
    wanted: list[Any] = filenames or file_indices or []
    if not wanted:
        raise HomeAssistantError("At least one file must be enabled")
    if len(wanted) > MAX_PLAY_ORDER_LENGTH:
        raise HomeAssistantError(
            f"At most {MAX_PLAY_ORDER_LENGTH} files can be enabled, got {len(wanted)}"
        )
    duplicates = sorted({str(x) for x in wanted if wanted.count(x) > 1})
    if duplicates:
        raise HomeAssistantError(
            f"Files listed more than once: {', '.join(duplicates)}"
        )

    coordinator = skelly_data(hass, entry_id).coordinator

    # Holding the lock keeps coordinator polling and other writes out while
    # the files are looked up and the order is written and read back.
    async with coordinator.action_lock:
        file_list = await async_load_file_list_for_change(adapter, coordinator)
        files = _resolve_files(file_list, filenames, file_indices)
        file_order = await async_write_file_order(adapter, coordinator, files)

    names = {f.file_index: f.name for f in file_list}
    return [{"file_index": i, "filename": names.get(i)} for i in file_order]


async def async_put_order_right_after_delete(
    adapter: Any,
    coordinator: Any,
    deleted: parser.FileInfoEvent,
    previous_list: list[parser.FileInfoEvent],
    previous_order: list[int],
    *,
    replacement: str | None = None,
    file_list: list[parser.FileInfoEvent] | None = None,
) -> bool:
    """Read the file list after a delete and put the play order right.

    A delete moves the files above the deleted one down one index. The
    device lowers those entries in the play order too, but keeps the deleted
    file's own entry, which then points at the file that moved into its
    index, or at nothing. `previous_list` and `previous_order` are the file
    list and order from before the delete. The other files keep their order
    and enabled state.

    With replacement, the name of a file uploaded after the delete to replace
    the deleted one, that file takes the deleted file's place in the order
    (and stays out of it if the deleted file was disabled). file_list is the
    device's list read after the delete (and upload), if the caller has it.

    The caller must hold coordinator.action_lock. Errors are logged, not
    raised, since the delete itself succeeded. Returns True if the file list
    was read from the device.
    """
    if file_list is None:
        try:
            file_list = await async_load_file_list_for_change(adapter, coordinator)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "Couldn't read the file list after deleting %s, so the play "
                "order was left as the device set it: %r",
                deleted.name,
                err,
            )
            return False

    try:
        old_names = {f.file_index: f.name for f in previous_list}
        top_index = max(old_names, default=0)
        by_index = {f.file_index: f for f in file_list}
        files: list[parser.FileInfoEvent] = []
        seen: set[int] = set()
        replacing_file = None
        if replacement is not None:
            # The upload after the delete gave it the top index
            replacing_file = max(
                (f for f in file_list if f.name == replacement),
                key=lambda f: f.file_index,
                default=None,
            )
            if replacing_file is None:
                _LOGGER.warning(
                    "%s isn't in the device's file list after the upload, so the "
                    "play order was left as the device set it",
                    replacement,
                )
                return True
        for old_index in previous_order:
            if old_index == deleted.file_index and replacing_file is not None:
                if replacing_file.file_index not in seen:
                    seen.add(replacing_file.file_index)
                    files.append(replacing_file)
                continue
            if old_index == deleted.file_index or old_index > top_index:
                # The deleted file, or an entry that pointed at nothing
                continue
            if old_index not in old_names:
                # A file the device didn't list; it has no name to write back
                _LOGGER.warning(
                    "The play order holds file %d, which the device didn't "
                    "list, so the order was left as the device set it after "
                    "deleting %s",
                    old_index,
                    deleted.name,
                )
                return True
            new_index = old_index - 1 if old_index > deleted.file_index else old_index
            if new_index in seen:
                continue
            new_file = by_index.get(new_index)
            # The files are matched by index, not name, since names needn't
            # be unique. Check the name so another renumbering than expected
            # doesn't scramble the order.
            if new_file is None or new_file.name != old_names[old_index]:
                _LOGGER.warning(
                    "After deleting %s, file %d (%s) isn't at index %d, so the "
                    "play order was left as the device set it",
                    deleted.name,
                    old_index,
                    old_names[old_index],
                    new_index,
                )
                return True
            seen.add(new_index)
            files.append(new_file)

        if len(files) > MAX_PLAY_ORDER_LENGTH:
            # Only from an order that was written too long before
            _LOGGER.warning(
                "The play order had more than %d files; keeping the first %d",
                MAX_PLAY_ORDER_LENGTH,
                MAX_PLAY_ORDER_LENGTH,
            )
            files = files[:MAX_PLAY_ORDER_LENGTH]
        current = coordinator.data.get("file_order") if coordinator.data else None
        wanted = [f.file_index for f in files]
        if current is None or current == wanted:
            await async_restore_live_settings_if_needed(adapter, coordinator)
            return True
        if not files:
            # The device can't be told to play nothing
            _LOGGER.warning(
                "Deleted %s, the only file in the play order; the device "
                "reports the order %s",
                deleted.name,
                current,
            )
            return True
        _LOGGER.info(
            "Play order after deleting %s is %s; setting %s",
            deleted.name,
            current,
            wanted,
        )
        await async_write_file_order(adapter, coordinator, files)
    except Exception:
        _LOGGER.exception(
            "Failed to put the play order right after deleting %s", deleted.name
        )
    return True


async def async_write_file_order(
    adapter: Any, coordinator: Any, files: list[parser.FileInfoEvent]
) -> list[int]:
    """Write `files` as the play order and return the order read back.

    The caller must hold coordinator.action_lock. Files left out are
    disabled. If the device reported a play order longer than it holds, the
    live lights and eye icon are sent again once the order fits, since the
    long order was written over them. Raises HomeAssistantError, before
    sending anything, if there
    are no files or more than MAX_PLAY_ORDER_LENGTH or a file has no name,
    and if the order can't be read back; errors from the writes are passed
    on.
    """
    # A longer order overwrites the device's live settings (PROTOCOL.md,
    # section 11), so nothing is sent at all
    if not 1 <= len(files) <= MAX_PLAY_ORDER_LENGTH:
        raise HomeAssistantError(
            f"A play order holds 1 to {MAX_PLAY_ORDER_LENGTH} files, got {len(files)}"
        )
    # The device addresses files by name too (the web controller refuses
    # nameless files as well)
    nameless = [str(f.file_index) for f in files if not f.name.strip()]
    if nameless:
        raise HomeAssistantError(
            "Files without a name can't be ordered (file indices: "
            f"{', '.join(nameless)})"
        )

    total = len(files)
    try:
        for position, file_info in enumerate(files, start=1):
            await adapter.client.set_file_order(
                total, position, file_info.file_index, file_info.name
            )
            await asyncio.sleep(FILE_ORDER_WRITE_DELAY)
    finally:
        # Read the order back even after a failed write, since some
        # writes may have landed. Don't let a failed read hide the
        # write error.
        read_error: Exception | None = None
        try:
            file_order = await coordinator.async_refresh_file_order()
        except Exception as err:  # noqa: BLE001
            read_error = err
            _LOGGER.warning(
                "Failed to read back the file order: %r", err, exc_info=True
            )

    if read_error is not None:
        raise HomeAssistantError(
            "The file order was sent, but reading it back from the device "
            f"failed: {read_error!r}"
        ) from read_error

    await async_restore_live_settings_if_needed(adapter, coordinator)

    requested = [f.file_index for f in files]
    if file_order != requested:
        _LOGGER.warning(
            "Device reports file order %s after setting %s", file_order, requested
        )
    else:
        _LOGGER.info("Set file order to %s", requested)
    return file_order


def _sane_live_settings(
    profile: dict[str, Any], data: dict[str, Any]
) -> dict[str, Any]:
    """Return the live light and eye settings in data with broken values reset.

    An order that was written too long overwrites the live settings with
    file name bytes: light modes, color cycle and the eye icon then hold
    values the device doesn't know, and it shows nothing. Valid values are
    kept; a broken channel becomes static white, a broken eye icon the first.
    """
    mode_count = len(profile.get("light_modes") or []) or 1
    lights = []
    for light in data.get("lights") or []:
        light = dict(light)
        mode = light.get("effect_mode")
        cycle = light.get("color_cycle")
        if mode is None or not 1 <= mode <= mode_count or cycle not in (0, 1):
            light.update(
                brightness=255,
                rgb=(255, 255, 255),
                effect_mode=1,
                color_cycle=0,
                effect_speed=light.get("effect_speed") or 0,
            )
        lights.append(light)
    eye_count = len(profile.get("eye_icons") or [])
    eye = data.get("eye_icon")
    if eye_count and (eye is None or not 1 <= eye <= eye_count):
        eye = 1
    return {"lights": lights, "eye_icon": eye if eye_count else None}


def _reported_length(coordinator: Any) -> int:
    """Return how many entries the device last reported in its play order."""
    data = coordinator.data or {}
    return data.get("file_order_length", len(data.get("file_order") or []))


async def async_restore_live_settings_if_needed(adapter: Any, coordinator: Any) -> None:
    """Send the live lights and eye icon again after a too-long play order.

    Does nothing unless the device reported a too-long order since the last
    time, or while its order is still too long. Broken values are reset;
    movement isn't sent, since a movement write starts a move. The caller
    must hold coordinator.action_lock. Raises HomeAssistantError if sending
    fails; the repair issue then stays, so it can be tried again.
    """
    if (
        not coordinator.live_settings_need_repair
        or _reported_length(coordinator) > MAX_PLAY_ORDER_LENGTH
    ):
        return
    if not (coordinator.data or {}).get("lights"):
        # Before the first poll: sending now would reset nothing but the eye
        raise HomeAssistantError(
            "The live settings haven't been read from the device yet; try again shortly"
        )
    _LOGGER.warning("Sending the live settings again after a too-long play order")
    try:
        settings = _sane_live_settings(coordinator.profile, coordinator.data or {})
        scene = await async_current_light_scene(coordinator, adapter.client)
        if scene is not None and scene not in {s.value for s in LightScene}:
            scene = LightScene.CUSTOM
        await async_push_live_settings(
            adapter.client, coordinator.profile, settings, scene=scene
        )
    except HomeAssistantError:
        raise
    except Exception as err:
        raise HomeAssistantError(
            f"The play order fits now, but sending the live settings failed: {err}"
        ) from err
    coordinator.async_live_settings_repaired(
        {key: value for key, value in settings.items() if value is not None}
    )


async def async_shorten_play_order(hass: HomeAssistant, entry_id: str) -> list[int]:
    """Cut a too-long play order to its first MAX_PLAY_ORDER_LENGTH files.

    Also sends the live light and eye settings again, with broken values
    reset, since the long order was written over them (PROTOCOL.md, section
    11). Returns the play order the device reports afterwards. Raises
    HomeAssistantError when the device isn't connected, plays a file, or
    the order can't be read or written.
    """
    data = skelly_data(hass, entry_id)
    adapter = data.adapter
    coordinator = data.coordinator
    if not adapter.client.is_connected:
        raise HomeAssistantError("Skelly is not connected")
    if coordinator.playback_active:
        raise HomeAssistantError(
            "Skelly is playing a file; try again when it has ended"
        )
    try:
        async with coordinator.action_lock:
            file_list = await async_load_file_list_for_change(adapter, coordinator)
            order = await coordinator.async_refresh_file_order()
            by_index = {f.file_index: f for f in file_list}
            files: list[parser.FileInfoEvent] = []
            for file_index in dict.fromkeys(order):  # once each, in order
                file_info = by_index.get(file_index)
                if file_info is not None:
                    files.append(file_info)
            files = files[:MAX_PLAY_ORDER_LENGTH]
            if not files:
                raise HomeAssistantError(
                    "None of the files in the play order is in the file list"
                )
            _LOGGER.warning(
                "Shortening the play order from %s files to %s",
                (coordinator.data or {}).get("file_order_length"),
                [f.file_index for f in files],
            )
            file_order = await async_write_file_order(adapter, coordinator, files)
    except HomeAssistantError:
        raise
    except Exception as err:
        raise HomeAssistantError(f"Couldn't shorten the play order: {err!r}") from err
    if _reported_length(coordinator) > MAX_PLAY_ORDER_LENGTH:
        raise HomeAssistantError(
            "The device still reports "
            f"{_reported_length(coordinator)} files in its play order"
        )
    await coordinator.async_request_refresh()
    return file_order
