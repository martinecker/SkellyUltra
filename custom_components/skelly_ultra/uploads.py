"""Shared audio upload path for Skelly Ultra file actions.

Uploading a file to the device has two halves:

1. Resolving the caller's input into a local audio file
   (async_resolve_audio_source).
2. Converting that file to the device's format and transferring it, with
   progress reporting and settings restore on overwrite (async_upload_audio).

The send_file action chains the two. Other callers that already have a local
file (for example, generated TTS audio) only need async_upload_audio.
"""

from __future__ import annotations

import asyncio
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

import aiohttp

from homeassistant.components import media_source, tts
from homeassistant.components.media_player.browse_media import (
    async_process_play_media_url,
)
from homeassistant.components.media_source.const import (
    URI_SCHEME as MEDIA_SOURCE_URI_SCHEME,
    URI_SCHEME_REGEX as MEDIA_SOURCE_URI_SCHEME_REGEX,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import raise_if_invalid_path, slugify

from .const import DOMAIN
from .data import get_skelly_data, skelly_data
from .file_order import (
    async_put_order_right_after_delete,
    async_restore_live_settings_if_needed,
    async_write_file_order,
)
from .file_settings import (
    async_load_file_list_for_change,
    async_restore_file_settings,
    file_lighting_state,
)
from .helpers import get_device_profile
from .skelly_ultra_pkg import parser
from .skelly_ultra_pkg.audio_processor import AudioProcessor
from .skelly_ultra_pkg.constants import MAX_FILENAME_LENGTH, MAX_PLAY_ORDER_LENGTH
from .skelly_ultra_pkg.file_transfer import (
    FileTransferCancelled,
    FileTransferError,
    FileTransferManager,
)

_LOGGER = logging.getLogger(__name__)

# hass.data key for the active FileTransferManager of each entry, so that
# cancel_file_transfer can find it.
FILE_TRANSFERS_KEY = f"{DOMAIN}_file_transfers"

# Filename stem used when a TTS message has nothing to build a name from
DEFAULT_TTS_FILENAME_STEM = "tts"


def normalize_target_filename(target_filename: str) -> str:
    """Return the filename that will be stored on the device, or raise.

    AudioProcessor always converts the uploaded audio to MP3 (the device
    only plays MP3), so the name is normalized to `<stem>.mp3` regardless of
    what extension, if any, the caller provided. The length check runs on the
    normalized name, since that is what is actually sent to the device.

    Safe to call more than once on the same name.
    """
    target_filename = f"{Path(target_filename).stem}.mp3"

    # The device accepts an upload with a filename longer than this, acking
    # transfer/confirm with failed=0, but then silently never lists the file
    # afterward. Reject up front instead of failing silently.
    if len(target_filename) > MAX_FILENAME_LENGTH:
        raise HomeAssistantError(
            f'Target filename "{target_filename}" is {len(target_filename)} '
            f"characters, which exceeds the device's {MAX_FILENAME_LENGTH}-character "
            "limit. Shorten it and try again."
        )

    return target_filename


def _get_transfer_sensor(hass: HomeAssistant, entry_id: str) -> Any | None:
    """Return the transfer progress sensor for an entry, if it exists."""
    data = get_skelly_data(hass, entry_id)
    return data.transfer_sensor if data is not None else None


def transfer_failed(
    hass: HomeAssistant,
    entry_id: str,
    exc: Exception,
    own_transfer: FileTransferManager | None = None,
) -> HomeAssistantError:
    """Report an unexpected upload failure and return the error to raise.

    Call this from inside an `except` block (it logs the active traceback),
    then `raise transfer_failed(...) from exc`. Shows the error on the
    entry's transfer progress sensor, unless another upload is transferring
    (one other than `own_transfer`, the failing upload's own manager), so
    a failure before the transfer doesn't overwrite that upload's progress.
    """
    _LOGGER.exception("Unexpected error during file transfer")
    transfer_sensor = _get_transfer_sensor(hass, entry_id)
    active = hass.data.get(FILE_TRANSFERS_KEY, {}).get(entry_id)
    if transfer_sensor and (active is None or active is own_transfer):
        transfer_sensor.set_error(str(exc))
    return HomeAssistantError(f"File transfer failed: {exc}")


def remove_temp_files(temp_files: list[Path]) -> None:
    """Delete temp files, ignoring any that are already gone."""
    for temp_file in temp_files:
        try:
            temp_file.unlink(missing_ok=True)
        except OSError:
            _LOGGER.debug("Failed to cleanup temp file: %s", temp_file)


async def async_remove_temp_files(hass: HomeAssistant, temp_files: list[Path]) -> None:
    """Delete temp files in the executor, ignoring any that are already gone.

    Shielded, so the files still go if the caller is cancelled meanwhile.
    """
    if temp_files:
        await asyncio.shield(
            hass.async_add_executor_job(remove_temp_files, list(temp_files))
        )


async def _async_write_temp_file(
    hass: HomeAssistant, data: bytes, prefix: str, suffix: str = ""
) -> Path:
    """Write data to a new temp file in the executor and return its path.

    The caller deletes the file. If the caller is cancelled while the file
    is written, it is deleted once it has been.
    """

    def write() -> Path:
        temp_fd, temp_name = tempfile.mkstemp(prefix=prefix, suffix=suffix)
        try:
            with os.fdopen(temp_fd, "wb") as file:
                file.write(data)
        except BaseException:
            remove_temp_files([Path(temp_name)])
            raise
        return Path(temp_name)

    future = hass.async_add_executor_job(write)
    try:
        return await asyncio.shield(future)
    except asyncio.CancelledError:

        @callback
        def remove(done: asyncio.Future[Path]) -> None:
            if not done.cancelled() and done.exception() is None:
                hass.async_add_executor_job(remove_temp_files, [done.result()])

        future.add_done_callback(remove)
        raise


async def _async_download_to_temp_file(
    hass: HomeAssistant, url: str, temp_files: list[Path]
) -> Path:
    """Download a URL to a new temp file and return its path."""
    session = async_get_clientsession(hass)
    try:
        async with session.get(url) as resp:
            if resp.status != 200:
                raise HomeAssistantError(f"Failed to download file: HTTP {resp.status}")
            data = await resp.read()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise HomeAssistantError(
            f"Failed to download file: {type(err).__name__} {err}".rstrip()
        ) from err

    temp_path = await _async_write_temp_file(hass, data, "skelly_download_")
    temp_files.append(temp_path)
    return temp_path


async def async_tts_to_temp_file(
    hass: HomeAssistant, media_id: str, engine: str, prefix: str = "skelly_tts_"
) -> Path:
    """Generate the audio for a TTS media source ID into a new temp file.

    The audio is fetched straight from the TTS manager, not over HTTP, so
    this works without a configured HA URL. The caller deletes the file
    (see _async_write_temp_file).
    """
    try:
        extension, data = await tts.async_get_media_source_audio(hass, media_id)
    except Exception as err:
        raise HomeAssistantError(f"Text-to-speech with {engine} failed: {err}") from err
    return await _async_write_temp_file(hass, data, prefix, f".{extension}")


async def _async_tts_media_to_temp_file(
    hass: HomeAssistant, media_id: str, temp_files: list[Path], engine: str
) -> Path:
    """Like async_tts_to_temp_file, adding the file to temp_files."""
    temp_path = await async_tts_to_temp_file(hass, media_id, engine)
    temp_files.append(temp_path)
    return temp_path


async def _async_resolve_media_source_id(
    hass: HomeAssistant, source: str, temp_files: list[Path]
) -> Path:
    """Resolve a media-source:// ID to a local file.

    Local media (including files uploaded through the HA media browser)
    resolves to a filesystem path, which is used directly. Text-to-speech
    IDs are generated into a temp file. Any other media source resolves to
    a URL, which is signed and downloaded to a temp file.
    """
    match = MEDIA_SOURCE_URI_SCHEME_REGEX.match(source)
    if match and match["domain"] == "tts":
        engine = (match["identifier"] or "").partition("?")[0] or "text-to-speech"
        return await _async_tts_media_to_temp_file(hass, source, temp_files, engine)

    try:
        media = await media_source.async_resolve_media(hass, source, None)
    except media_source.MediaSourceError as err:
        raise HomeAssistantError(f"Could not resolve {source}: {err}") from err
    except AssertionError as err:
        # local_source asserts that it can guess a MIME type from the file
        # extension, so an unknown extension or a folder ends up here.
        raise HomeAssistantError(
            f"Could not resolve {source}: not a file, or unsupported file type"
        ) from err
    except (AttributeError, KeyError, ValueError) as err:
        # Malformed IDs such as "media-source://media_source" fail inside
        # media_source with raw exceptions.
        raise HomeAssistantError(f"Could not resolve {source}") from err

    # Only audio (or video, for its audio track) can be converted. This also
    # keeps out camera streams and other endless or non-audio sources.
    if not media.mime_type.startswith(("audio/", "video/")):
        raise HomeAssistantError(
            f"{source} is not audio (media type {media.mime_type})"
        )

    if media.path is not None:
        local_file = Path(media.path)
        if not await hass.async_add_executor_job(local_file.is_file):
            raise HomeAssistantError(f"Media file not found: {source}")
        return local_file

    # Sign the URL if it points at this HA instance, so it can be fetched
    # without an auth header, and make a relative URL absolute. This is the
    # same processing HA applies before handing media to a media player.
    url = async_process_play_media_url(hass, media.url)

    _LOGGER.debug("Downloading media source %s", source)
    return await _async_download_to_temp_file(hass, url, temp_files)


def _resolve_media_url_path(hass: HomeAssistant, source: str) -> Path:
    """Map a /media/<dir_id>/<path> URL to a filesystem path.

    HA serves local media at /media/<dir_id>/<path>, which corresponds to
    hass.config.media_dirs[dir_id]/<path>.
    """
    dir_id, _, location = source[7:].partition("/")  # Remove '/media/'
    if (base := hass.config.media_dirs.get(dir_id)) is None:
        media_dirs = ", ".join(hass.config.media_dirs) or "none"
        raise HomeAssistantError(
            f'Unknown media directory "{dir_id}" in {source}. Paths starting '
            "with /media/ must be /media/<media_dir>/<path>, for example "
            f"/media/local/sounds/boo.mp3 (configured media dirs: {media_dirs})."
        )

    # Same checks as HA's local media source: no "..", "~" or absolute paths.
    # Symlinks inside the media dir are allowed, as they are in HA.
    try:
        raise_if_invalid_path(location)
    except ValueError as err:
        raise HomeAssistantError(f"Invalid media path: {source}") from err
    if Path(location).is_absolute():
        raise HomeAssistantError(f"Invalid media path: {source}")
    local_file = Path(base, location)

    if not local_file.is_file():
        raise HomeAssistantError(f"Media file not found: {source}")
    return local_file


async def async_resolve_audio_source(
    hass: HomeAssistant, source: str, temp_files: list[Path]
) -> Path:
    """Resolve an audio source to a local file and return its path.

    The source can be:
    - Local file path
    - HTTP/HTTPS URL (downloaded to a temp file)
    - Home Assistant media URL (/media/<dir_id>/...)
    - Media source ID (media-source://...), including text-to-speech IDs

    Any temp file created here is appended to `temp_files`. The caller owns
    that list and must pass it to async_remove_temp_files once the upload is done,
    whether it succeeded or not.
    """
    _LOGGER.info("Processing file for upload: %s", source)

    if source.startswith(MEDIA_SOURCE_URI_SCHEME):
        return await _async_resolve_media_source_id(hass, source, temp_files)

    if source.startswith(("http://", "https://")):
        # Download from URL
        _LOGGER.debug("Downloading file from URL: %s", source)
        return await _async_download_to_temp_file(hass, source, temp_files)

    if source.startswith("/media/"):
        # HA media file - convert to filesystem path. This touches the
        # filesystem, so run it in the executor.
        return await hass.async_add_executor_job(_resolve_media_url_path, hass, source)

    return await async_resolve_local_file(hass, source)


def _resolve_local_file(hass: HomeAssistant, source: str) -> Path:
    """Return source as a Path if HA may read it (see async_resolve_local_file)."""
    if not hass.config.is_allowed_path(source):
        raise ServiceValidationError(
            f"Not allowed to read {source}: add its folder to "
            "allowlist_external_dirs in configuration.yaml, or use a "
            "media-source://media_source/local/... ID"
        )
    # Resolved, so a symlink swapped after the check can't lead elsewhere
    local_file = Path(source).resolve()
    if not local_file.is_file():
        raise HomeAssistantError(f"File not found: {source}")
    return local_file


async def async_resolve_local_file(hass: HomeAssistant, source: str) -> Path:
    """Return a local file path, if it is in a folder HA may read.

    Like HA's own integrations, only folders in allowlist_external_dirs
    (which include the media folders) may be read, since any user who can
    call an action could otherwise read any file HA can. Raises
    HomeAssistantError if the path isn't allowed or isn't a file.
    """
    # Both checks touch the filesystem
    return await hass.async_add_executor_job(_resolve_local_file, hass, source)


async def async_upload_audio(
    hass: HomeAssistant,
    adapter: Any,
    entry_id: str,
    local_file: Path,
    target_filename: str,
) -> str:
    """Convert a local audio file and upload it to the device.

    Normalizes and validates `target_filename`, converts `local_file` to the
    device's 44.1 kHz mono MP3 format (honoring the bitrate override), and
    transfers it while updating the transfer progress sensor. If a file with
    the same name already exists on the device, it is replaced: deleted
    first, since an overwrite leaks the device's settings record for the file
    (see _async_delete_for_replace), and its movement/eye/light settings and
    place in the play order are restored after the upload. Refreshes the file
    list on success.

    `local_file` itself is never deleted; temp files created during
    conversion are. Returns the filename stored on the device.
    """
    target_filename = normalize_target_filename(target_filename)

    # Get the transfer progress sensor for this entry
    transfer_sensor = _get_transfer_sensor(hass, entry_id)

    # Create file transfer manager. It is registered for cancellation only
    # once this upload holds the action lock (see below), so a second upload
    # waiting for the lock can't take the place of the one transferring.
    transfer_manager = FileTransferManager()
    transfers: dict[str, FileTransferManager] = hass.data.setdefault(
        FILE_TRANSFERS_KEY, {}
    )

    temp_files: list[Path] = []
    file_list_refreshed = False
    # Set once the file this upload replaces has been deleted
    deleted_old_file = False
    # Set if a failed upload still left the new file on the device
    new_file_landed = False

    # Define progress callback for sensor updates
    def progress_callback(sent_chunks: int, total_chunks: int) -> None:
        """Update progress sensor."""
        if transfer_sensor:
            transfer_sensor.update_progress(sent_chunks, total_chunks, target_filename)

    try:
        # Get coordinator early to check for bitrate override
        coordinator = skelly_data(hass, entry_id).coordinator

        # The cached list says whether this upload replaces a file; the
        # device's list, read below, decides
        existing_file = next(
            (f for f in coordinator.file_list if f.name == target_filename), None
        )
        config_entry = hass.config_entries.async_get_entry(entry_id)
        profile = get_device_profile(config_entry) if config_entry else None

        # Check if bitrate override is enabled
        bitrate = None
        if coordinator.data:
            override_enabled = coordinator.data.get("override_bitrate", False)
            if override_enabled:
                bitrate = coordinator.data.get("bitrate_override")
                _LOGGER.debug("Using bitrate override: %s", bitrate)

        # Process audio to the device format (44.1 kHz mono MP3)
        # Run audio processing in executor to avoid blocking event loop
        _LOGGER.debug("Processing audio file: %s", local_file)
        processed_file = await hass.async_add_executor_job(
            AudioProcessor.process_file, local_file, None, bitrate
        )
        if Path(processed_file) != Path(local_file):
            temp_files.append(Path(processed_file))

        # Read file data using executor to avoid blocking
        file_data = await hass.async_add_executor_job(Path(processed_file).read_bytes)

        # Acquire lock to prevent concurrent coordinator updates during file transfer
        _LOGGER.debug("Acquiring lock for file transfer")
        async with coordinator.action_lock:
            # Store in hass.data for potential cancellation
            transfers[entry_id] = transfer_manager
            if transfer_sensor:
                transfer_sensor.set_started(target_filename)

            # Upload to device
            _LOGGER.info(
                "Uploading file to entry %s as %s",
                entry_id,
                target_filename,
            )

            # Chunk size and chunk delay overrides, if they're on
            override_chunk_size = None
            override_chunk_delay = None
            overrides = coordinator.data or {}
            if overrides.get("override_chunk_size", False):
                override_chunk_size = overrides.get(
                    "chunk_size_override", FileTransferManager.DEFAULT_CHUNK_SIZE
                )
                _LOGGER.debug(
                    "Using chunk size override: %d bytes", override_chunk_size
                )
            if overrides.get("override_chunk_delay", False):
                override_chunk_delay = overrides.get(
                    "chunk_delay_override", FileTransferManager.DEFAULT_CHUNK_DELAY_MS
                )
                _LOGGER.debug("Using chunk delay override: %d ms", override_chunk_delay)

            # A new file makes the device rewrite its play order, and it
            # gets that wrong (it drops one entry and lists another twice).
            # With MAX_PLAY_ORDER_LENGTH files enabled it leaves the order
            # alone instead, and the new file disabled. Read the order now so
            # it can be put right afterwards. The cached file list may not
            # know the file, so the device's list decides whether it's new.
            previous_order: list[int] | None = None
            previous_list: list[parser.FileInfoEvent] = []
            replaced: parser.FileInfoEvent | None = None
            if coordinator.playback_active:
                if existing_file is not None:
                    # The old file is deleted first, which needs the list
                    raise HomeAssistantError(
                        f"The device is playing a file, so {target_filename} "
                        "can't be replaced now. Try again once playback has "
                        "stopped."
                    )
                # Querying the device mid-playback can stop the file
                _LOGGER.warning(
                    "A file is playing, so the file list and play order won't "
                    "be checked for uploading %s; if the device has a file of "
                    "this name, it's uploaded over, with its settings reset",
                    target_filename,
                )
            else:
                try:
                    file_list = await async_load_file_list_for_change(
                        adapter, coordinator
                    )
                except Exception as err:
                    if existing_file is not None:
                        raise HomeAssistantError(
                            "Couldn't read the device's file list to replace "
                            f"{target_filename}: {err}"
                        ) from err
                    _LOGGER.warning(
                        "Couldn't read the file list before uploading %s, so "
                        "the play order can't be put right afterwards, and a "
                        "file of this name would be uploaded over, with its "
                        "settings reset: %r",
                        target_filename,
                        err,
                    )
                else:
                    previous_list = list(file_list)
                    replaced = next(
                        (f for f in file_list if f.name == target_filename), None
                    )
                    if replaced is not None:
                        # Read with the file list
                        previous_order = (
                            coordinator.data.get("file_order")
                            if coordinator.data
                            else None
                        )
                    else:
                        try:
                            previous_order = (
                                await coordinator.async_refresh_file_order()
                            )
                        except Exception as err:  # noqa: BLE001
                            _LOGGER.warning(
                                "Couldn't read the play order before uploading "
                                "%s, so it can't be put right afterwards: %r",
                                target_filename,
                                err,
                            )

            lighting = None
            if replaced is not None:
                if profile:
                    lighting = file_lighting_state(coordinator, profile, replaced)
                # Refuse before the old file is gone
                await transfer_manager.check_free_space(
                    adapter.client, len(file_data), replacing=True
                )
                try:
                    await _async_delete_for_replace(adapter, replaced)
                except HomeAssistantError:
                    # A timed-out delete may have gone through
                    await _async_tidy_after_failed_replace(
                        adapter,
                        coordinator,
                        profile,
                        replaced,
                        lighting,
                        previous_list,
                        previous_order,
                    )
                    raise
                deleted_old_file = True

            try:
                await transfer_manager.send_file(
                    adapter.client,
                    file_data,
                    target_filename,
                    progress_callback,
                    override_chunk_size,
                    override_chunk_delay,
                )
            except Exception:
                if replaced is not None:
                    new_file_landed = await _async_tidy_after_failed_replace(
                        adapter,
                        coordinator,
                        profile,
                        replaced,
                        lighting,
                        previous_list,
                        previous_order,
                    )
                raise

            _LOGGER.info(
                "Successfully sent file %s to entry %s",
                target_filename,
                entry_id,
            )

            # The file list is refreshed below; mark it first, so that UIs
            # don't show the old list as current once the transfer is done
            coordinator.mark_file_list_loading()

            # Update sensor to show completion
            if transfer_sensor:
                transfer_sensor.set_complete()

            if replaced is not None:
                await _async_restore_replaced_file(
                    adapter,
                    coordinator,
                    profile,
                    replaced,
                    lighting,
                    previous_list,
                    previous_order,
                )
            elif previous_order is not None:
                # Reads the file list, so the refresh below isn't needed
                file_list_refreshed = await _async_put_new_file_first(
                    adapter,
                    coordinator,
                    target_filename,
                    previous_order,
                )

    except FileTransferCancelled:
        _LOGGER.warning("File transfer was cancelled: %s", target_filename)
        if transfer_sensor:
            transfer_sensor.set_cancelled()
        raise HomeAssistantError(
            _with_old_file_note(
                "File transfer was cancelled", deleted_old_file, new_file_landed
            )
        ) from None
    except FileTransferError as exc:
        _LOGGER.error("File transfer failed: %s", exc)
        if transfer_sensor:
            transfer_sensor.set_error(str(exc))
        raise HomeAssistantError(
            _with_old_file_note(
                f"File transfer failed: {exc}", deleted_old_file, new_file_landed
            )
        ) from exc
    except HomeAssistantError as exc:
        # Refused before or around the transfer (playing, delete failed)
        _LOGGER.error("Upload of %s failed: %s", target_filename, exc)
        # Not over another upload's progress (see transfer_failed)
        if transfer_sensor and transfers.get(entry_id) in (None, transfer_manager):
            transfer_sensor.set_error(str(exc))
        raise
    except Exception as exc:
        error = transfer_failed(hass, entry_id, exc, transfer_manager)
        raise HomeAssistantError(
            _with_old_file_note(str(error), deleted_old_file, new_file_landed)
        ) from exc
    finally:
        # Remove from tracking, unless another upload has taken over
        if transfers.get(entry_id) is transfer_manager:
            del transfers[entry_id]

        await async_remove_temp_files(hass, temp_files)

    if not file_list_refreshed:
        _LOGGER.debug("Refreshing file list after successful upload")
        await coordinator.async_refresh_file_list()

    return target_filename


def _with_old_file_note(message: str, deleted: bool, landed: bool = False) -> str:
    """Add a note to an error message if the replaced file was deleted."""
    if not deleted:
        return message
    if landed:
        return (
            f"{message.rstrip('.')}. The old file was deleted before the upload, "
            "but the new one is on the device, with the old one's settings."
        )
    return f"{message.rstrip('.')}. The old file was deleted before the upload."


async def _async_delete_for_replace(
    adapter: Any, old_file: parser.FileInfoEvent
) -> None:
    """Delete a file that an upload under its name is about to replace.

    The device does take an upload under an existing name, but keeps the old
    file's settings record (movement, eye, lights) as well as the new one's,
    until the next format. It holds only about 30 records and misbehaves past
    that (see MAX_SETTINGS_RECORDS), so the old file is deleted first, which
    frees its record. The caller must hold coordinator.action_lock.
    """
    _LOGGER.info(
        "Deleting %s (index=%d, cluster=%d) to replace it",
        old_file.name,
        old_file.file_index,
        old_file.cluster,
    )
    try:
        success = await adapter.client.delete_file_with_confirmation(
            old_file.file_index, old_file.cluster, timeout=10.0
        )
    except TimeoutError:
        raise HomeAssistantError(
            f"Timeout waiting for the device to delete the old {old_file.name}, "
            "so it wasn't replaced. It may have been deleted anyway."
        ) from None
    if not success:
        raise HomeAssistantError(
            f"The device didn't delete the old {old_file.name}, so it wasn't replaced"
        )


async def _async_tidy_after_failed_replace(
    adapter: Any,
    coordinator: Any,
    profile: dict | None,
    replaced: parser.FileInfoEvent,
    lighting: Any,
    previous_list: list[parser.FileInfoEvent],
    previous_order: list[int] | None,
) -> bool:
    """Read the file list after a replace failed, and fix the play order.

    If the old file was deleted (a failed upload, or a delete that timed out
    but went through), the device has renumbered the files above it and kept
    its play order entry, which then points at another file. The list is
    read again either way, so no stale indices stay cached. If the new file
    landed anyway (the upload failed at its end), it gets the old file's
    settings and place, as after a replace that worked. The caller must
    hold coordinator.action_lock. Errors are logged, not raised. Returns
    True if the new file landed.
    """
    try:
        file_list = await async_load_file_list_for_change(adapter, coordinator)
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning(
            "Couldn't read the file list after the failed replace of %s, so "
            "the play order was left as the device set it: %r",
            replaced.name,
            err,
        )
        return False
    still_there = any(
        f.name == replaced.name and f.cluster == replaced.cluster for f in file_list
    )
    if still_there:
        return False
    # Files of this name the device had before (names needn't be unique)
    old_clusters = {f.cluster for f in previous_list if f.name == replaced.name}
    if any(
        f.name == replaced.name and f.cluster not in old_clusters for f in file_list
    ):
        # The upload landed although it failed at the end (no confirmation):
        # give the new file the old one's settings and place
        await _async_restore_replaced_file(
            adapter,
            coordinator,
            profile,
            replaced,
            lighting,
            previous_list,
            previous_order,
        )
        return True
    if previous_order is not None:
        await async_put_order_right_after_delete(
            adapter,
            coordinator,
            replaced,
            previous_list,
            previous_order,
            file_list=file_list,
        )
    return False


async def _async_restore_replaced_file(
    adapter: Any,
    coordinator: Any,
    profile: dict | None,
    replaced: parser.FileInfoEvent,
    lighting: Any,
    previous_list: list[parser.FileInfoEvent],
    previous_order: list[int] | None,
) -> None:
    """Give a file uploaded to replace a deleted one its settings and place.

    `replaced` is the deleted file, with its settings, and `lighting` its
    file_lighting_state. The new file's cluster comes from the device's file
    list, read here. Then the play order is put right after the delete, with
    the new file in the old one's place (see
    async_put_order_right_after_delete). The caller must hold
    coordinator.action_lock. Errors are logged, not raised, since the upload
    itself succeeded.
    """
    name = replaced.name
    try:
        file_list = await async_load_file_list_for_change(adapter, coordinator)
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning(
            "Couldn't read the file list after replacing %s, so its settings "
            "and play order place weren't restored: %r",
            name,
            err,
        )
        return
    # The upload gave it the top index
    new_file = max(
        (f for f in file_list if f.name == name),
        key=lambda f: f.file_index,
        default=None,
    )
    if new_file is None:
        _LOGGER.warning(
            "%s isn't in the device's file list after the upload, so its "
            "settings and play order place weren't restored",
            name,
        )
        return
    if profile:
        try:
            await async_restore_file_settings(
                adapter.client,
                profile,
                new_file.cluster,
                name,
                replaced,
                lighting,
            )
            _LOGGER.info("Restored the settings of replaced file %s", name)
        except Exception:
            _LOGGER.exception("Failed to restore the settings of %s", name)
    if previous_order is not None:
        await async_put_order_right_after_delete(
            adapter,
            coordinator,
            replaced,
            previous_list,
            previous_order,
            replacement=name,
            file_list=file_list,
        )


async def _async_put_new_file_first(
    adapter: Any,
    coordinator: Any,
    filename: str,
    previous_order: list[int],
) -> bool:
    """Make a newly uploaded file first in the play order.

    The other files keep the order and enabled state they had before the
    upload (`previous_order`). With MAX_PLAY_ORDER_LENGTH files enabled
    already, the last of them is disabled to make room (the device leaves a
    full order alone, with the new file disabled). Only for a file that wasn't
    in the device's file list before the upload. The caller must hold
    coordinator.action_lock. Errors are logged, not raised, since the upload
    itself succeeded. Returns True if the file list was read from the device.
    """
    try:
        file_list = await async_load_file_list_for_change(adapter, coordinator)
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning(
            "Couldn't read the file list after uploading %s, so the play order "
            "was left as the device set it: %r",
            filename,
            err,
        )
        return False

    try:
        new_file = next((f for f in file_list if f.name == filename), None)
        if new_file is None:
            _LOGGER.warning(
                "Uploaded file %s isn't in the device's file list, so the play "
                "order was left as the device set it",
                filename,
            )
            return True

        by_index = {f.file_index: f for f in file_list}
        # The device can list a file twice; keep its first place only
        files = [new_file]
        seen = {new_file.file_index}
        for file_index in previous_order:
            file_info = by_index.get(file_index)
            if file_info is not None and file_index not in seen:
                seen.add(file_index)
                files.append(file_info)
        dropped = files[MAX_PLAY_ORDER_LENGTH:]
        files = files[:MAX_PLAY_ORDER_LENGTH]

        wanted = [f.file_index for f in files]
        current = coordinator.data.get("file_order") if coordinator.data else None
        if current is None or current == wanted:
            await async_restore_live_settings_if_needed(adapter, coordinator)
            return True
        if dropped:
            _LOGGER.warning(
                "At most %d files can be enabled, so %s was disabled to put the "
                "new file %s first",
                MAX_PLAY_ORDER_LENGTH,
                ", ".join(f.name for f in dropped),
                filename,
            )
        _LOGGER.info(
            "Play order after uploading %s is %s (before: %s); setting %s",
            filename,
            current,
            previous_order,
            wanted,
        )
        await async_write_file_order(adapter, coordinator, files)
    except Exception:
        _LOGGER.exception(
            "Failed to put the play order right after uploading %s", filename
        )
    return True


def tts_filename_from_message(message: str) -> str:
    """Build a device filename from a TTS message.

    The message is slugified (words joined by "_") and the stem is cut so
    that "<stem>.mp3" fits MAX_FILENAME_LENGTH. Falls back to "tts.mp3" if
    nothing is left.
    """
    max_stem = MAX_FILENAME_LENGTH - len(".mp3")
    slug = slugify(message, separator="_")
    # HA's slugify returns "unknown" when nothing in the text can be
    # transliterated (punctuation only, some scripts)
    if slug == "unknown" and "unknown" not in message.lower():
        slug = ""
    stem = slug[:max_stem].rstrip("_")
    return f"{stem or DEFAULT_TTS_FILENAME_STEM}.mp3"


async def async_upload_tts(
    hass: HomeAssistant,
    adapter: Any,
    entry_id: str,
    tts_entity: str,
    message: str,
    *,
    target_filename: str | None = None,
    language: str | None = None,
    options: dict[str, Any] | None = None,
) -> str:
    """Speak a message with a TTS entity and upload it as a device file.

    The audio is never cached by HA's TTS cache. Returns the filename stored
    on the device.
    """
    if target_filename:
        # Fail before generating any audio if the name is too long
        target_filename = normalize_target_filename(target_filename)
    else:
        target_filename = tts_filename_from_message(message)

    # Raises HomeAssistantError for an unknown engine or invalid language or
    # options, which is clear enough to pass through as is.
    media_id = tts.generate_media_source_id(
        hass,
        message,
        engine=tts_entity,
        language=language,
        options=options,
        cache=False,
    )

    temp_files: list[Path] = []
    try:
        try:
            local_file = await _async_tts_media_to_temp_file(
                hass, media_id, temp_files, tts_entity
            )
        except Exception as exc:
            raise transfer_failed(hass, entry_id, exc) from exc

        return await async_upload_audio(
            hass, adapter, entry_id, local_file, target_filename
        )
    finally:
        await async_remove_temp_files(hass, temp_files)
