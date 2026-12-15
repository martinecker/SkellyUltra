"""Commands that keep a device setting before HA has read that setting.

Home Assistant doesn't wait for the Skelly's first poll: the entities can be
used while it still runs. A command that keeps a setting as it is (the color
when color cycling is switched, color cycling when the color is set, the
other body parts when one is switched) must not fill in a default then,
since that would overwrite the device's setting. It raises instead and
sends nothing.
"""

import asyncio

import pytest
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.skelly_ultra.const import DOMAIN

from .conftest import advance, entity_id
from .device_sim import Light


async def _wait_until(condition) -> None:
    """Wait (real time) until condition() is true.

    Not conftest.wait_for: async_block_till_done would wait for the setup,
    which the held query keeps running.
    """
    for _ in range(300):
        if condition():
            return
        await asyncio.sleep(0.01)
    raise AssertionError("condition not met in time")


async def _start_before_first_poll(hass, config_entry, device) -> asyncio.Task:
    """Set the entry up, with the device's answer to the first poll held.

    Returns the setup task: setting up the internal files player waits for
    the poll, while the other entities are already there.
    """
    device.hold_live_mode_queries = True
    device.action = 0x05  # head and torso
    device.lights[0] = Light(rgb=(9, 8, 7), color_cycle=1, brightness=200)
    setup = hass.async_create_task(
        hass.config_entries.async_setup(config_entry.entry_id)
    )
    registry = er.async_get(hass)

    def added(platform: str, suffix: str) -> bool:
        eid = registry.async_get_entity_id(
            platform, DOMAIN, f"{config_entry.entry_id}_{suffix}"
        )
        return eid is not None and hass.states.get(eid) is not None

    await _wait_until(
        lambda: (
            device._held_frames
            and added("light", "light_0")
            and added("switch", "movement_all")
        )
    )
    assert config_entry.runtime_data.coordinator.data is None
    return setup


async def _call(hass, domain, service, eid, **data) -> None:
    await hass.services.async_call(
        domain, service, {ATTR_ENTITY_ID: eid, **data}, blocking=True
    )


def _device_lights(device) -> list[bytes]:
    return [light.to_bytes() for light in device.lights]


@pytest.mark.parametrize(
    ("domain", "service", "suffix", "data", "what"),
    [
        ("switch", "turn_on", "color_cycle_0", {}, "light color"),
        ("switch", "turn_off", "color_cycle_0", {}, "light color"),
        (
            "light",
            "turn_on",
            "light_0",
            {"rgb_color": (1, 2, 3)},
            "color cycle setting",
        ),
    ],
)
async def test_unknown_light_setting_is_not_overwritten(
    hass, config_entry, mock_ble, domain, service, suffix, data, what
):
    device = mock_ble
    setup = await _start_before_first_poll(hass, config_entry, device)
    lights_before = _device_lights(device)

    try:
        with pytest.raises(HomeAssistantError, match=f"{what} hasn't been read"):
            await _call(
                hass,
                domain,
                service,
                entity_id(hass, config_entry, domain, suffix),
                **data,
            )
        assert _device_lights(device) == lights_before
    finally:
        device.release_live_mode_queries()
    assert await setup


async def test_movement_switch_waits_for_the_first_poll(hass, config_entry, mock_ble):
    """A switch used during the first poll waits for it (the action lock),
    then keeps the other parts as the poll read them."""
    device = mock_ble
    setup = await _start_before_first_poll(hass, config_entry, device)
    head = entity_id(hass, config_entry, "switch", "movement_head")
    call = hass.async_create_task(_call(hass, "switch", "turn_off", head))
    await asyncio.sleep(0.05)
    assert device.action == 0x05, "nothing sent before the poll read the device"

    device.release_live_mode_queries()
    await call
    assert device.action == 0x04, "torso kept"
    assert await setup


async def test_movement_switch_after_a_failed_first_poll(hass, config_entry, mock_ble):
    """If the poll it waited for failed, a part's switch raises and sends
    nothing, while "All" (which doesn't depend on the parts) still works."""
    device = mock_ble
    setup = await _start_before_first_poll(hass, config_entry, device)
    arm = entity_id(hass, config_entry, "switch", "movement_arm")
    everything = entity_id(hass, config_entry, "switch", "movement_all")
    arm_call = hass.async_create_task(_call(hass, "switch", "turn_on", arm))
    all_call = hass.async_create_task(_call(hass, "switch", "turn_on", everything))
    await asyncio.sleep(0.05)

    await advance(hass, 31)  # the held poll times out; still connected
    assert device.is_connected
    with pytest.raises(HomeAssistantError, match="movement setting hasn't been read"):
        await arm_call
    await all_call
    assert device.action == 255

    device.release_live_mode_queries()
    assert await setup
