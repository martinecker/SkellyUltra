"""Halloween and Christmas light scenes: the Light Scene select, live light
changes while a scene is on, edit_file's light_scene and what a UI gets.

Scenes exist on firmware that has them and the set-all-lights command (F1),
here the simulated Ultra Skelly on v68; the v66 one has neither.
"""

import pytest
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.skelly_ultra.const import DOMAIN
from custom_components.skelly_ultra.skelly_ultra_pkg.constants import LightScene

from .conftest import advance, entity_id
from .device_sim import Light
from .test_websocket import ws_list

ALL_LIGHTS = b"\xaa\xf1"
PER_CHANNEL_LIGHTS = (b"\xaa\xf2", b"\xaa\xf3", b"\xaa\xf4", b"\xaa\xf6")

ORANGE, PURPLE = (0xFD, 0x94, 0x2A), (0x76, 0x37, 0xFD)
RED, GREEN = (0x96, 0x01, 0x00), (0x03, 0x64, 0x00)


def light_writes(device, *tags) -> list[bytes]:
    return [w for w in device.writes if w[:2] in tags]


def all_lights_cluster_and_scene(frame: bytes) -> tuple[int, int, int]:
    """Cluster, audio mode and scene of a set-all-lights frame."""
    payload = frame[2:]
    return int.from_bytes(payload[0:4], "big"), payload[4], payload[5]


async def call(hass, domain, service, eid, **data):
    await hass.services.async_call(
        domain, service, {ATTR_ENTITY_ID: eid, **data}, blocking=True
    )
    await hass.async_block_till_done()


async def edit_file(hass, **data):
    await hass.services.async_call(DOMAIN, "edit_file", data, blocking=True)
    await hass.async_block_till_done()


@pytest.fixture
def firmware_v66(mock_ble):
    """An Ultra Skelly on v66: no light scenes, no F1. Ask for it before
    setup_integration."""
    mock_ble.firmware_version = 66
    mock_ble.has_scenes = False
    return mock_ble


@pytest.fixture
def custom_lights(device):
    """Live lights in Custom with their own colors. Ask for it before
    setup_integration."""
    device.lights[0] = Light(
        effect_mode=3, brightness=200, rgb=(1, 2, 3), effect_speed=4
    )
    device.lights[1] = Light(brightness=100, rgb=(4, 5, 6), color_cycle=1)
    return device


def scene_select(hass, entry) -> str:
    return entity_id(hass, entry, "select", "light_scene")


async def test_scene_select_shows_the_live_scene(hass, mock_ble, config_entry):
    mock_ble.live_scene = LightScene.CHRISTMAS
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(scene_select(hass, config_entry))
    assert state.state == "Christmas"
    assert state.attributes["options"] == ["Custom", "Halloween", "Christmas"]


async def test_no_scene_select_without_light_scenes(
    hass, firmware_v66, setup_integration
):
    assert (
        er.async_get(hass).async_get_entity_id(
            "select", DOMAIN, f"{setup_integration.entry_id}_light_scene"
        )
        is None
    )


async def test_scene_select_appears_once_the_firmware_is_known(
    hass, mock_ble, config_entry
):
    """No answer to the version query at first: no scenes. A later connect
    that reads v68 adds the select."""
    mock_ble.firmware_version = None
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    unique_id = f"{config_entry.entry_id}_light_scene"
    assert registry.async_get_entity_id("select", DOMAIN, unique_id) is None

    mock_ble.firmware_version = 68
    coordinator = config_entry.runtime_data.coordinator
    await coordinator._async_read_firmware_version()
    await advance(hass, 31)
    assert registry.async_get_entity_id("select", DOMAIN, unique_id) is not None


async def test_halloween_and_back_to_custom(
    hass, custom_lights, setup_integration, device
):
    """A preset goes out in one F1 with its colors; Custom brings back the
    colors from before, as in the phone app."""
    entry = setup_integration
    device.writes.clear()

    await call(
        hass, "select", "select_option", scene_select(hass, entry), option="Halloween"
    )
    writes = light_writes(device, ALL_LIGHTS)
    assert len(writes) == 1
    assert not light_writes(device, *PER_CHANNEL_LIGHTS)
    assert all_lights_cluster_and_scene(writes[0]) == (0, 0, LightScene.HALLOWEEN)
    assert device.live_scene == LightScene.HALLOWEEN
    assert device.lights[0] == Light(
        effect_mode=3, brightness=200, rgb=ORANGE, effect_speed=4
    ), "mode, brightness and speed stay"
    assert device.lights[1].rgb == PURPLE
    assert device.lights[1].color_cycle == 0
    assert hass.states.get(scene_select(hass, entry)).state == "Halloween"
    light = hass.states.get(entity_id(hass, entry, "light", "light_0"))
    assert light.attributes["rgb_color"] == ORANGE

    # Halloween to Christmas keeps the colors from Custom
    await call(
        hass, "select", "select_option", scene_select(hass, entry), option="Christmas"
    )
    assert (device.lights[0].rgb, device.lights[1].rgb) == (RED, GREEN)

    await call(
        hass, "select", "select_option", scene_select(hass, entry), option="Custom"
    )
    assert device.live_scene == LightScene.CUSTOM
    assert device.lights[0].rgb == (1, 2, 3)
    assert (device.lights[1].rgb, device.lights[1].color_cycle) == ((4, 5, 6), 1)
    await advance(hass, 31)
    assert hass.states.get(scene_select(hass, entry)).state == "Custom"


async def test_custom_colors_kept_when_the_app_set_the_scene(
    hass, custom_lights, setup_integration, device
):
    """A poll that finds a preset set elsewhere keeps the colors HA knew."""
    entry = setup_integration
    device.live_scene = LightScene.HALLOWEEN
    device.lights[0].rgb, device.lights[1].rgb = ORANGE, PURPLE
    await advance(hass, 31)
    assert hass.states.get(scene_select(hass, entry)).state == "Halloween"

    await call(
        hass, "select", "select_option", scene_select(hass, entry), option="Custom"
    )
    assert device.lights[0].rgb == (1, 2, 3)
    assert device.lights[1].rgb == (4, 5, 6)


async def test_custom_set_elsewhere_drops_the_kept_colors(
    hass, custom_lights, setup_integration, device
):
    """Back in Custom (e.g. through the phone app) the lights show their own
    colors: those are what a later Custom brings back."""
    entry = setup_integration
    await call(
        hass, "select", "select_option", scene_select(hass, entry), option="Halloween"
    )
    device.live_scene = LightScene.CUSTOM
    device.lights[0].rgb, device.lights[1].rgb = (7, 7, 7), (8, 8, 8)
    await advance(hass, 31)
    assert entry.runtime_data.coordinator.live_custom_colors is None

    await call(
        hass, "select", "select_option", scene_select(hass, entry), option="Christmas"
    )
    await call(
        hass, "select", "select_option", scene_select(hass, entry), option="Custom"
    )
    assert (device.lights[0].rgb, device.lights[1].rgb) == ((7, 7, 7), (8, 8, 8))


async def test_preset_to_preset_with_nothing_kept(hass, mock_ble, config_entry):
    """HA started while a preset was on: the lights' colors then are the
    ones Custom brings back, also after another preset."""
    device = mock_ble
    device.live_scene = LightScene.HALLOWEEN
    device.lights[0].rgb, device.lights[1].rgb = (1, 1, 1), (2, 2, 2)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    eid = scene_select(hass, config_entry)

    await call(hass, "select", "select_option", eid, option="Christmas")
    assert (device.lights[0].rgb, device.lights[1].rgb) == (RED, GREEN)
    await call(hass, "select", "select_option", eid, option="Custom")
    assert (device.lights[0].rgb, device.lights[1].rgb) == ((1, 1, 1), (2, 2, 2))


async def test_a_scene_newer_firmware_has(hass, mock_ble, config_entry):
    """Not an option, so the select's state is unknown, with its number;
    it plays its own colors like a preset, and Custom ends it."""
    device = mock_ble
    device.live_scene = 5
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    eid = scene_select(hass, config_entry)
    state = hass.states.get(eid)
    assert state.state == "unknown"
    assert state.attributes["scene_number"] == 5

    with pytest.raises(ServiceValidationError, match="Scene 5"):
        await call(
            hass,
            "light",
            "turn_on",
            entity_id(hass, config_entry, "light", "light_0"),
            rgb_color=(9, 9, 9),
        )
    await call(hass, "select", "select_option", eid, option="Custom")
    assert device.live_scene == LightScene.CUSTOM


async def test_light_changes_in_a_preset_keep_the_scene(
    hass, setup_integration, device
):
    """Brightness, effect and speed go out as F1 with the scene."""
    entry = setup_integration
    await call(
        hass, "select", "select_option", scene_select(hass, entry), option="Halloween"
    )
    device.writes.clear()

    await call(
        hass,
        "light",
        "turn_on",
        entity_id(hass, entry, "light", "light_1"),
        brightness=50,
    )
    await call(
        hass,
        "select",
        "select_option",
        entity_id(hass, entry, "select", "effect_mode_0"),
        option="Pulse",
    )
    await call(
        hass,
        "number",
        "set_value",
        entity_id(hass, entry, "number", "effect_speed_0"),
        value=10,
    )
    await call(hass, "light", "turn_off", entity_id(hass, entry, "light", "light_0"))

    writes = light_writes(device, ALL_LIGHTS)
    assert len(writes) == 4
    assert not light_writes(device, *PER_CHANNEL_LIGHTS)
    assert {all_lights_cluster_and_scene(w) for w in writes} == {
        (0, 0, LightScene.HALLOWEEN)
    }
    assert device.live_scene == LightScene.HALLOWEEN
    assert device.lights[1].brightness == 50
    assert device.lights[0].effect_mode == 3
    assert device.lights[0].effect_speed == 0
    assert device.lights[0].brightness == 0
    assert (device.lights[0].rgb, device.lights[1].rgb) == (ORANGE, PURPLE)


async def test_colors_refused_in_a_preset(hass, setup_integration, device):
    entry = setup_integration
    await call(
        hass, "select", "select_option", scene_select(hass, entry), option="Christmas"
    )
    device.writes.clear()

    with pytest.raises(ServiceValidationError, match="Christmas"):
        await call(
            hass,
            "light",
            "turn_on",
            entity_id(hass, entry, "light", "light_0"),
            rgb_color=(9, 9, 9),
        )
    with pytest.raises(ServiceValidationError, match="Custom"):
        await call(
            hass, "switch", "turn_on", entity_id(hass, entry, "switch", "color_cycle_0")
        )
    assert device.writes == []


async def test_light_changes_in_custom_go_per_channel(hass, setup_integration, device):
    entry = setup_integration
    device.writes.clear()
    await call(
        hass,
        "light",
        "turn_on",
        entity_id(hass, entry, "light", "light_0"),
        rgb_color=(7, 8, 9),
        brightness=60,
    )
    assert not light_writes(device, ALL_LIGHTS)
    assert device.lights[0].rgb == (7, 8, 9)
    assert device.live_scene == LightScene.CUSTOM


async def test_failed_scene_changes_nothing(
    hass, custom_lights, setup_integration, device
):
    entry = setup_integration
    # The link is gone but HA hasn't noticed yet, and reconnecting fails
    device.reachable = False
    device.drop_connection(notify=False)
    with pytest.raises(HomeAssistantError, match="^Couldn't set the light scene"):
        await call(
            hass,
            "select",
            "select_option",
            scene_select(hass, entry),
            option="Halloween",
        )
    assert hass.states.get(scene_select(hass, entry)).state == "Custom"
    coordinator = entry.runtime_data.coordinator
    assert coordinator.live_custom_colors is None


async def test_edit_file_light_scene(hass, setup_integration, device):
    """A preset goes out in one F1 with its colors, whatever colors were
    asked for; the scene name is taken in any case, or as a number."""
    f = device.file("hello.mp3")
    f.lights[0] = Light(effect_mode=2, brightness=80, rgb=(1, 1, 1), effect_speed=5)
    device.writes.clear()

    await edit_file(
        hass,
        filename="hello.mp3",
        light_scene="halloween",
        lights=[{"channel": 0, "rgb": [9, 9, 9], "brightness": 90}],
    )
    writes = light_writes(device, ALL_LIGHTS)
    assert len(writes) == 1
    assert not light_writes(device, *PER_CHANNEL_LIGHTS)
    assert all_lights_cluster_and_scene(writes[0]) == (
        f.cluster,
        1,
        LightScene.HALLOWEEN,
    )
    assert f.scene == LightScene.HALLOWEEN
    assert f.lights[0] == Light(
        effect_mode=2, brightness=90, rgb=ORANGE, effect_speed=5
    )
    assert f.lights[1].rgb == PURPLE

    # Only the scene: still one F1, with the lights as they are
    device.writes.clear()
    await edit_file(hass, filename="hello.mp3", light_scene=0)
    assert len(light_writes(device, ALL_LIGHTS)) == 1
    assert f.scene == LightScene.CUSTOM
    assert f.lights[0].rgb == ORANGE

    # The scene it already has: nothing to send
    device.writes.clear()
    await edit_file(hass, filename="hello.mp3", light_scene="Custom")
    assert not light_writes(device, ALL_LIGHTS, *PER_CHANNEL_LIGHTS)


@pytest.mark.parametrize("scene", ["Easter", 3, -1, True, 1.5])
async def test_edit_file_unknown_light_scene(hass, setup_integration, device, scene):
    device.writes.clear()
    with pytest.raises(ServiceValidationError, match="light scene"):
        await edit_file(hass, filename="hello.mp3", light_scene=scene)
    assert not light_writes(device, ALL_LIGHTS, *PER_CHANNEL_LIGHTS)


async def test_edit_file_light_scene_needs_scene_firmware(
    hass, firmware_v66, setup_integration, device
):
    device.writes.clear()
    with pytest.raises(ServiceValidationError, match="no light scenes"):
        await edit_file(hass, filename="hello.mp3", light_scene="Christmas")
    assert device.writes == [], "checked before reading the file list"
    assert not light_writes(device, ALL_LIGHTS, *PER_CHANNEL_LIGHTS)


async def test_files_payload_has_the_scenes(
    hass, setup_integration, device, hass_ws_client
):
    device.file("laugh.mp3").scene = LightScene.CHRISTMAS
    client = await hass_ws_client(hass)
    result = await ws_list(client, refresh=True)

    scenes = {f["name"]: f["light_scene"] for f in result["files"]}
    assert scenes == {"hello.mp3": 0, "laugh.mp3": 2, "scream.mp3": 0}
    assert [s["label"] for s in result["device_profile"]["light_scenes"]] == [
        "Custom",
        "Halloween",
        "Christmas",
    ]
    assert result["live_controls"]["light_scene_entity"] == scene_select(
        hass, setup_integration
    )


async def test_files_payload_without_scenes(
    hass, firmware_v66, setup_integration, hass_ws_client
):
    client = await hass_ws_client(hass)
    result = await ws_list(client, refresh=True)

    assert {f["light_scene"] for f in result["files"]} == {None}
    assert result["device_profile"]["light_scenes"] == []
    assert result["live_controls"]["light_scene_entity"] is None
