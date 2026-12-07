"""Live mode finds its Skelly's classic Bluetooth device by MAC, not just name.

Live names aren't unique (a formatted Skelly goes back to its default name),
so the MAC live mode connected to is kept in the entry and tried first, and
a device found by name that another Skelly uses is refused.
"""

from unittest.mock import Mock, patch

import pytest
from homeassistant.config_entries import ConfigEntryDisabler
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.skelly_ultra import data as data_module
from custom_components.skelly_ultra.const import CONF_LIVE_MODE_MAC, DOMAIN

from .conftest import entity_id, wait_for
from .rest_sim import LIVE_MAC, OTHER_MAC


async def turn_on_live_mode(hass, entry) -> None:
    await hass.services.async_call(
        "switch",
        "turn_on",
        {ATTR_ENTITY_ID: entity_id(hass, entry, "switch", "live_mode")},
        blocking=True,
    )


async def set_up(hass, entry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_first_connect_by_name_keeps_the_mac(
    hass, setup_integration, rest_server
):
    entry = setup_integration
    assert CONF_LIVE_MODE_MAC not in entry.data
    await turn_on_live_mode(hass, entry)
    await wait_for(hass, lambda: rest_server.connected)
    assert rest_server.pairs == 1
    assert entry.data[CONF_LIVE_MODE_MAC] == LIVE_MAC


async def test_kept_mac_is_connected_without_pairing_by_name(
    hass, config_entry, mock_ble, rest_server
):
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_LIVE_MODE_MAC: LIVE_MAC}
    )
    rest_server.paired_mac = LIVE_MAC  # bonded before
    await set_up(hass, config_entry)
    await turn_on_live_mode(hass, config_entry)
    assert rest_server.connected
    assert rest_server.pairs == 0


async def test_kept_mac_failing_falls_back_to_the_name(
    hass, config_entry, mock_ble, rest_server
):
    """E.g. the bond is gone: pairing by name, and the new MAC is kept."""
    hass.config_entries.async_update_entry(
        config_entry,
        data={**config_entry.data, CONF_LIVE_MODE_MAC: "00:00:00:00:00:01"},
    )
    await set_up(hass, config_entry)
    await turn_on_live_mode(hass, config_entry)
    assert rest_server.connected
    assert rest_server.pairs == 1
    assert config_entry.data[CONF_LIVE_MODE_MAC] == LIVE_MAC


async def test_device_of_another_skelly_found_by_name_is_refused(
    hass, config_entry, mock_ble, rest_server
):
    """Another entry kept that MAC (even one not set up): it isn't taken."""
    other = MockConfigEntry(
        domain=DOMAIN,
        title="Door Skelly",
        data={**config_entry.data, CONF_LIVE_MODE_MAC: OTHER_MAC.lower()},
        unique_id="11:11:11:11:11:11",
        disabled_by=ConfigEntryDisabler.USER,
    )
    other.add_to_hass(hass)
    await set_up(hass, config_entry)
    rest_server.pair_mac = OTHER_MAC
    with pytest.raises(HomeAssistantError, match="belongs to the Skelly Door Skelly"):
        await turn_on_live_mode(hass, config_entry)
    assert not rest_server.connected
    assert CONF_LIVE_MODE_MAC not in config_entry.data
    assert config_entry.runtime_data.adapter.live_mode_address is None


async def test_kept_mac_now_named_otherwise_is_forgotten(
    hass, config_entry, mock_ble, rest_server
):
    """The kept device is another Skelly's now (renamed, or kept by mistake)."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_LIVE_MODE_MAC: OTHER_MAC}
    )
    rest_server.bonded.add(OTHER_MAC)
    rest_server.names[OTHER_MAC] = "Door(Live)"
    await set_up(hass, config_entry)
    await turn_on_live_mode(hass, config_entry)
    # Found by name instead, and kept
    assert rest_server.pairs == 1
    assert rest_server.connected_mac == LIVE_MAC
    assert config_entry.data[CONF_LIVE_MODE_MAC] == LIVE_MAC
    assert config_entry.runtime_data.adapter.live_mode_address == LIVE_MAC


async def test_claims_of_other_skellys(hass, config_entry, mock_ble, rest_server):
    """Which other entries count as using a MAC."""
    other = MockConfigEntry(
        domain=DOMAIN,
        title="Door Skelly",
        data={**config_entry.data, CONF_LIVE_MODE_MAC: OTHER_MAC},
        unique_id="11:11:11:11:11:11",
        disabled_by=ConfigEntryDisabler.USER,
    )
    other.add_to_hass(hass)
    await set_up(hass, config_entry)
    me = config_entry.entry_id

    def owner(mac=OTHER_MAC, live_name="Skelly(Live)"):
        return data_module.live_mode_mac_owner(
            hass, mac, exclude=me, live_name=live_name
        )

    # Not set up: its kept MAC counts, whatever the name
    assert owner() is other
    assert owner(mac="11:22:33:44:55:66") is None

    # Set up (a stand-in) under another live name: its claim is out of date
    fake = Mock(unloading=False)
    fake.adapter.client.live_macs_in_use = {OTHER_MAC}
    fake.coordinator.data = {"live_name": "Door(Live)"}
    real = data_module._active_data
    with patch.object(
        data_module,
        "_active_data",
        side_effect=lambda e: fake if e is other else real(e),
    ):
        assert owner() is None
        # Under the same name (any case) it counts
        fake.coordinator.data = {"live_name": "skelly(live)"}
        assert owner() is other
        # Connected to it, not kept, any MAC case: counts too
        hass.config_entries.async_update_entry(
            other,
            data={k: v for k, v in other.data.items() if k != CONF_LIVE_MODE_MAC},
        )
        assert owner(mac=OTHER_MAC.lower()) is other


async def test_background_restore_onto_a_taken_device_logs_and_stays_off(
    hass, config_entry, mock_ble, rest_server, caplog
):
    other = MockConfigEntry(
        domain=DOMAIN,
        title="Door Skelly",
        data={**config_entry.data, CONF_LIVE_MODE_MAC: OTHER_MAC},
        unique_id="11:11:11:11:11:11",
        disabled_by=ConfigEntryDisabler.USER,
    )
    other.add_to_hass(hass)
    await set_up(hass, config_entry)
    rest_server.pair_mac = OTHER_MAC
    adapter = config_entry.runtime_data.adapter
    assert await adapter.connect_live_mode() is None
    assert "belongs to the Skelly Door Skelly" in caplog.text
    assert adapter.live_mode_address is None
    assert not rest_server.connected


async def test_device_found_connected_after_a_pairing_timeout_is_refused_too(
    hass, config_entry, mock_ble, rest_server
):
    """Pairing timed out; the server has another Skelly's speaker connected
    under this live name, and that one is left connected."""
    other = MockConfigEntry(
        domain=DOMAIN,
        title="Door Skelly",
        data={**config_entry.data, CONF_LIVE_MODE_MAC: OTHER_MAC},
        unique_id="11:11:11:11:11:11",
        disabled_by=ConfigEntryDisabler.USER,
    )
    other.add_to_hass(hass)
    await set_up(hass, config_entry)
    rest_server.pair_timeout = True
    rest_server.connected = True
    rest_server.connected_mac = OTHER_MAC
    with pytest.raises(HomeAssistantError, match="belongs to the Skelly Door Skelly"):
        await turn_on_live_mode(hass, config_entry)
    assert config_entry.runtime_data.adapter.live_mode_address is None
    assert rest_server.connected and rest_server.connected_mac == OTHER_MAC
    assert rest_server.disconnects == []
    assert CONF_LIVE_MODE_MAC not in config_entry.data


async def test_forgotten_device_nobody_uses_is_disconnected(
    hass, config_entry, mock_ble, rest_server
):
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_LIVE_MODE_MAC: OTHER_MAC}
    )
    rest_server.bonded.add(OTHER_MAC)
    rest_server.names[OTHER_MAC] = "Door(Live)"
    await set_up(hass, config_entry)
    await turn_on_live_mode(hass, config_entry)
    assert rest_server.disconnects == [OTHER_MAC]
    assert rest_server.connected_mac == LIVE_MAC
