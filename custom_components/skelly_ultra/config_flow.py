"""Config flow for Skelly Ultra integration."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol
from bleak import BleakScanner

from homeassistant import config_entries
from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS, CONF_NAME
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import (
    ALL_BLE_NAME_FILTERS,
    CONF_DEVICE_TYPE,
    CONF_HA_CONTROLS_SETTINGS,
    CONF_SERVER_URL,
    CONF_SHOW_PANEL,
    CONF_USE_BLE_PROXY,
    DEFAULT_HA_CONTROLS_SETTINGS,
    DEFAULT_SERVER_URL,
    DEFAULT_SHOW_PANEL,
    DEVICE_PROFILES,
    DEVICE_TYPE_SKELLY,
    DOMAIN,
)
from .helpers import build_device_identifier, device_type_from_ble_name

_LOGGER = logging.getLogger(__name__)

SHOW_ALL_TOKEN = "__show_all__"


class SkellyFlowHandler(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Skelly Ultra with discovery option."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize flow state."""
        self._discovered: dict[str, str] = {}
        self._server_url: str = DEFAULT_SERVER_URL
        self._use_ble_proxy: bool = False
        self._user_input: dict[str, Any] | None = None
        self._device_type: str = DEVICE_TYPE_SKELLY
        self._default_name: str = DEVICE_PROFILES[DEVICE_TYPE_SKELLY]["default_name"]

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> SkellyOptionsFlow:
        """Return the options flow."""
        return SkellyOptionsFlow()

    async def _validate_rest_server(self, server_url: str) -> dict[str, str] | None:
        """Validate the REST server is accessible.

        Returns None if valid, or a dict with error key if invalid.
        """
        try:
            session = async_get_clientsession(self.hass)
            async with session.get(
                f"{server_url}/health", timeout=aiohttp.ClientTimeout(total=5.0)
            ) as resp:
                if resp.status == 200:
                    return None
                _LOGGER.warning("REST server returned status %d", resp.status)
                return {"base": "rest_server_error"}
        except (aiohttp.ClientConnectionError, TimeoutError):
            _LOGGER.warning("Cannot connect to REST server at %s", server_url)
            return {"base": "rest_server_unreachable"}
        except Exception:
            _LOGGER.exception("Error validating REST server")
            return {"base": "rest_server_error"}

    async def _async_create_device_entry(self, address: str, device_name: str):
        """Create the entry for a Skelly, unless one already manages it.

        The unique ID is the Skelly's BLE address, whether it is reached
        directly or through a REST server: one Skelly takes one BLE link, so
        two entries for it would fight over it.
        """
        await self.async_set_unique_id(address.upper())
        self._abort_if_unique_id_configured()
        title = build_device_identifier(
            device_name, address, self._server_url if self._use_ble_proxy else None
        )
        return self.async_create_entry(
            title=title,
            data={
                CONF_ADDRESS: address,
                CONF_NAME: device_name,
                CONF_SERVER_URL: self._server_url,
                CONF_USE_BLE_PROXY: self._use_ble_proxy,
                CONF_DEVICE_TYPE: self._device_type,
            },
        )

    def _not_configured(self, address: str) -> bool:
        """Return True if no entry manages the Skelly at this address yet."""
        return address.upper() not in self._async_current_ids()

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Entry point — go straight to the connection form."""
        return await self.async_step_connection()

    async def async_step_connection(self, user_input: dict[str, Any] | None = None):
        """BLE connection details: device type, proxy mode, address/scan, server URL."""
        use_proxy = user_input.get(CONF_USE_BLE_PROXY, False) if user_input else False
        device_type_options = {
            key: profile["display_name"] for key, profile in DEVICE_PROFILES.items()
        }
        current_type = (
            user_input.get(CONF_DEVICE_TYPE, self._device_type)
            if user_input
            else self._device_type
        )
        default_name = DEVICE_PROFILES[current_type]["default_name"]

        schema = vol.Schema(
            {
                vol.Required(CONF_DEVICE_TYPE, default=current_type): vol.In(
                    device_type_options
                ),
                vol.Required(CONF_USE_BLE_PROXY, default=use_proxy): bool,
                vol.Required("mode", default="scan"): vol.In(["manual", "scan"]),
                vol.Optional(CONF_ADDRESS, default=""): str,
                vol.Optional(CONF_NAME, default=default_name): str,
                vol.Required(CONF_SERVER_URL, default=DEFAULT_SERVER_URL): str,
            }
        )

        # In direct mode (not proxy), require that the user has a bluetooth config entry
        if not use_proxy:
            bt_entries = self.hass.config_entries.async_entries("bluetooth")
            if not bt_entries:
                return self.async_show_form(
                    step_id="connection",
                    data_schema=schema,
                    errors={"base": "bluetooth_integration_required"},
                )

        if user_input is None:
            return self.async_show_form(step_id="connection", data_schema=schema)

        # Validate the REST server is accessible (required for proxy mode, optional for direct mode)
        self._device_type = user_input.get(CONF_DEVICE_TYPE, DEVICE_TYPE_SKELLY)
        self._default_name = DEVICE_PROFILES[self._device_type]["default_name"]
        use_ble_proxy = user_input.get(CONF_USE_BLE_PROXY, False)
        server_url = user_input.get(CONF_SERVER_URL, DEFAULT_SERVER_URL).rstrip("/")
        server_errors = await self._validate_rest_server(server_url)

        self._user_input = user_input
        self._server_url = server_url
        self._use_ble_proxy = use_ble_proxy

        if server_errors:
            if use_ble_proxy:
                # Proxy mode requires server - show error and don't proceed
                return self.async_show_form(
                    step_id="connection",
                    data_schema=schema,
                    errors=server_errors,
                )
            # Direct mode - show warning modal
            return await self.async_step_server_warning()

        mode = user_input.get("mode", "manual")
        if mode == "scan":
            return await self.async_step_scan()

        address = user_input.get(CONF_ADDRESS, "")
        if not address:
            return self.async_show_form(
                step_id="connection",
                data_schema=schema,
                errors={"base": "address_required"},
            )

        device_name = user_input.get(CONF_NAME) or default_name
        return await self._async_create_device_entry(address, device_name)

    async def async_step_server_warning(self, user_input: dict[str, Any] | None = None):
        """Show warning about REST server not being available.

        Live mode features require the REST server to be running, but the
        integration can still function without it for basic device control.
        """
        if user_input is not None:
            if self._user_input is None:
                return self.async_abort(reason="unknown")

            mode = self._user_input.get("mode", "manual")
            if mode == "scan":
                return await self.async_step_scan()

            address = self._user_input.get(CONF_ADDRESS, "")
            device_name = self._user_input.get(CONF_NAME) or self._default_name
            return await self._async_create_device_entry(address, device_name)

        # Show warning form with link to documentation
        # Note: Empty schemas don't display descriptions in Home Assistant,
        # so we add a confirmation checkbox to make the description visible
        return self.async_show_form(
            step_id="server_warning",
            data_schema=vol.Schema(
                {
                    vol.Required("acknowledged", default=True): bool,
                }
            ),
            description_placeholders={
                "docs_url": "https://github.com/martinecker/SkellyUltra/blob/main/custom_components/skelly_ultra/skelly_ultra_srv/README.md"
            },
        )

    async def _scan_via_rest_server(
        self, name_filter: str | None = None
    ) -> list[dict[str, Any]]:
        """Scan for BLE devices via REST server.

        Returns list of devices with 'name' and 'address' keys.
        """
        try:
            params = {"timeout": "10.0"}
            if name_filter:
                params["name_filter"] = name_filter

            session = async_get_clientsession(self.hass)
            async with session.get(
                f"{self._server_url}/ble/scan_devices",
                params=params,
                timeout=aiohttp.ClientTimeout(total=15.0),
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if data.get("success"):
                        return data.get("devices", [])
                    _LOGGER.warning("REST server scan failed: %s", data.get("error"))
                    return []
                _LOGGER.warning("REST server scan returned status %d", resp.status)
                return []
        except Exception:
            _LOGGER.exception("Error scanning via REST server")
            return []

    async def async_step_scan(self, user_input: dict[str, Any] | None = None):
        """Scan for nearby BLE devices and present a selection list."""
        _LOGGER.debug("async_step_scan called, user_input=%s", user_input)

        # In direct BLE mode, require bluetooth integration
        # In proxy mode, we'll scan via the REST server instead
        if not self._use_ble_proxy:
            bt_entries = self.hass.config_entries.async_entries("bluetooth")
            if not bt_entries:
                return self.async_abort(reason="bluetooth_integration_required")

        if user_input is not None and "action" in user_input:
            action = user_input.get("action")
            if action == "retry":
                return await self.async_step_scan()
            if action == "show_all":
                # Perform an unfiltered scan and present all devices
                choices: dict[str, str] = {}

                if self._use_ble_proxy:
                    # Scan via REST server without filter
                    _LOGGER.debug("Scanning via REST server (proxy mode, show_all)")
                    rest_devices = await self._scan_via_rest_server(name_filter=None)
                    _LOGGER.debug(
                        "REST server returned %d devices (show_all)", len(rest_devices)
                    )

                    for d in rest_devices:
                        addr = d.get("address")
                        if not addr or not self._not_configured(addr):
                            continue
                        name = d.get("name", "Unknown")
                        display = (
                            f"{name} ({addr})" if name and name != "Unknown" else addr
                        )
                        choices[addr] = display
                else:
                    # Local BLE scan without filter
                    devices = []
                    try:
                        scanner = bluetooth.async_get_scanner(self.hass)
                        devices = await scanner.discover(timeout=5.0)
                    except (TimeoutError, OSError):
                        devices = []
                    _LOGGER.debug(
                        "HA scanner returned %d devices (show_all)", len(devices)
                    )

                    # If HA's shared scanner returned nothing, fall back to calling
                    # Bleak directly. This helps when the shared scanner isn't
                    # reporting devices even though BLE hardware can see them.
                    if not devices:
                        try:
                            _LOGGER.debug(
                                "HA scanner returned no devices; falling back to BleakScanner.discover()"
                            )
                            devices = await BleakScanner.discover(timeout=5.0)
                        except (TimeoutError, OSError):
                            devices = []

                    for d in devices:
                        addr = getattr(d, "address", None)
                        if not addr or not self._not_configured(addr):
                            continue
                        name = getattr(d, "name", None)
                        display = f"{name} ({addr})" if name else addr
                        choices[addr] = display

                self._discovered = choices
                _LOGGER.debug("show_all choices populated: %s", choices)
                if not choices:
                    return self.async_show_form(
                        step_id="scan",
                        data_schema=vol.Schema(
                            {
                                vol.Required("action", default="retry"): vol.In(
                                    ["retry", "show_all", "manual"]
                                )
                            }
                        ),
                        errors={"base": "no_devices_found"},
                    )

                schema = vol.Schema({vol.Required(CONF_ADDRESS): vol.In(choices)})
                return self.async_show_form(step_id="scan", data_schema=schema)

            if action == "manual":
                # jump back to the manual entry form
                return await self.async_step_connection()

        if user_input is None:
            # Perform BLE scan - either via REST server (proxy mode) or locally (direct mode)
            choices: dict[str, str] = {}

            if self._use_ble_proxy:
                # Fetch all devices from REST server and filter client-side,
                # since a single name_filter can't cover multiple device types.
                _LOGGER.debug("Scanning via REST server (proxy mode)")
                rest_devices = await self._scan_via_rest_server(name_filter=None)
                _LOGGER.debug(
                    "REST server returned %d devices (filtered)", len(rest_devices)
                )
                for d in rest_devices:
                    addr = d.get("address")
                    name = d.get("name", "") or ""
                    name_lower = name.lower()
                    if not any(f in name_lower for f in ALL_BLE_NAME_FILTERS):
                        continue
                    if addr and self._not_configured(addr):
                        display = f"{name} ({addr})"
                        choices[addr] = display
            else:
                # Local BLE scan with filtering
                devices = []
                try:
                    scanner = bluetooth.async_get_scanner(self.hass)
                    devices = await scanner.discover(timeout=5.0)
                except (TimeoutError, OSError):
                    devices = []

                _LOGGER.debug("Scanner discovered %d devices (initial)", len(devices))

                # If HA's shared scanner returned nothing, fall back to Bleak
                if not devices:
                    try:
                        _LOGGER.debug(
                            "HA scanner returned no devices during filtered scan; falling back to BleakScanner.discover()"
                        )
                        devices = await BleakScanner.discover(timeout=5.0)
                    except (TimeoutError, OSError):
                        devices = []

                for d in devices:
                    _LOGGER.debug(
                        "discovered device: address=%s name=%s",
                        getattr(d, "address", None),
                        getattr(d, "name", None),
                    )

                _LOGGER.debug(
                    "Scanner discovered %d devices after fallback (filtered)",
                    len(devices),
                )

                for d in devices:
                    # Only include devices that advertise a name and match our product
                    if not d.name:
                        _LOGGER.debug(
                            "filtered out device (no name): address=%s",
                            getattr(d, "address", None),
                        )
                        continue
                    try:
                        name_lower = d.name.lower()
                        if not any(f in name_lower for f in ALL_BLE_NAME_FILTERS):
                            _LOGGER.debug(
                                "filtered out device (name mismatch): address=%s name=%s",
                                getattr(d, "address", None),
                                d.name,
                            )
                            continue
                    except Exception:
                        _LOGGER.exception(
                            "Error examining device name: %s",
                            getattr(d, "address", None),
                        )
                        continue

                    addr = d.address
                    if not self._not_configured(addr):
                        continue
                    name = d.name
                    display = f"{name} ({addr})" if name else addr
                    choices[addr] = display

            if not choices:
                # Nothing found; show a form allowing retry, show_all (fallback), or manual entry
                schema = vol.Schema(
                    {
                        vol.Required("action", default="retry"): vol.In(
                            ["retry", "show_all", "manual"]
                        )
                    }
                )
                return self.async_show_form(
                    step_id="scan",
                    data_schema=schema,
                    errors={"base": "no_devices_found"},
                )

            # Offer an explicit "show all" choice in case the filtered
            # results aren't what the user expects. Selecting this will
            # route the flow to the unfiltered show_all branch.
            choices[SHOW_ALL_TOKEN] = "Show all devices"
            self._discovered = choices
            _LOGGER.debug("filtered choices populated: %s", choices)

            schema = vol.Schema({vol.Required(CONF_ADDRESS): vol.In(choices)})
            return self.async_show_form(
                step_id="scan",
                data_schema=schema,
                description_placeholders={"count": str(len(choices))},
            )

        # If the user selected the special show-all token, route to the
        # unfiltered scan branch so we can present every device.
        if user_input is not None and CONF_ADDRESS in user_input:
            if user_input.get(CONF_ADDRESS) == SHOW_ALL_TOKEN:
                return await self.async_step_scan({"action": "show_all"})

        # user selected a device address
        address = user_input.get(CONF_ADDRESS)
        _LOGGER.debug("user selected address: %s", address)
        if not address:
            return self.async_abort(reason="no_devices_found")

        # Extract device name from discovered display string (format: "Name (Address)")
        discovered_display = self._discovered.get(address) or address
        if " (" in discovered_display and discovered_display.endswith(")"):
            device_name = discovered_display.split(" (")[0]
        else:
            device_name = DEVICE_PROFILES[self._device_type]["default_name"]

        # Infer device type from the BLE advertisement name; overrides the connection-form selection.
        inferred = device_type_from_ble_name(device_name)
        if inferred:
            self._device_type = inferred

        return await self._async_create_device_entry(address, device_name)


class SkellyOptionsFlow(config_entries.OptionsFlow):
    """Options for a Skelly (the sidebar panel, whether HA controls its
    settings), and formatting its storage.
    """

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Offer the options and the format."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["options", "format"],
            description_placeholders={"name": self.config_entry.title},
        )

    async def async_step_format(self, user_input: dict[str, Any] | None = None):
        """Format the device once the person ticked that they understand."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not user_input.get("confirm"):
                errors["confirm"] = "confirm_required"
            elif self.config_entry.state is not config_entries.ConfigEntryState.LOADED:
                return self.async_abort(reason="not_loaded")
            else:
                # Not at the top: it imports the upload code, which a config
                # flow doesn't need
                from .device_format import async_format_device

                try:
                    await async_format_device(self.hass, self.config_entry.entry_id)
                except HomeAssistantError as err:
                    return self.async_abort(
                        reason="format_failed",
                        description_placeholders={"error": str(err)},
                    )
                return self.async_abort(reason="formatted")
        return self.async_show_form(
            step_id="format",
            data_schema=vol.Schema({vol.Required("confirm", default=False): bool}),
            errors=errors,
            description_placeholders={"name": self.config_entry.title},
        )

    async def async_step_options(self, user_input: dict[str, Any] | None = None):
        """Show the options form, then save it."""
        if user_input is not None:
            # Keep the other options (the Connected and Live Mode switch states)
            return self.async_create_entry(
                data={**self.config_entry.options, **user_input}
            )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SHOW_PANEL,
                    default=self.config_entry.options.get(
                        CONF_SHOW_PANEL, DEFAULT_SHOW_PANEL
                    ),
                ): bool,
                vol.Required(
                    CONF_HA_CONTROLS_SETTINGS,
                    default=self.config_entry.options.get(
                        CONF_HA_CONTROLS_SETTINGS, DEFAULT_HA_CONTROLS_SETTINGS
                    ),
                ): bool,
            }
        )
        return self.async_show_form(step_id="options", data_schema=schema)
