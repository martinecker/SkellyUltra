"""The live light scene: switching it, and live light changes while it is on.

A scene preset goes out with its colors in the light channels (see
light_scenes); the colors the live lights had in Custom are kept on the
coordinator (live_custom_colors), so that Custom brings them back, as in the
phone app and the web controller. Like there, they are kept only in memory:
after a restart while a preset is on, Custom keeps the preset's colors.
"""

from __future__ import annotations

from collections.abc import Callable, Coroutine
import logging
from typing import Any

from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .file_settings import (
    LightSettings,
    full_lighting,
    live_light_settings,
    preset_colors,
)
from .light_scenes import is_scene_preset, scene_option

_LOGGER = logging.getLogger(__name__)


def light_colors(lights: dict[int, LightSettings]) -> dict[int, LightSettings]:
    """Return only the colors (rgb and color cycle) of lights, where known."""
    return {
        channel: LightSettings(rgb=light.rgb, color_cycle=light.color_cycle)
        for channel, light in lights.items()
        if light.rgb is not None and light.color_cycle is not None
    }


def live_scene_preset(coordinator: Any) -> int | None:
    """Return the live scene preset that is on, or None (Custom, a scene the
    device didn't report, or firmware without scenes).

    A scene number newer firmware has that isn't known here counts as a
    preset: it isn't Custom.
    """
    scene = (coordinator.data or {}).get("light_scene")
    if is_scene_preset(scene) and coordinator.supports_light_scenes():
        return scene
    return None


def check_live_colors_settable(coordinator: Any) -> None:
    """Raise ServiceValidationError while a live scene preset is on.

    The preset plays its own colors, so a color or color cycle sent now
    would do nothing on the device.
    """
    scene = live_scene_preset(coordinator)
    if scene is not None:
        name = scene_option(scene) or f"Scene {scene}"
        raise ServiceValidationError(
            f"The {name} light scene plays its own colors; "
            "set Light Scene to Custom to change them"
        )


def live_light_command_in_scene(
    coordinator: Any, channel: int, **changes: Any
) -> Coroutine[Any, Any, None] | None:
    """Return the command for a live light change while a scene preset is on.

    That is one set-all-lights write (cluster 0) with the change on top of the
    current lights and the scene, so the scene stays on (whether a
    per-channel write would end it is untested). None without a preset on,
    or if the current lights aren't all known: the caller then sends its
    per-channel write.
    """
    scene = live_scene_preset(coordinator)
    if scene is None:
        return None
    profile = coordinator.profile
    current = live_light_settings(profile, (coordinator.data or {}).get("lights") or [])
    lights = full_lighting(profile, current, {channel: LightSettings(**changes)})
    if lights is None:
        _LOGGER.debug("Live lights not all known - light change goes out per channel")
        return None
    return coordinator.adapter.client.set_all_lights(lights, 0, scene)


def live_light_scene_change(
    coordinator: Any, scene: int
) -> tuple[Coroutine[Any, Any, None], Callable[[], None]]:
    """Return the command that switches the live lights to a scene, and the
    update that shows it in the coordinator's data once it was sent.

    The command sets every light channel and the scene (cluster 0). A preset
    goes out with its colors; the colors the lights had in Custom are kept
    on the coordinator (live_custom_colors), and Custom sends them again.
    Raises HomeAssistantError if the live lights aren't all known yet.
    """
    profile = coordinator.profile
    data = coordinator.data or {}
    current = live_light_settings(profile, data.get("lights") or [])
    previous = data.get("light_scene")

    custom_colors = coordinator.live_custom_colors
    if is_scene_preset(scene):
        # Keep the lights' colors unless they show a preset's already (from
        # one preset to another) and the Custom ones are kept
        if not is_scene_preset(previous) or custom_colors is None:
            custom_colors = light_colors(current) or None
        changes = preset_colors(profile, scene)
    else:
        changes = custom_colors or {}
        custom_colors = None

    lights = full_lighting(profile, current, changes)
    if lights is None:
        raise HomeAssistantError(
            "The light settings aren't known yet, so the light scene can't "
            "be set; try again once the device has reported them"
        )

    def update() -> None:
        coordinator.live_custom_colors = custom_colors
        if changes:
            coordinator.async_update_lights(
                {
                    channel: {"rgb": tuple(light.rgb), "color_cycle": light.color_cycle}
                    for channel, light in changes.items()
                    if light.rgb is not None
                }
            )
        coordinator.async_update_data_optimistic("light_scene", scene)

    return coordinator.adapter.client.set_all_lights(lights, 0, scene), update


def track_live_custom_colors(
    coordinator: Any, before: dict[str, Any] | None, after: dict[str, Any]
) -> None:
    """Keep the Custom colors when a poll finds a preset that HA didn't set.

    E.g. the phone app switched to Halloween: the lights HA knew before
    become the colors Custom brings back. A poll that finds Custom drops
    the kept colors, since the lights then show their own.
    """
    scene = after.get("light_scene")
    if not isinstance(scene, int):
        return
    if not is_scene_preset(scene):
        coordinator.live_custom_colors = None
        return
    previous = (before or {}).get("light_scene")
    # Only when HA knew the lights in Custom (not right after a start)
    if (
        coordinator.live_custom_colors is None
        and isinstance(previous, int)
        and not is_scene_preset(previous)
    ):
        colors = light_colors(
            live_light_settings(coordinator.profile, (before or {}).get("lights") or [])
        )
        coordinator.live_custom_colors = colors or None
