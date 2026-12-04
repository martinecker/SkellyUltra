"""Halloween and Christmas light scenes: their names and colors.

A scene preset (Halloween, Christmas) plays its own colors: the device
ignores the light channels' colors and color cycle then, while mode,
brightness and speed still apply. Custom (scene 0) shows each channel's own
settings. Only the set-all-lights command (F1) sets a scene, so the scene is
always sent together with every light channel.

Like the phone app (and the web controller), a preset is sent with its
colors in the light channels: channel 0 the scene's first color, the others
its second, no color cycle (see live_light_scene for the live lights).
"""

from __future__ import annotations

from typing import Any

from homeassistant.exceptions import ServiceValidationError

from .skelly_ultra_pkg.constants import LightScene

RGB = tuple[int, int, int]

# The colors of each scene preset: channel 0, then every other channel
LIGHT_SCENE_COLORS: dict[int, tuple[RGB, RGB]] = {
    LightScene.HALLOWEEN: ((0xFD, 0x94, 0x2A), (0x76, 0x37, 0xFD)),  # orange, purple
    LightScene.CHRISTMAS: ((0x96, 0x01, 0x00), (0x03, 0x64, 0x00)),  # red, green
}

# The scene names, in scene number order (Custom is 0)
LIGHT_SCENE_OPTIONS: list[str] = [scene.name.capitalize() for scene in LightScene]


def is_scene_preset(scene: Any) -> bool:
    """Return whether scene is a preset (not Custom) that plays its own colors.

    A scene number this integration doesn't know (newer firmware) counts as
    a preset too: it isn't Custom.
    """
    return isinstance(scene, int) and scene != LightScene.CUSTOM


def scene_light_rgb(scene: int, channel: int) -> RGB | None:
    """Return the color a light channel has in a scene preset, or None.

    None for Custom and for a scene without known colors.
    """
    colors = LIGHT_SCENE_COLORS.get(scene)
    if colors is None:
        return None
    return colors[0] if channel == 0 else colors[1]


def scene_option(scene: Any) -> str | None:
    """Return the scene's name (as LIGHT_SCENE_OPTIONS has it), or None."""
    if isinstance(scene, int) and 0 <= scene < len(LIGHT_SCENE_OPTIONS):
        return LIGHT_SCENE_OPTIONS[scene]
    return None


def scene_number(value: Any) -> int:
    """Return the scene number for a scene name (any case) or number.

    Raises ServiceValidationError for anything else.
    """
    if isinstance(value, str):
        text = value.strip()
        lowered = [name.lower() for name in LIGHT_SCENE_OPTIONS]
        if text.lower() in lowered:
            return lowered.index(text.lower())
        if text.isdigit():
            value = int(text)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value < len(LIGHT_SCENE_OPTIONS)
    ):
        return value
    raise ServiceValidationError(
        f"Unknown light scene {value!r}; use one of "
        f"{', '.join(LIGHT_SCENE_OPTIONS)} or 0-{len(LIGHT_SCENE_OPTIONS) - 1}"
    )


def scene_colors(profile: dict, scene: int) -> dict[int, RGB]:
    """Return a preset's color for each of the profile's light channels.

    Empty for Custom and for a scene without known colors.
    """
    colors: dict[int, RGB] = {}
    for light_def in profile.get("lights", []):
        channel = light_def["channel"]
        rgb = scene_light_rgb(scene, channel)
        if rgb is not None:
            colors[channel] = rgb
    return colors
