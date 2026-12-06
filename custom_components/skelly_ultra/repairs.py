"""Repairs: fix flows for this integration's issues."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import data_entry_flow
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN
from .file_order import async_shorten_play_order
from .play_order_issue import ISSUE_PREFIX, issue_id


class PlayOrderTooLongFlow(RepairsFlow):
    """Shorten a play order that was written longer than the device holds."""

    def __init__(self, entry_id: str) -> None:
        """Initialize the flow for the entry whose order is too long."""
        self._entry_id = entry_id

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> data_entry_flow.FlowResult:
        """Show the confirm step."""
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> data_entry_flow.FlowResult:
        """Shorten the order once confirmed."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await async_shorten_play_order(self.hass, self._entry_id)
            except HomeAssistantError:
                errors["base"] = "shorten_failed"
            else:
                return self.async_create_entry(data={})
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({}),
            errors=errors,
            description_placeholders=self.data_placeholders(),
        )

    def data_placeholders(self) -> dict[str, str]:
        """Return the issue's placeholders for the form text."""
        issue = ir.async_get(self.hass).async_get_issue(
            DOMAIN, issue_id(self._entry_id)
        )
        if issue is None or issue.translation_placeholders is None:
            return {}
        return dict(issue.translation_placeholders)


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    """Create the fix flow for an issue of this integration."""
    if issue_id.startswith(ISSUE_PREFIX) and data and "entry_id" in data:
        return PlayOrderTooLongFlow(str(data["entry_id"]))
    raise ValueError(f"Unknown issue {issue_id}")
