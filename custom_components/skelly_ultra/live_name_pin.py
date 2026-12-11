"""Setting a Skelly's live mode name and PIN (FB).

The device's classic Bluetooth speaker, which live mode streams to, shows
up as "<name>(Live)" and pairs with a 4-digit PIN. One command (FB) sets
both, so the action that changes one sends the other back as the device
reported it (BBE0), and reads BBE0 again to check that the device took it.
This is not the name the device advertises over BLE, which stays as it is.
"""

from __future__ import annotations

import asyncio
import logging

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from .data import skelly_data, skelly_entries
from .skelly_ultra_pkg import commands
from .skelly_ultra_pkg.client import ConnectionLostError
from .skelly_ultra_pkg.constants import LIVE_NAME_SUFFIX

_LOGGER = logging.getLogger(__name__)

# How long to wait for other work with the device (a poll, a file list read,
# an upload) to end before sending
LOCK_WAIT = 10.0
# How long the device may take to answer a BBE0 query
PARAMS_TIMEOUT = 5.0
# Pauses before each check that the device took the new name and PIN
CHECK_DELAYS = (0.5, 1.5)

_MAY_HAVE_TAKEN = ". It may have taken the change anyway."


def _check_pin(pin: str) -> None:
    if error := commands.pin_error(pin):
        if pin.isdigit() and len(pin) < 4:
            # YAML reads 0042 as a number (34, octal), so the zeros are gone
            error += ' (in YAML, quote it to keep leading zeros: "0042")'
        raise ServiceValidationError(error)


def _check_name_unique(hass: HomeAssistant, entry_id: str, full_name: str) -> None:
    """Refuse a live name another set-up Skelly has.

    Live mode pairs by live name, so two Skellys with one name could take
    each other's speaker.
    """
    for entry in skelly_entries(hass):
        if entry.entry_id == entry_id:
            continue
        data = entry.runtime_data.coordinator.data or {}
        other = data.get("live_name")
        if other and (
            commands.live_name_base(other).casefold()
            == commands.live_name_base(full_name).casefold()
        ):
            raise ServiceValidationError(
                f"{entry.title} already has the live name {other!r}. Live mode "
                "pairs by live name, so each Skelly needs its own."
            )


async def async_set_live_name_and_pin(
    hass: HomeAssistant,
    entry_id: str,
    *,
    name: str | None = None,
    pin: str | None = None,
) -> None:
    """Set the live name, the PIN, or both, of the entry's device.

    What isn't given is sent back as the device reports it. The name may
    come with or without the "(Live)" suffix; the device always gets it
    with. Raises ServiceValidationError for a name or PIN the device can't
    take, or a name another Skelly has, and HomeAssistantError if the device
    is busy or not connected, or didn't take the change.
    """
    if name is not None:
        if error := commands.live_name_error(name):
            raise ServiceValidationError(error)
        _check_name_unique(
            hass, entry_id, commands.live_name_base(name) + LIVE_NAME_SUFFIX
        )
    if pin is not None:
        _check_pin(pin)

    data = skelly_data(hass, entry_id)
    adapter, coordinator = data.adapter, data.coordinator
    try:
        async with asyncio.timeout(LOCK_WAIT):
            await coordinator.action_lock.acquire()
    except TimeoutError:
        raise HomeAssistantError(
            "The device is busy (sending or reading files). Try again in a moment."
        ) from None
    sent = False
    taken = None
    try:
        if not adapter.client.is_connected:
            raise HomeAssistantError("The device is not connected")
        try:
            params = await adapter.client.get_device_params(timeout=PARAMS_TIMEOUT)
            if name is None and commands.live_name_error(params.name):
                raise HomeAssistantError(
                    f"The device reported a live name that can't be sent back "
                    f"({params.name!r}). Set it first with skelly_ultra.set_live_name."
                )
            if pin is None and commands.pin_error(params.pin_code):
                raise HomeAssistantError(
                    f"The device reported a PIN that can't be sent back "
                    f"({params.pin_code!r}). Set it first with skelly_ultra.set_pin."
                )
            # A name sent back gets the suffix in the app's form too
            # ("Bones (Live)" becomes "Bones(Live)"), as from the phone app
            new_name = (
                commands.live_name_base(params.name if name is None else name)
                + LIVE_NAME_SUFFIX
            )
            new_pin = params.pin_code if pin is None else pin
            if params.name == new_name and params.pin_code == new_pin:
                _LOGGER.debug(
                    "Live name and PIN of entry %s are already as asked", entry_id
                )
                return
            _LOGGER.info(
                "Setting the live name of entry %s to %r and its PIN to %s",
                entry_id,
                new_name,
                new_pin,
            )
            await adapter.client.set_pin_and_name(
                new_pin, new_name, params.wifi_password
            )
            sent = True
            answered = last_timed_out = False
            for delay in CHECK_DELAYS:
                await asyncio.sleep(delay)
                try:
                    params = await adapter.client.get_device_params(
                        timeout=PARAMS_TIMEOUT
                    )
                except ConnectionLostError:
                    raise
                except TimeoutError:
                    last_timed_out = True
                    continue
                answered = True
                last_timed_out = False
                if params.name == new_name and params.pin_code == new_pin:
                    taken = params
                    return
            if not answered:
                raise TimeoutError
        except HomeAssistantError:
            raise
        except ConnectionLostError:
            raise HomeAssistantError(
                "Lost the connection to the device" + (_MAY_HAVE_TAKEN if sent else "")
            ) from None
        except TimeoutError:
            raise HomeAssistantError(
                "The device didn't answer" + (_MAY_HAVE_TAKEN if sent else "")
            ) from None
        except Exception as err:
            _LOGGER.exception("Failed to set the live name and PIN")
            raise HomeAssistantError(
                f"Unexpected error: {err!r}" + (_MAY_HAVE_TAKEN if sent else "")
            ) from err
        if last_timed_out:
            raise HomeAssistantError(
                f"The device still reported the live name {params.name!r} and "
                f"the PIN {params.pin_code}, then didn't answer{_MAY_HAVE_TAKEN}"
            )
        raise HomeAssistantError(
            f"The device didn't take the change: it reports the live name "
            f"{params.name!r} and the PIN {params.pin_code}"
        )
    finally:
        coordinator.action_lock.release()
        if taken is not None:
            # The Live Name and PIN Code sensors, also while a file plays
            # (when polls are skipped)
            coordinator.async_merge_data(
                {"live_name": taken.name, "pin_code": taken.pin_code}
            )
        elif sent and (entry := hass.config_entries.async_get_entry(entry_id)):
            # In the background (ended by an unload), so the error doesn't
            # wait for a poll of a device that may not answer
            entry.async_create_background_task(
                hass,
                coordinator.async_request_refresh(force_immediate=True),
                f"skelly_ultra live name refresh {entry_id}",
            )
