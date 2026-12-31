"""Tests for integration setup, coordinator polling, and base entity."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from aiodaikin_one_local import DaikinConnectionError, DaikinTimeoutError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant.common import MockConfigEntry

from custom_components.daikin_one_local.const import DEFAULT_PORT, DOMAIN
from custom_components.daikin_one_local.entity import DaikinOneLocalEntity

from .conftest import TEST_HOST, TEST_MAC


async def test_setup_and_unload_entry(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test config entry sets up coordinator, metadata, and unloads cleanly."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=TEST_MAC,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT, CONF_MAC: TEST_MAC},
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    coordinator = entry.runtime_data
    assert coordinator.device_info is not None
    assert coordinator.device_info.model == "ONEPLUS"
    assert coordinator.capabilities is not None
    assert coordinator.capabilities.supports_heat is True
    assert coordinator.data.name == "Thermostat"
    assert mock_client.get_device_info.await_count == 1
    assert mock_client.get_info.await_count == 1

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    reloaded = hass.config_entries.async_get_entry(entry.entry_id)
    assert reloaded is not None
    assert reloaded.state is ConfigEntryState.NOT_LOADED


async def test_setup_entry_retries_on_connection_error(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test initial connection failure puts the config entry in SETUP_RETRY."""
    mock_client.get_device_info.side_effect = DaikinConnectionError("offline")

    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT},
    )
    entry.add_to_hass(hass)

    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_coordinator_poll_error_raises_update_failed(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test transient poll errors raise UpdateFailed and recover on next poll."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    coordinator = entry.runtime_data
    mock_client.get_info.side_effect = DaikinTimeoutError("timeout")
    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    # Subsequent polls only call get_info(), not get_device_info()
    assert mock_client.get_device_info.await_count == 1


async def test_base_entity_device_info_with_and_without_mac(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test DaikinOneLocalEntity populates DeviceInfo with and without MAC."""
    entry_with_mac = MockConfigEntry(
        domain=DOMAIN,
        unique_id=TEST_MAC,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT, CONF_MAC: TEST_MAC},
    )
    entry_with_mac.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry_with_mac.entry_id)
    await hass.async_block_till_done()

    entity_with_mac = DaikinOneLocalEntity(entry_with_mac.runtime_data)
    info = entity_with_mac.device_info
    assert isinstance(info, DeviceInfo)
    assert info.identifiers == {(DOMAIN, TEST_MAC)}
    assert info.connections == {(CONNECTION_NETWORK_MAC, TEST_MAC)}
    assert info.manufacturer == "Daikin"
    assert info.model == "ONEPLUS"
    assert info.sw_version == "4.1.6"
    assert info.name == "Thermostat"

    entry_manual = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.0.2.11", CONF_PORT: DEFAULT_PORT},
    )
    entry_manual.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry_manual.entry_id)
    await hass.async_block_till_done()

    entity_manual = DaikinOneLocalEntity(entry_manual.runtime_data)
    manual_info = entity_manual.device_info
    assert isinstance(manual_info, DeviceInfo)
    assert manual_info.identifiers == {(DOMAIN, entry_manual.entry_id)}
    assert manual_info.connections == set()
