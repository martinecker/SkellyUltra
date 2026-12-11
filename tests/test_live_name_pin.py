"""The set_live_name and set_pin actions (FB): the live mode speaker's
classic Bluetooth name and PIN.
"""

from unittest.mock import Mock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.skelly_ultra import live_name_pin
from custom_components.skelly_ultra.skelly_ultra_pkg.client import ConnectionLostError

from .test_files import action, sensor


@pytest.fixture(autouse=True)
def no_check_delays():
    with patch.object(live_name_pin, "CHECK_DELAYS", (0, 0)):
        yield


def fb_writes(device) -> list[bytes]:
    return [w for w in device.writes if w[:2] == b"\xaa\xfb"]


async def test_set_live_name_keeps_the_pin(hass, setup_integration, device):
    device.pin_code = "4321"
    await action(hass, "set_live_name", name="Bones")

    assert device.live_name == "Bones(Live)"
    assert device.pin_code == "4321"
    # The Wi-Fi password went back as the device reported it
    assert device.wifi_password == "pass1234"
    assert sensor(hass, setup_integration, "live_name") == "Bones(Live)"


async def test_set_live_name_with_the_suffix(hass, setup_integration, device):
    await action(hass, "set_live_name", name="  Mr Bones (Live) ")
    assert device.live_name == "Mr Bones(Live)"


async def test_set_pin_keeps_the_name(hass, setup_integration, device):
    device.live_name = "Bones(Live)"
    await action(hass, "set_pin", pin="0042")

    assert device.pin_code == "0042"
    assert device.live_name == "Bones(Live)"
    assert sensor(hass, setup_integration, "pin_code") == "0042"


async def test_nothing_sent_when_nothing_changes(hass, setup_integration, device):
    await action(hass, "set_pin", pin=device.pin_code)
    await action(hass, "set_live_name", name="Skelly")
    assert fb_writes(device) == []


@pytest.mark.parametrize(
    ("service", "data", "message"),
    [
        ("set_live_name", {"name": ""}, "cannot be empty"),
        ("set_live_name", {"name": "(Live)"}, "cannot be empty"),
        ("set_live_name", {"name": "Knöchel"}, "plain ASCII"),
        ("set_live_name", {"name": "x" * 23}, "longer than 22"),
        ("set_pin", {"pin": "123"}, "exactly 4 digits"),
        ("set_pin", {"pin": "12a4"}, "exactly 4 digits"),
        ("set_pin", {"pin": "١٢٣٤"}, "exactly 4 digits"),
    ],
)
async def test_bad_values_are_refused(
    hass, setup_integration, device, service, data, message
):
    with pytest.raises(ServiceValidationError, match=message):
        await action(hass, service, **data)
    assert fb_writes(device) == []


async def test_longest_name(hass, setup_integration, device):
    await action(hass, "set_live_name", name="x" * 22)
    assert device.live_name == "x" * 22 + "(Live)"


async def test_device_ignoring_it_is_an_error(hass, setup_integration, device):
    device.takes_pin_and_name = False
    with pytest.raises(HomeAssistantError, match="didn't take the change"):
        await action(hass, "set_live_name", name="Bones")
    assert len(fb_writes(device)) == 1
    assert device.live_name == "Skelly(Live)"


async def test_unusable_pin_on_the_device(hass, setup_integration, device):
    """A name alone can't be sent if the PIN can't be sent back."""
    device.pin_code = "12\x0034"
    with pytest.raises(
        HomeAssistantError, match="Set it first with skelly_ultra.set_pin"
    ):
        await action(hass, "set_live_name", name="Bones")
    assert fb_writes(device) == []


async def test_not_connected(hass, setup_integration, device):
    device.drop_connection()
    await hass.async_block_till_done()
    with pytest.raises(HomeAssistantError, match="not connected"):
        await action(hass, "set_pin", pin="1111")
    assert device.pin_code == "1234"


async def test_busy_device(hass, setup_integration, device):
    coordinator = setup_integration.runtime_data.coordinator
    with patch.object(live_name_pin, "LOCK_WAIT", 0.01):
        async with coordinator.action_lock:
            with pytest.raises(HomeAssistantError, match="busy"):
                await action(hass, "set_pin", pin="1111")
    assert fb_writes(device) == []


async def test_taken_on_the_second_check(hass, setup_integration, device):
    device.pin_and_name_lag = 1
    await action(hass, "set_live_name", name="Bones")
    assert device.live_name == "Bones(Live)"
    assert sensor(hass, setup_integration, "live_name") == "Bones(Live)"


async def test_sensors_follow_while_a_file_plays(hass, setup_integration, device):
    """Polls are skipped during playback; the checked values still show."""
    coordinator = setup_integration.runtime_data.coordinator
    with patch.object(
        type(coordinator),
        "playback_active",
        new_callable=lambda: property(lambda s: True),
    ):
        await action(hass, "set_pin", pin="9876")
    assert sensor(hass, setup_integration, "pin_code") == "9876"


def fail_device_params_after(client, monkeypatch, answers: int, error) -> list:
    """Make BBE0 queries after the first `answers` raise error; returns the
    list of calls."""
    get_params = client.get_device_params
    calls = []

    async def query(*args, **kwargs):
        calls.append(1)
        if len(calls) > answers:
            raise error
        return await get_params(*args, **kwargs)

    monkeypatch.setattr(client, "get_device_params", query)
    return calls


async def test_connection_lost_after_sending(
    hass, setup_integration, device, monkeypatch
):
    client = setup_integration.runtime_data.adapter.client
    fail_device_params_after(client, monkeypatch, 1, ConnectionLostError())
    with pytest.raises(
        HomeAssistantError, match="Lost the connection.*may have taken the change"
    ):
        await action(hass, "set_live_name", name="Bones")
    assert device.live_name == "Bones(Live)"


async def test_no_answer_after_sending(hass, setup_integration, device, monkeypatch):
    client = setup_integration.runtime_data.adapter.client
    calls = fail_device_params_after(client, monkeypatch, 1, TimeoutError())
    with pytest.raises(
        HomeAssistantError, match="didn't answer. It may have taken the change anyway"
    ):
        await action(hass, "set_pin", pin="1111")
    # The first query and both checks (then a poll, in the background)
    assert len(calls) >= 3


async def test_unexpected_error_is_a_home_assistant_error(
    hass, setup_integration, device, monkeypatch
):
    client = setup_integration.runtime_data.adapter.client

    async def fail(*args, **kwargs):
        raise RuntimeError("Not connected")

    monkeypatch.setattr(client, "set_pin_and_name", fail)
    with pytest.raises(HomeAssistantError, match="Unexpected error") as err:
        await action(hass, "set_pin", pin="1111")
    assert "may have taken" not in str(err.value)


async def test_unusable_name_on_the_device(hass, setup_integration, device):
    """A PIN alone can't be sent if the name can't be sent back."""
    device.live_name = "x" * 23 + "(Live)"
    with pytest.raises(
        HomeAssistantError, match="Set it first with skelly_ultra.set_live_name"
    ):
        await action(hass, "set_pin", pin="1111")
    assert fb_writes(device) == []


async def test_number_pins(hass, setup_integration, device):
    """YAML gives a number for an unquoted PIN; one with 4 digits works."""
    await action(hass, "set_pin", pin=4321)
    assert device.pin_code == "4321"
    # pin: 0042 in YAML is octal 34
    with pytest.raises(ServiceValidationError, match="quote it"):
        await action(hass, "set_pin", pin=34)


async def test_name_of_another_skelly_is_refused(hass, setup_integration, device):
    other = Mock(entry_id="other", title="Door Skelly")
    other.runtime_data.coordinator.data = {"live_name": "Door(Live)"}
    with patch.object(
        live_name_pin,
        "skelly_entries",
        return_value=[setup_integration, other],
    ):
        with pytest.raises(ServiceValidationError, match="Door Skelly already has"):
            await action(hass, "set_live_name", name="door")
        with pytest.raises(ServiceValidationError, match="Door Skelly already has"):
            await action(hass, "set_live_name", name="Door ")
        other.runtime_data.coordinator.data = {"live_name": "Door (Live)"}
        with pytest.raises(ServiceValidationError, match="Door Skelly already has"):
            await action(hass, "set_live_name", name="Door")
        # Its own name, and others, are fine
        await action(hass, "set_live_name", name="Skelly")
        await action(hass, "set_live_name", name="Doors")
    assert device.live_name == "Doors(Live)"


async def test_old_values_then_no_answer(hass, setup_integration, device, monkeypatch):
    device.pin_and_name_lag = 5
    client = setup_integration.runtime_data.adapter.client
    fail_device_params_after(client, monkeypatch, 2, TimeoutError())
    with pytest.raises(
        HomeAssistantError,
        match="still reported the live name.*then didn't answer. It may have taken",
    ):
        await action(hass, "set_pin", pin="1111")


async def test_late_change_shows_after_the_error(hass, setup_integration, device):
    """Taken only after both checks: the poll after the error shows it."""
    device.pin_and_name_lag = 2
    with pytest.raises(HomeAssistantError, match="didn't take the change"):
        await action(hass, "set_live_name", name="Bones")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert sensor(hass, setup_integration, "live_name") == "Bones(Live)"
