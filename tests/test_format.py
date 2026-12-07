"""Formatting a Skelly: the panel's code-protected commands, the Configure
step, and the show mode Repairs issue a format leads to.
"""

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import issue_registry as ir

from custom_components.skelly_ultra import device_format
from custom_components.skelly_ultra.const import DOMAIN
from custom_components.skelly_ultra.uploads import FILE_TRANSFERS_KEY

from .conftest import coordinator

SHOW_MODE_ISSUE = "show_mode_{}"


def show_mode_issue(hass: HomeAssistant, entry) -> ir.IssueEntry | None:
    return ir.async_get(hass).async_get_issue(
        DOMAIN, SHOW_MODE_ISSUE.format(entry.entry_id)
    )


@pytest.fixture
def device(device):
    """The usual three files, the first one of them a default sound."""
    device.files[0].default_sound = True
    device.live_name = "Bones(Live)"
    return device


async def ws(client, msg_type: str, **msg) -> dict:
    await client.send_json_auto_id({"type": f"skelly_ultra/device/{msg_type}", **msg})
    return await client.receive_json()


async def format_code(client, entry) -> str:
    response = await ws(client, "format_code", entry_id=entry.entry_id)
    assert response["success"], response
    assert response["result"]["entry_id"] == entry.entry_id
    assert response["result"]["expires_in"] == device_format.FORMAT_CODE_SECONDS
    return response["result"]["code"]


async def test_format_with_code(hass, setup_integration, device, hass_ws_client):
    entry = setup_integration
    client = await hass_ws_client(hass)
    assert show_mode_issue(hass, entry) is None

    code = await format_code(client, entry)
    response = await ws(client, "format", entry_id=entry.entry_id, code=code)
    await hass.async_block_till_done()

    assert response["success"], response
    assert device.format_count == 1
    assert [f.name for f in device.files] == ["hello.mp3"]
    # Read again: the files, the reset live name, show mode
    coord = coordinator(hass, entry)
    assert [f.name for f in coord.file_list] == ["hello.mp3"]
    assert coord.data["live_name"] == "Skelly(Live)"
    assert coord.data["settings_record_count"] == 1
    issue = show_mode_issue(hass, entry)
    assert issue is not None
    assert issue.translation_key == "show_mode"
    assert issue.translation_placeholders == {"name": "Ultra Skelly v2"}

    # The code worked once
    response = await ws(client, "format", entry_id=entry.entry_id, code=code)
    assert not response["success"]
    assert response["error"]["code"] == "invalid_code"
    assert device.format_count == 1


async def test_show_mode_issue_goes_once_left(hass, setup_integration, device):
    entry = setup_integration
    device.show_mode = 1
    await coordinator(hass, entry).async_request_refresh(force_immediate=True)
    await hass.async_block_till_done()
    assert show_mode_issue(hass, entry) is not None

    device.show_mode = 0
    await coordinator(hass, entry).async_request_refresh(force_immediate=True)
    await hass.async_block_till_done()
    assert show_mode_issue(hass, entry) is None


async def test_show_mode_issue_removed_with_the_entry(hass, setup_integration, device):
    entry = setup_integration
    device.show_mode = 1
    await coordinator(hass, entry).async_request_refresh(force_immediate=True)
    await hass.async_block_till_done()
    assert show_mode_issue(hass, entry) is not None

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert show_mode_issue(hass, entry) is None


@pytest.mark.parametrize("code", ["", "guess"])
async def test_wrong_code_formats_nothing_and_uses_the_code_up(
    hass, setup_integration, device, hass_ws_client, code
):
    entry = setup_integration
    client = await hass_ws_client(hass)
    real_code = await format_code(client, entry)

    response = await ws(client, "format", entry_id=entry.entry_id, code=code)
    assert response["error"]["code"] == "invalid_code"
    # A wrong try uses the code up, so guessing needs a new code each time
    response = await ws(client, "format", entry_id=entry.entry_id, code=real_code)
    assert response["error"]["code"] == "invalid_code"
    assert device.format_count == 0
    assert len(device.files) == 3


async def test_code_is_for_one_entry(hass, setup_integration, device, hass_ws_client):
    entry = setup_integration
    client = await hass_ws_client(hass)
    await format_code(client, entry)

    response = await ws(client, "format", entry_id=entry.entry_id, code="")
    assert response["error"]["code"] == "invalid_code"
    response = await ws(client, "format", entry_id="other", code="x")
    assert response["error"]["code"] == "not_found"
    assert device.format_count == 0


async def test_expired_code(
    hass, setup_integration, device, hass_ws_client, monkeypatch
):
    entry = setup_integration
    client = await hass_ws_client(hass)
    monkeypatch.setattr(device_format, "FORMAT_CODE_SECONDS", -1.0)
    response = await ws(client, "format_code", entry_id=entry.entry_id)
    code = response["result"]["code"]

    response = await ws(client, "format", entry_id=entry.entry_id, code=code)
    assert response["error"]["code"] == "invalid_code"
    assert device.format_count == 0


async def test_new_code_replaces_the_old_one(
    hass, setup_integration, device, hass_ws_client
):
    entry = setup_integration
    client = await hass_ws_client(hass)
    old = await format_code(client, entry)
    new = await format_code(client, entry)

    response = await ws(client, "format", entry_id=entry.entry_id, code=old)
    assert response["error"]["code"] == "invalid_code"
    assert device.format_count == 0
    # (the wrong try used the new one up too)
    response = await ws(client, "format", entry_id=entry.entry_id, code=new)
    assert response["error"]["code"] == "invalid_code"


@pytest.mark.parametrize("msg_type", ["format_code", "format"])
async def test_admins_only(
    hass,
    setup_integration,
    device,
    hass_ws_client,
    hass_read_only_access_token,
    msg_type,
):
    entry = setup_integration
    client = await hass_ws_client(hass, hass_read_only_access_token)
    extra = {"code": "x"} if msg_type == "format" else {}
    response = await ws(client, msg_type, entry_id=entry.entry_id, **extra)
    assert response["error"]["code"] == "unauthorized"
    assert device.format_count == 0


async def test_refused_during_a_transfer(
    hass, setup_integration, device, hass_ws_client
):
    entry = setup_integration
    client = await hass_ws_client(hass)
    hass.data.setdefault(FILE_TRANSFERS_KEY, {})[entry.entry_id] = object()
    try:
        code = await format_code(client, entry)
        response = await ws(client, "format", entry_id=entry.entry_id, code=code)
    finally:
        del hass.data[FILE_TRANSFERS_KEY][entry.entry_id]

    assert response["error"]["code"] == "format_failed"
    assert "transfer" in response["error"]["message"]
    assert device.format_count == 0


async def test_refused_while_playing(hass, setup_integration, device, hass_ws_client):
    entry = setup_integration
    client = await hass_ws_client(hass)
    coordinator(hass, entry).set_playback(1, True, 4)

    code = await format_code(client, entry)
    response = await ws(client, "format", entry_id=entry.entry_id, code=code)

    assert response["error"]["code"] == "format_failed"
    assert "playing" in response["error"]["message"]
    assert device.format_count == 0
    coordinator(hass, entry).mark_playback_inactive()


async def test_refused_while_disconnected(
    hass, setup_integration, device, hass_ws_client
):
    entry = setup_integration
    client = await hass_ws_client(hass)
    await entry.runtime_data.adapter.disconnect()

    code = await format_code(client, entry)
    response = await ws(client, "format", entry_id=entry.entry_id, code=code)

    assert response["error"]["code"] == "format_failed"
    assert "not connected" in response["error"]["message"]
    assert device.format_count == 0


async def test_device_reports_failure(hass, setup_integration, device, hass_ws_client):
    entry = setup_integration
    client = await hass_ws_client(hass)
    device.format_result = 1

    code = await format_code(client, entry)
    response = await ws(client, "format", entry_id=entry.entry_id, code=code)

    assert response["error"]["code"] == "format_failed"
    assert "failed" in response["error"]["message"]
    assert len(device.files) == 3


async def test_no_result_from_device(
    hass, setup_integration, device, hass_ws_client, monkeypatch
):
    entry = setup_integration
    client = await hass_ws_client(hass)
    device.format_result = None
    monkeypatch.setattr(device_format, "FORMAT_TIMEOUT", 0.1)
    # (as if it formatted without answering)
    del device.files[1:]
    device.show_mode = 1

    code = await format_code(client, entry)
    response = await ws(client, "format", entry_id=entry.entry_id, code=code)

    assert response["error"]["code"] == "format_failed"
    assert "may have formatted anyway" in response["error"]["message"]
    # Read again, in case the files are gone and show mode is on
    assert [f.name for f in coordinator(hass, entry).file_list] == ["hello.mp3"]
    await hass.async_block_till_done()
    assert show_mode_issue(hass, entry) is not None


async def test_unexpected_error_is_a_failed_format(
    hass, setup_integration, device, hass_ws_client, monkeypatch
):
    entry = setup_integration
    client = await hass_ws_client(hass)

    async def broken(*args, **kwargs):
        raise RuntimeError("Not connected")

    monkeypatch.setattr(entry.runtime_data.adapter.client, "send_command", broken)
    code = await format_code(client, entry)
    response = await ws(client, "format", entry_id=entry.entry_id, code=code)

    assert response["error"]["code"] == "format_failed"
    assert "Not connected" in response["error"]["message"]
    assert device.format_count == 0


async def test_refused_while_the_device_stays_busy(
    hass, setup_integration, device, hass_ws_client, monkeypatch
):
    """An upload holds the lock for minutes: no format long after the confirm."""
    entry = setup_integration
    client = await hass_ws_client(hass)
    monkeypatch.setattr(device_format, "LOCK_WAIT", 0.1)
    lock = coordinator(hass, entry).action_lock

    async with lock:
        code = await format_code(client, entry)
        response = await ws(client, "format", entry_id=entry.entry_id, code=code)

    assert response["error"]["code"] == "format_failed"
    assert "busy" in response["error"]["message"]
    assert device.format_count == 0
    assert not lock.locked()


# The Configure dialog


async def open_format_step(hass: HomeAssistant, entry) -> dict:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["options", "format"]
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"next_step_id": "format"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "format"
    assert result["description_placeholders"] == {"name": "Ultra Skelly v2"}
    return result


async def test_configure_formats_once_confirmed(hass, setup_integration, device):
    entry = setup_integration
    options = dict(entry.options)
    result = await open_format_step(hass, entry)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": False}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"confirm": "confirm_required"}
    assert device.format_count == 0

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "formatted"
    assert device.format_count == 1
    assert [f.name for f in device.files] == ["hello.mp3"]
    assert show_mode_issue(hass, entry) is not None
    assert dict(entry.options) == options


async def test_configure_reports_a_failed_format(hass, setup_integration, device):
    entry = setup_integration
    device.format_result = 1
    result = await open_format_step(hass, entry)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "format_failed"
    assert "failed" in result["description_placeholders"]["error"]
    assert len(device.files) == 3


async def test_configure_needs_the_entry_loaded(hass, setup_integration, device):
    entry = setup_integration
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    result = await open_format_step(hass, entry)

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"confirm": True}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "not_loaded"
    assert device.format_count == 0
