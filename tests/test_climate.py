"""Tests for the Daikin One Local API climate platform."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from aiodaikin_one_local import (
    DaikinAPIError,
    DaikinConnectionError,
    DaikinValidationError,
    EquipmentState,
    FanMode,
    ThermostatInfo,
    ThermostatMode,
)
from homeassistant.components.climate import (
    ATTR_CURRENT_HUMIDITY,
    ATTR_CURRENT_TEMPERATURE,
    ATTR_FAN_MODE,
    ATTR_FAN_MODES,
    ATTR_HVAC_ACTION,
    ATTR_HVAC_MODE,
    ATTR_HVAC_MODES,
    ATTR_MAX_TEMP,
    ATTR_MIN_TEMP,
    ATTR_TARGET_TEMP_HIGH,
    ATTR_TARGET_TEMP_LOW,
    FAN_AUTO,
    FAN_ON,
    SERVICE_SET_FAN_MODE,
    SERVICE_SET_HVAC_MODE,
    SERVICE_SET_TEMPERATURE,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.components.climate import DOMAIN as CLIMATE_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    ATTR_SUPPORTED_FEATURES,
    ATTR_TEMPERATURE,
    CONF_HOST,
    CONF_MAC,
    CONF_PORT,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant.common import MockConfigEntry

from custom_components.daikin_one_local_api.climate import FAN_SCHEDULE
from custom_components.daikin_one_local_api.const import DEFAULT_PORT, DOMAIN

from .conftest import TEST_HOST, TEST_MAC

ENTITY_ID = "climate.thermostat"


async def _setup_entry(
    hass: HomeAssistant,
    *,
    unique_id: str | None = TEST_MAC,
) -> MockConfigEntry:
    data: dict[str, Any] = {CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT}
    if unique_id is not None:
        data[CONF_MAC] = unique_id
    entry = MockConfigEntry(domain=DOMAIN, unique_id=unique_id, data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def test_climate_initial_state_celsius(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test climate entity state and attributes in Celsius."""
    await _setup_entry(hass)

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == HVACMode.HEAT
    assert state.attributes[ATTR_CURRENT_TEMPERATURE] == 20.7
    assert state.attributes[ATTR_CURRENT_HUMIDITY] == 42
    assert state.attributes[ATTR_TEMPERATURE] == 20.6
    assert state.attributes[ATTR_MIN_TEMP] == 15.6
    assert state.attributes[ATTR_MAX_TEMP] == 25.0
    assert state.attributes[ATTR_HVAC_ACTION] == HVACAction.IDLE
    assert state.attributes[ATTR_HVAC_MODES] == [
        HVACMode.OFF,
        HVACMode.HEAT,
        HVACMode.COOL,
        HVACMode.HEAT_COOL,
    ]
    assert state.attributes[ATTR_FAN_MODE] == FAN_AUTO
    assert state.attributes[ATTR_FAN_MODES] == [FAN_AUTO, FAN_ON, FAN_SCHEDULE]

    expected_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
        | ClimateEntityFeature.FAN_MODE
        | ClimateEntityFeature.TURN_OFF
        | ClimateEntityFeature.TURN_ON
    )
    assert state.attributes[ATTR_SUPPORTED_FEATURES] == expected_features


async def test_climate_fahrenheit_ui_conversion(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test climate entity displays whole °F and converts °F setpoints to °C."""
    hass.config.units = US_CUSTOMARY_SYSTEM
    await _setup_entry(hass)

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    # 20.7 °C -> 69.26 °F -> 69 °F (PRECISION_WHOLE for °F)
    assert state.attributes[ATTR_CURRENT_TEMPERATURE] == 69
    # 20.6 °C -> 69.08 °F -> 69 °F
    assert state.attributes[ATTR_TEMPERATURE] == 69

    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: ENTITY_ID, ATTR_TEMPERATURE: 72},
        blocking=True,
    )

    mock_client.set_control.assert_awaited_once()
    call_kwargs = mock_client.set_control.call_args.kwargs
    assert call_kwargs["mode"] is None
    assert call_kwargs["cool_setpoint"] is None
    # 72 °F == 22.222... °C
    assert call_kwargs["heat_setpoint"] == pytest.approx(22.2222, abs=1e-3)


async def test_climate_auto_and_cool_modes(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    thermostat_info: ThermostatInfo,
) -> None:
    """Test target temperatures and bounds in HEAT_COOL and COOL modes."""
    mock_client.get_info.return_value = replace(
        thermostat_info,
        mode=ThermostatMode.AUTO,
        raw_mode=int(ThermostatMode.AUTO),
    )
    entry = await _setup_entry(hass)

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == HVACMode.HEAT_COOL
    assert state.attributes[ATTR_TEMPERATURE] is None
    assert state.attributes[ATTR_TARGET_TEMP_LOW] == 20.6
    assert state.attributes[ATTR_TARGET_TEMP_HIGH] == 22.8
    assert state.attributes[ATTR_MIN_TEMP] == 15.6
    assert state.attributes[ATTR_MAX_TEMP] == 26.7

    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {
            ATTR_ENTITY_ID: ENTITY_ID,
            ATTR_TARGET_TEMP_LOW: 19.5,
            ATTR_TARGET_TEMP_HIGH: 24.0,
        },
        blocking=True,
    )
    mock_client.set_control.assert_awaited_once_with(
        mode=None,
        heat_setpoint=19.5,
        cool_setpoint=24.0,
        current_info=entry.runtime_data.data,
    )

    # Switch to COOL and refresh
    mock_client.set_control.reset_mock()
    mock_client.get_info.return_value = replace(
        thermostat_info,
        mode=ThermostatMode.COOL,
        raw_mode=int(ThermostatMode.COOL),
    )
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == HVACMode.COOL
    assert state.attributes[ATTR_TEMPERATURE] == 22.8
    assert state.attributes[ATTR_MIN_TEMP] == 17.3
    assert state.attributes[ATTR_MAX_TEMP] == 26.7

    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {ATTR_ENTITY_ID: ENTITY_ID, ATTR_TEMPERATURE: 23.5},
        blocking=True,
    )
    mock_client.set_control.assert_awaited_once_with(
        mode=None,
        heat_setpoint=None,
        cool_setpoint=23.5,
        current_info=entry.runtime_data.data,
    )


async def test_climate_set_temperature_with_hvac_mode_and_off_rejection(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    thermostat_info: ThermostatInfo,
) -> None:
    """Test setting mode+temp together and rejecting temp writes when OFF."""
    mock_client.get_info.return_value = replace(
        thermostat_info,
        mode=ThermostatMode.OFF,
        raw_mode=int(ThermostatMode.OFF),
    )
    entry = await _setup_entry(hass)

    # Reject setting temperature while mode is OFF
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            CLIMATE_DOMAIN,
            SERVICE_SET_TEMPERATURE,
            {ATTR_ENTITY_ID: ENTITY_ID, ATTR_TEMPERATURE: 21.0},
            blocking=True,
        )
    mock_client.set_control.assert_not_awaited()

    # Succeed when also passing hvac_mode=HEAT
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_TEMPERATURE,
        {
            ATTR_ENTITY_ID: ENTITY_ID,
            ATTR_HVAC_MODE: HVACMode.HEAT,
            ATTR_TEMPERATURE: 21.0,
        },
        blocking=True,
    )
    mock_client.set_control.assert_awaited_once_with(
        mode=ThermostatMode.HEAT,
        heat_setpoint=21.0,
        cool_setpoint=None,
        current_info=entry.runtime_data.data,
    )


@pytest.mark.parametrize(
    ("equipment_state", "mode", "expected_action"),
    [
        (EquipmentState.COOLING, ThermostatMode.COOL, HVACAction.COOLING),
        (EquipmentState.OVERCOOLING, ThermostatMode.COOL, HVACAction.DRYING),
        (EquipmentState.HEATING, ThermostatMode.HEAT, HVACAction.HEATING),
        (EquipmentState.FAN, ThermostatMode.HEAT, HVACAction.FAN),
        (EquipmentState.IDLE, ThermostatMode.HEAT, HVACAction.IDLE),
        (EquipmentState.IDLE, ThermostatMode.OFF, HVACAction.OFF),
        (EquipmentState.WAITING_TO_COOL, ThermostatMode.COOL, HVACAction.IDLE),
        (EquipmentState.WAITING_TO_HEAT, ThermostatMode.HEAT, HVACAction.IDLE),
        (EquipmentState.AUX_FAN, ThermostatMode.HEAT, HVACAction.FAN),
    ],
)
async def test_climate_hvac_action_mapping(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    thermostat_info: ThermostatInfo,
    equipment_state: EquipmentState,
    mode: ThermostatMode,
    expected_action: HVACAction,
) -> None:
    """Test all EquipmentState values map to the expected HVACAction."""
    mock_client.get_info.return_value = replace(
        thermostat_info,
        state=equipment_state,
        raw_state=int(equipment_state),
        mode=mode,
        raw_mode=int(mode),
    )
    await _setup_entry(hass)

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.attributes[ATTR_HVAC_ACTION] == expected_action


async def test_climate_extended_modes_and_emergency_heat_fallback(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    thermostat_info: ThermostatInfo,
) -> None:
    """Test FAN_ONLY/DRY exposure and EMERGENCY_HEAT read fallback to HEAT."""
    mock_client.get_info.return_value = replace(
        thermostat_info,
        mode=ThermostatMode.EMERGENCY_HEAT,
        raw_mode=int(ThermostatMode.EMERGENCY_HEAT),
        available_modes=(
            ThermostatMode.OFF,
            ThermostatMode.HEAT,
            ThermostatMode.EMERGENCY_HEAT,
            ThermostatMode.FAN_ONLY,
            ThermostatMode.DRY,
        ),
        raw_available_modes=(0, 1, 4, 5, 6),
    )
    await _setup_entry(hass)

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == HVACMode.HEAT
    assert state.attributes[ATTR_TEMPERATURE] == 20.6
    # Deduplicated HVACMode.HEAT despite both HEAT and EMERGENCY_HEAT in available_modes
    assert state.attributes[ATTR_HVAC_MODES] == [
        HVACMode.OFF,
        HVACMode.HEAT,
        HVACMode.FAN_ONLY,
        HVACMode.DRY,
    ]


async def test_climate_hvac_mode_fan_mode_and_turn_on_off(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test set_hvac_mode, set_fan_mode, turn_off, and turn_on service calls."""
    entry = await _setup_entry(hass)
    initial_polls = mock_client.get_info.await_count

    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_HVAC_MODE,
        {ATTR_ENTITY_ID: ENTITY_ID, ATTR_HVAC_MODE: HVACMode.COOL},
        blocking=True,
    )
    mock_client.set_control.assert_awaited_once_with(
        mode=ThermostatMode.COOL,
        current_info=entry.runtime_data.data,
    )
    assert mock_client.get_info.await_count == initial_polls + 1

    mock_client.set_control.reset_mock()
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_SET_FAN_MODE,
        {ATTR_ENTITY_ID: ENTITY_ID, ATTR_FAN_MODE: FAN_SCHEDULE},
        blocking=True,
    )
    mock_client.set_control.assert_awaited_once_with(
        fan=FanMode.SCHEDULE,
        current_info=entry.runtime_data.data,
    )

    mock_client.set_control.reset_mock()
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_TURN_OFF,
        {ATTR_ENTITY_ID: ENTITY_ID},
        blocking=True,
    )
    mock_client.set_control.assert_awaited_once_with(
        mode=ThermostatMode.OFF,
        current_info=entry.runtime_data.data,
    )

    mock_client.set_control.reset_mock()
    await hass.services.async_call(
        CLIMATE_DOMAIN,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: ENTITY_ID},
        blocking=True,
    )
    mock_client.set_control.assert_awaited_once_with(
        mode=ThermostatMode.AUTO,
        current_info=entry.runtime_data.data,
    )


@pytest.mark.parametrize(
    ("api_exc", "ha_exc"),
    [
        (DaikinValidationError("deadband violation"), ServiceValidationError),
        (DaikinAPIError("Mode not available"), HomeAssistantError),
        (DaikinConnectionError("connection reset"), HomeAssistantError),
    ],
)
async def test_climate_command_error_translation(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    api_exc: Exception,
    ha_exc: type[Exception],
) -> None:
    """Test client errors translate to ServiceValidationError / HomeAssistantError."""
    await _setup_entry(hass)
    mock_client.set_control.side_effect = api_exc

    with pytest.raises(ha_exc):
        await hass.services.async_call(
            CLIMATE_DOMAIN,
            SERVICE_SET_HVAC_MODE,
            {ATTR_ENTITY_ID: ENTITY_ID, ATTR_HVAC_MODE: HVACMode.COOL},
            blocking=True,
        )


async def test_climate_availability_on_coordinator_failure(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    thermostat_info: ThermostatInfo,
) -> None:
    """Test climate entity becomes unavailable on poll error and recovers."""
    entry = await _setup_entry(hass)
    assert hass.states.get(ENTITY_ID) is not None

    mock_client.get_info.side_effect = DaikinConnectionError("offline")
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == STATE_UNAVAILABLE

    mock_client.get_info.side_effect = None
    mock_client.get_info.return_value = thermostat_info
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get(ENTITY_ID)
    assert state is not None
    assert state.state == HVACMode.HEAT
