"""Tests for the Daikin One Local API select platform."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from aiodaikin_one_local import (
    DaikinAPIError,
    DaikinConnectionError,
    DeviceInfo,
    TempUnits,
    ThermostatInfo,
)
from homeassistant.components.select import (
    ATTR_OPTION,
    SERVICE_SELECT_OPTION,
)
from homeassistant.components.select import DOMAIN as SELECT_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    CONF_HOST,
    CONF_MAC,
    CONF_PORT,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant.common import MockConfigEntry

from custom_components.daikin_one_local_api.const import DEFAULT_PORT, DOMAIN

from .conftest import TEST_HOST, TEST_MAC

ENTITY_ID = "select.thermostat_display_temperature_unit"


async def _setup_entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=TEST_MAC,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT, CONF_MAC: TEST_MAC},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_select_temp_units_read_and_write(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    thermostat_info: ThermostatInfo,
) -> None:
    """Test temp_units select entity reads state and writes via POST /settings."""
    entry = await _setup_entry(hass)

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == "fahrenheit"

    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: ENTITY_ID, ATTR_OPTION: "celsius"},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_once_with(temp_units=TempUnits.CELSIUS)

    # Verify unknown enum value degrades to STATE_UNKNOWN
    mock_client.get_info.return_value = replace(
        thermostat_info,
        temp_units=None,
        raw_temp_units=99,
    )
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == STATE_UNKNOWN


@pytest.mark.parametrize(
    "api_exc",
    [
        DaikinAPIError("Invalid tempUnits"),
        DaikinConnectionError("offline"),
    ],
)
async def test_select_temp_units_errors(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    api_exc: Exception,
) -> None:
    """Test client errors translate to HomeAssistantError on select writes."""
    await _setup_entry(hass)
    mock_client.set_settings.side_effect = api_exc

    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            SELECT_DOMAIN,
            SERVICE_SELECT_OPTION,
            {ATTR_ENTITY_ID: ENTITY_ID, ATTR_OPTION: "celsius"},
            blocking=True,
        )


async def test_select_gated_when_settings_unsupported(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    device_info: DeviceInfo,
) -> None:
    """Test select entity is omitted if device does not support /settings."""
    mock_client.get_device_info.return_value = replace(device_info, api_ver=0)
    await _setup_entry(hass)

    assert hass.states.get(ENTITY_ID) is None
