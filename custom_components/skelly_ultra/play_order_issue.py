"""Repairs issue for a play order longer than the device can hold.

A play order of more than MAX_PLAY_ORDER_LENGTH files is written over the
device's live settings (PROTOCOL.md, section 11). This integration never writes
one, but an older version, or another tool, may have. The issue's fix shortens
the order and sends the live settings again (repairs.py). It stays, also across
restarts, until the live settings were sent again, even once the order fits.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN
from .skelly_ultra_pkg.constants import MAX_PLAY_ORDER_LENGTH

ISSUE_PREFIX = "play_order_too_long_"


def issue_id(entry_id: str) -> str:
    """Return the issue id of the entry's too-long play order."""
    return f"{ISSUE_PREFIX}{entry_id}"


@callback
def async_update_play_order_issue(
    hass: HomeAssistant,
    entry_id: str,
    device_name: str,
    overflow: int,
    length: int,
) -> None:
    """Raise, update or clear the issue.

    overflow is the longest too-long order seen since the live settings were
    last sent again (0: none, the issue is cleared); length is the order's
    length now.
    """
    if not overflow:
        ir.async_delete_issue(hass, DOMAIN, issue_id(entry_id))
        return
    too_long = length > MAX_PLAY_ORDER_LENGTH
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id(entry_id),
        is_fixable=True,
        # Kept across restarts: once the order fits, nothing on the device
        # shows that the live settings still need sending
        is_persistent=True,
        severity=ir.IssueSeverity.ERROR,
        translation_key=(
            "play_order_too_long" if too_long else "live_settings_not_restored"
        ),
        translation_placeholders={
            "name": device_name,
            "length": str(length if too_long else overflow),
            "max": str(MAX_PLAY_ORDER_LENGTH),
        },
        data={"entry_id": entry_id, "overflow": overflow},
    )


@callback
def async_play_order_overflow(hass: HomeAssistant, entry_id: str) -> int:
    """Return the overflow the entry's issue holds from before a restart, or 0."""
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id(entry_id))
    if issue is None or not issue.data:
        return 0
    overflow = issue.data.get("overflow")
    return overflow if isinstance(overflow, int) and overflow > 0 else 0


@callback
def async_remove_play_order_issue(hass: HomeAssistant, entry_id: str) -> None:
    """Remove the entry's issue; call when the entry is removed."""
    ir.async_delete_issue(hass, DOMAIN, issue_id(entry_id))
