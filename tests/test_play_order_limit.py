"""The device holds at most 10 play order entries (PROTOCOL.md, section 11).

Position 11 and up is written over the live settings in flash, so nothing may
write more, and a too-long order read from a device is reported and fixed.
"""

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.skelly_ultra import file_order, uploads
from custom_components.skelly_ultra.const import DOMAIN
from custom_components.skelly_ultra.play_order_issue import issue_id
from custom_components.skelly_ultra.skelly_ultra_pkg import commands, parser
from custom_components.skelly_ultra.skelly_ultra_pkg.constants import (
    MAX_PLAY_ORDER_LENGTH,
)

from .conftest import coordinator
from .test_files import action, needs_ffmpeg, no_write_delays, tone  # noqa: F401


def _order_frame(serials: list[int]) -> bytes:
    """A BBD1 reply as the device sends it: always 27 bytes."""
    frame = b"\xbb\xd1" + bytes([len(serials)])
    frame += b"".join(s.to_bytes(2, "big") for s in serials[:11])
    frame = frame.ljust(26, b"\x00")
    return frame + bytes.fromhex(commands.crc8(frame))


# ---- reading the order -----------------------------------------------------


@pytest.mark.parametrize("count", [0, 5, 10, 11, 12, 14])
def test_order_reply_is_read_by_its_count(count) -> None:
    serials = list(range(1, count + 1))
    event = parser.parse_notification(None, _order_frame(serials))
    assert isinstance(event, parser.FileOrderEvent)
    assert event.count == count
    # The frame has room for 11 serials; the CRC is never one of them
    assert event.file_indices == serials[:11]


def test_order_reply_crc_is_not_read_as_a_file() -> None:
    """With 14 entries the CRC came after 11 serials and was read as file 4."""
    frame = _order_frame([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14])
    frame = frame[:-1] + b"\x04"
    assert parser.parse_notification(None, frame).file_indices == list(range(1, 12))


# ---- writing the order -----------------------------------------------------


@pytest.mark.parametrize(("total", "index"), [(11, 1), (10, 11), (0, 1), (5, -1)])
def test_order_command_refuses_too_long_orders(total, index) -> None:
    with pytest.raises(ValueError):
        commands.set_file_order(total, index, 1, "a.mp3")


def test_order_command_takes_ten() -> None:
    assert commands.set_file_order(MAX_PLAY_ORDER_LENGTH, MAX_PLAY_ORDER_LENGTH, 1, "a")


def _add_files(device, count: int) -> None:
    for i in range(count):
        device.add_file(f"f{i:02}.mp3", duration=1)


def _order_writes(device) -> list[bytes]:
    return [w for w in device.writes if w[:2] == b"\xaa\xc9"]


@pytest.fixture
def twelve_files(device):
    """The device has 12 files (hello, laugh, scream, f00..f08), all enabled."""
    _add_files(device, 9)
    return device


async def test_service_refuses_eleven_files(
    hass, twelve_files, setup_integration, device
):
    names = [f.name for f in device.files[:11]]
    before = list(device.order)
    device.writes.clear()
    with pytest.raises(HomeAssistantError, match="10"):
        await action(hass, "set_file_order", filenames=names)
    assert _order_writes(device) == []
    assert device.order == before
    assert not device.live_settings_corrupted


async def test_service_takes_ten_files(hass, twelve_files, setup_integration, device):
    names = [f.name for f in device.files[:10]]
    await action(hass, "set_file_order", filenames=names)
    assert device.file_names_in_order() == names
    assert not device.live_settings_corrupted


async def test_write_guard_sends_nothing_past_ten(
    hass, twelve_files, setup_integration, device
):
    entry = setup_integration
    data = entry.runtime_data
    files = data.coordinator.file_list[:11]
    device.writes.clear()
    with pytest.raises(HomeAssistantError):
        await file_order.async_write_file_order(data.adapter, data.coordinator, files)
    assert _order_writes(device) == []


# ---- upload and delete fix-ups -----------------------------------------------


@needs_ffmpeg
async def test_upload_with_ten_enabled_puts_new_first_and_drops_the_last(
    hass,
    device,
    setup_integration,
    tone,  # noqa: F811
):
    device.d2_count = 25  # says nothing about the files
    _add_files(device, 7)
    names = [f.name for f in device.files]
    await action(hass, "set_file_order", filenames=names)
    assert len(device.order) == 10
    await action(hass, "send_file", file_path=str(tone), target_filename="new.mp3")
    assert device.file_names_in_order() == ["new.mp3", *names[:9]]
    assert not device.live_settings_corrupted


@needs_ffmpeg
async def test_overwrite_with_ten_enabled_leaves_the_order(
    hass,
    device,
    setup_integration,
    tone,  # noqa: F811
):
    _add_files(device, 8)
    names = [f.name for f in device.files[:10]]
    await action(hass, "set_file_order", filenames=names)
    await action(hass, "send_file", file_path=str(tone), target_filename="f07.mp3")
    assert device.file_names_in_order() == names


@needs_ffmpeg
async def test_overwrite_unknown_to_ha_with_ten_enabled_leaves_the_order(
    hass,
    device,
    setup_integration,
    tone,  # noqa: F811
):
    """The order is unchanged after a new upload at 10 too; the device's
    file list, read before the upload, decides."""
    device.d2_count = 25  # says nothing about the files
    _add_files(device, 7)
    names = [f.name for f in device.files]
    await action(hass, "set_file_order", filenames=names)
    # A disabled file HA's cached list doesn't know about
    device.add_file("unknown.mp3", duration=1, eye_icon=5)
    device.order.remove(device.file("unknown.mp3").index)
    await action(hass, "send_file", file_path=str(tone), target_filename="unknown.mp3")
    assert device.file_names_in_order() == names
    # Known as an overwrite now, so its settings were restored too
    assert device.file("unknown.mp3").eye_icon == 5


@needs_ffmpeg
async def test_upload_without_the_device_file_list_leaves_the_order(
    hass,
    device,
    setup_integration,
    tone,  # noqa: F811
    monkeypatch,
):
    """Without the list it can't tell new from overwrite: no order write."""
    real_load = uploads.async_load_file_list_for_change
    calls = 0

    async def first_load_fails(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise HomeAssistantError("no file list")
        return await real_load(*args, **kwargs)

    monkeypatch.setattr(uploads, "async_load_file_list_for_change", first_load_fails)
    device.writes.clear()
    await action(hass, "send_file", file_path=str(tone), target_filename="new.mp3")
    assert calls == 1
    assert _order_writes(device) == []


async def test_order_write_after_a_too_long_one_restores_the_live_settings(
    hass, twelve_files, setup_integration, device
):
    """Any order that fits sends the live settings again, not just the fix."""
    entry = setup_integration
    device.lights[0].effect_mode = 0x33
    await coordinator(hass, entry).async_refresh()
    await action(hass, "set_file_order", filenames=["hello.mp3"])
    assert device.lights[0].effect_mode == 1
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id(entry.entry_id)) is None


async def test_failed_restore_keeps_the_issue_until_a_retry_works(
    hass, twelve_files, setup_integration, device, monkeypatch, hass_ws_client
):
    entry = setup_integration
    issues = ir.async_get(hass)
    real_push = file_order.async_push_live_settings

    async def lost_connection(*args, **kwargs):
        raise RuntimeError("link lost")

    monkeypatch.setattr(file_order, "async_push_live_settings", lost_connection)
    device.lights[0].effect_mode = 0x33
    await coordinator(hass, entry).async_refresh()
    with pytest.raises(HomeAssistantError, match="sending the live settings failed"):
        await action(hass, "set_file_order", filenames=["hello.mp3"])
    # The order was cut, but the lights are still broken: the issue stays
    assert device.file_names_in_order() == ["hello.mp3"]
    assert device.lights[0].effect_mode == 0x33
    assert issues.async_get_issue(DOMAIN, issue_id(entry.entry_id)) is not None
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": "skelly_ultra/files/list", "entry_id": entry.entry_id}
    )
    payload = (await client.receive_json())["result"]
    assert payload["file_order_length"] == 1
    assert payload["play_order_repair_needed"] is True

    # A failed fix is reported, not an unknown error
    await client.send_json_auto_id(
        {"type": "skelly_ultra/files/shorten_play_order", "entry_id": entry.entry_id}
    )
    reply = await client.receive_json()
    assert not reply["success"]
    assert reply["error"]["code"] == "shorten_failed"

    monkeypatch.setattr(file_order, "async_push_live_settings", real_push)
    await client.send_json_auto_id(
        {"type": "skelly_ultra/files/shorten_play_order", "entry_id": entry.entry_id}
    )
    assert (await client.receive_json())["success"]
    assert device.lights[0].effect_mode == 1
    assert issues.async_get_issue(DOMAIN, issue_id(entry.entry_id)) is None


async def test_restore_waits_for_the_live_settings_to_be_read(
    hass, twelve_files, setup_integration, device
):
    entry = setup_integration
    coordinator(hass, entry).async_merge_data({"lights": []})
    with pytest.raises(HomeAssistantError, match="haven't been read"):
        await action(hass, "set_file_order", filenames=["hello.mp3"])
    assert coordinator(hass, entry).live_settings_need_repair
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id(entry.entry_id))


async def test_restore_updates_the_data_at_once(
    hass, twelve_files, setup_integration, device
):
    entry = setup_integration
    device.lights[0].effect_mode = 0x33
    await coordinator(hass, entry).async_refresh()
    await action(hass, "set_file_order", filenames=["hello.mp3"])
    data = coordinator(hass, entry).data
    assert data["lights"][0]["effect_mode"] == 1
    assert not coordinator(hass, entry).live_settings_need_repair


async def test_order_write_that_fits_sends_no_live_settings(
    hass, device, setup_integration
):
    device.writes.clear()
    await action(hass, "set_file_order", filenames=["hello.mp3"])
    # No light or eye writes (F1..F9)
    assert not [w for w in device.writes if w[1] & 0xF0 == 0xF0]
    assert _order_writes(device)


async def test_delete_with_a_too_long_order_keeps_ten(
    hass, twelve_files, setup_integration, device
):
    await action(hass, "delete_file", filename="hello.mp3")
    assert len(device.order) == MAX_PLAY_ORDER_LENGTH
    assert device.file_names_in_order() == [f.name for f in device.files[:10]]
    assert not device.live_settings_corrupted


async def test_issue_and_repair_survive_a_reload(
    hass, twelve_files, setup_integration, device, monkeypatch
):
    """Once the order fits only the issue remembers the settings need sending."""
    entry = setup_integration

    async def lost_connection(*args, **kwargs):
        raise RuntimeError("link lost")

    monkeypatch.setattr(file_order, "async_push_live_settings", lost_connection)
    with pytest.raises(HomeAssistantError):
        await action(hass, "set_file_order", filenames=["hello.mp3"])
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id(entry.entry_id))
    assert issue.translation_key == "live_settings_not_restored"
    assert issue.is_persistent

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert coordinator(hass, entry).live_settings_need_repair
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id(entry.entry_id))


# ---- a too-long order on the device ----------------------------------------


async def test_too_long_order_raises_a_repair_issue(
    hass, twelve_files, setup_integration, device
):
    entry = setup_integration
    data = coordinator(hass, entry).data
    assert data["file_order_length"] == 12
    assert data["file_order"] == device.order[:11]
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id(entry.entry_id))
    assert issue is not None
    assert issue.is_fixable
    assert issue.translation_placeholders["length"] == "12"
    assert issue.translation_placeholders["max"] == "10"


async def test_no_issue_for_ten(hass, device, setup_integration):
    entry = setup_integration
    assert coordinator(hass, entry).data["file_order_length"] == 3
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id(entry.entry_id)) is None


async def _run_fix_flow(hass, hass_client, entry) -> dict:
    """Run the issue's fix flow through Home Assistant's repairs API."""
    assert await async_setup_component(hass, "repairs", {})
    client = await hass_client()
    resp = await client.post(
        "/api/repairs/issues/fix",
        json={"handler": DOMAIN, "issue_id": issue_id(entry.entry_id)},
    )
    assert resp.status == 200, await resp.text()
    form = await resp.json()
    assert form["step_id"] == "confirm"
    assert form["description_placeholders"]["length"] == "12"
    resp = await client.post(f"/api/repairs/issues/fix/{form['flow_id']}", json={})
    assert resp.status == 200, await resp.text()
    result = await resp.json()
    await hass.async_block_till_done()
    return result


async def test_fix_flow_keeps_ten_and_restores_the_live_settings(
    hass, twelve_files, setup_integration, device, hass_client
):
    entry = setup_integration
    # What a 12 entry write did on a real device: garbage light modes
    for light in device.lights:
        light.effect_mode, light.color_cycle = 0x33, 0x33
    device.lights[1].effect_mode, device.lights[1].color_cycle = 3, 1  # still fine
    device.lights[1].rgb = (1, 2, 3)
    device.eye_icon = 0x41
    await coordinator(hass, entry).async_refresh()

    result = await _run_fix_flow(hass, hass_client, entry)

    assert result["type"] == "create_entry"
    assert device.file_names_in_order() == [f.name for f in device.files[:10]]
    assert device.lights[0].effect_mode == 1
    assert device.lights[0].color_cycle == 0
    assert device.lights[0].rgb == (255, 255, 255)
    assert (device.lights[1].effect_mode, device.lights[1].rgb) == (3, (1, 2, 3))
    assert device.eye_icon == 1
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id(entry.entry_id)) is None


async def test_fix_flow_shows_an_error_while_playing(
    hass, twelve_files, setup_integration, device, hass_client
):
    entry = setup_integration
    coordinator(hass, entry).mark_playback_active(30)
    result = await _run_fix_flow(hass, hass_client, entry)
    coordinator(hass, entry).mark_playback_inactive()
    assert result["type"] == "form"
    assert result["errors"] == {"base": "shorten_failed"}
    assert len(device.order) == 12


async def test_websocket_shows_length_and_shortens(
    hass, twelve_files, setup_integration, device, hass_ws_client
):
    entry = setup_integration
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": "skelly_ultra/files/list", "entry_id": entry.entry_id}
    )
    payload = (await client.receive_json())["result"]
    assert payload["file_order_length"] == 12
    assert payload["max_play_order_length"] == 10

    await client.send_json_auto_id(
        {"type": "skelly_ultra/files/shorten_play_order", "entry_id": entry.entry_id}
    )
    reply = await client.receive_json()
    assert reply["success"], reply
    assert reply["result"]["file_order"] == device.order
    assert len(device.order) == 10
