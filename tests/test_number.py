"""Tests for the Daikin One Local API number platform."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest
from aiodaikin_one_local import (
    DaikinAPIError,
    DaikinConnectionError,
    DaikinValidationError,
    DeviceInfo,
)
from homeassistant.components.number import (
    ATTR_VALUE,
    SERVICE_SET_VALUE,
)
from homeassistant.components.number import DOMAIN as NUMBER_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_UNIT_OF_MEASUREMENT,
    CONF_HOST,
    CONF_MAC,
    CONF_PORT,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components.daikin_one_local_api.const import DEFAULT_PORT, DOMAIN

from .conftest import TEST_HOST, TEST_MAC

ENTITY_ID = "number.thermostat_setpoint_deadband"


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


async def test_number_setpoint_delta_celsius(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test setpoint_delta number entity reads and writes Celsius delta."""
    await _setup_entry(hass)

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == "1.7"
    assert state.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfTemperature.CELSIUS

    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: ENTITY_ID, ATTR_VALUE: 2.0},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_once_with(setpoint_delta=2.0)


async def test_number_setpoint_delta_fahrenheit_delta_conversion(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test TEMPERATURE_DELTA converts °C <-> °F deltas when entity unit is °F."""
    entry = await _setup_entry(hass)

    ent_reg = er.async_get(hass)
    ent_reg.async_update_entity_options(
        ENTITY_ID,
        NUMBER_DOMAIN,
        {"unit_of_measurement": UnitOfTemperature.FAHRENHEIT},
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfTemperature.FAHRENHEIT
    # 1.7 °C delta == 3.06 °F delta -> 3.1 °F
    assert float(state.state) == pytest.approx(3.1, abs=0.1)

    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: ENTITY_ID, ATTR_VALUE: 3.0},
        blocking=True,
    )
    mock_client.set_settings.assert_awaited_once()
    delta = mock_client.set_settings.call_args.kwargs["setpoint_delta"]
    # 3.0 °F delta == 1.6667 °C delta
    assert delta == pytest.approx(1.6667, abs=1e-3)


async def test_number_setpoint_delta_us_customary_auto_fahrenheit(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test setpoint_delta defaults to °F on US Customary HA instances."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    await _setup_entry(hass)

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfTemperature.FAHRENHEIT
    assert state.attributes["min"] == 1.0
    assert state.attributes["max"] == 18.0
    assert state.attributes["step"] == 0.1
    # 1.7 °C delta * 1.8 = 3.06 °F -> 3.1 °F
    assert state.state == "3.1"

    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: ENTITY_ID, ATTR_VALUE: 3.0},
        blocking=True,
    )
    # 3.0 °F / 1.8 = 1.6667 °C -> 1.7 °C
    mock_client.set_settings.assert_awaited_once_with(setpoint_delta=1.7)


@pytest.mark.parametrize(
    ("api_exc", "ha_exc"),
    [
        (DaikinValidationError("must be positive"), ServiceValidationError),
        (DaikinAPIError("Invalid setpointDelta"), HomeAssistantError),
        (DaikinConnectionError("offline"), HomeAssistantError),
    ],
)
async def test_number_setpoint_delta_errors(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    api_exc: Exception,
    ha_exc: type[Exception],
) -> None:
    """Test client errors translate properly on number writes."""
    await _setup_entry(hass)
    mock_client.set_settings.side_effect = api_exc

    with pytest.raises(ha_exc):
        await hass.services.async_call(
            NUMBER_DOMAIN,
            SERVICE_SET_VALUE,
            {ATTR_ENTITY_ID: ENTITY_ID, ATTR_VALUE: 2.0},
            blocking=True,
        )


async def test_number_gated_when_settings_unsupported(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    device_info: DeviceInfo,
) -> None:
    """Test number entity is omitted if device does not support /settings."""
    mock_client.get_device_info.return_value = replace(device_info, api_ver=0)
    await _setup_entry(hass)

    assert hass.states.get(ENTITY_ID) is None
