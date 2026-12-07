"""Repairs issue for a Skelly in show mode.

In show (demo) mode the device plays its demo and doesn't take uploads
(PROTOCOL.md, section 16). A format turns show mode on. Only the device's own
mode button turns it off, so the issue just says how; it goes away once a
poll reads normal mode again.
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN

ISSUE_PREFIX = "show_mode_"


def issue_id(entry_id: str) -> str:
    """Return the issue id of the entry's show mode."""
    return f"{ISSUE_PREFIX}{entry_id}"


@callback
def async_update_show_mode_issue(
    hass: HomeAssistant, entry_id: str, device_name: str, show_mode: bool
) -> None:
    """Raise the issue while the device reports show mode, else clear it."""
    if not show_mode:
        ir.async_delete_issue(hass, DOMAIN, issue_id(entry_id))
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id(entry_id),
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="show_mode",
        translation_placeholders={"name": device_name},
    )


@callback
def async_remove_show_mode_issue(hass: HomeAssistant, entry_id: str) -> None:
    """Remove the entry's issue; call when the entry is removed."""
    ir.async_delete_issue(hass, DOMAIN, issue_id(entry_id))
