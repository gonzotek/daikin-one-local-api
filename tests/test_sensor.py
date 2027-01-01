"""Tests for the Daikin One Local API sensor platform."""

from __future__ import annotations

from dataclasses import replace
from unittest.mock import AsyncMock

from aiodaikin_one_local import EquipmentState, ThermostatInfo
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    CONF_HOST,
    CONF_MAC,
    CONF_PORT,
    PERCENTAGE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components.daikin_one_local_api.const import DEFAULT_PORT, DOMAIN

from .conftest import TEST_HOST, TEST_MAC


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


async def test_sensor_states_celsius(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test enabled telemetry/equipment sensors and disabled diagnostic sensor."""
    await _setup_entry(hass)

    temp = hass.states.get("sensor.thermostat_indoor_temperature")
    assert temp is not None
    assert temp.state == "20.7"
    assert temp.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfTemperature.CELSIUS

    hum = hass.states.get("sensor.thermostat_indoor_humidity")
    assert hum is not None
    assert float(hum.state) == 42.0
    assert hum.attributes[ATTR_UNIT_OF_MEASUREMENT] == PERCENTAGE

    eq_state = hass.states.get("sensor.thermostat_equipment_state")
    assert eq_state is not None
    assert eq_state.state == "idle"

    # api_version is disabled by default
    assert hass.states.get("sensor.thermostat_local_api_version") is None
    ent_reg = er.async_get(hass)
    api_entry = ent_reg.async_get("sensor.thermostat_local_api_version")
    assert api_entry is not None
    assert api_entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION


async def test_sensor_temperature_fahrenheit_conversion(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test indoor temperature sensor converts °C to °F when HA uses US Customary."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    await _setup_entry(hass)

    temp = hass.states.get("sensor.thermostat_indoor_temperature")
    assert temp is not None
    assert temp.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfTemperature.FAHRENHEIT
    # 20.7 °C == 69.26 °F (frontend rounds to 69.3 °F via suggested_display_precision=1)
    assert float(temp.state) == 69.26


async def test_sensor_api_version_when_enabled(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test diagnostic api_version sensor reports value when enabled by user."""
    entry = await _setup_entry(hass)

    ent_reg = er.async_get(hass)
    ent_reg.async_update_entity("sensor.thermostat_local_api_version", disabled_by=None)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    api_ver = hass.states.get("sensor.thermostat_local_api_version")
    assert api_ver is not None
    assert api_ver.state == "1"


async def test_sensor_equipment_state_updates_and_unknown(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    thermostat_info: ThermostatInfo,
) -> None:
    """Test equipment_state updates and handles unknown raw enum values safely."""
    entry = await _setup_entry(hass)

    mock_client.get_info.return_value = replace(
        thermostat_info,
        state=EquipmentState.WAITING_TO_HEAT,
        raw_state=int(EquipmentState.WAITING_TO_HEAT),
    )
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    eq_state = hass.states.get("sensor.thermostat_equipment_state")
    assert eq_state is not None
    assert eq_state.state == "waiting_to_heat"

    mock_client.get_info.return_value = replace(
        thermostat_info,
        state=None,
        raw_state=99,
    )
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    eq_state = hass.states.get("sensor.thermostat_equipment_state")
    assert eq_state is not None
    assert eq_state.state == STATE_UNKNOWN
