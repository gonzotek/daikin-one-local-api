"""Climate platform for the Daikin One Local API integration."""

from __future__ import annotations

from typing import Any

from aiodaikin_one_local import EquipmentState, FanMode, ThermostatMode
from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    ATTR_TARGET_TEMP_HIGH,
    ATTR_TARGET_TEMP_LOW,
    FAN_AUTO,
    FAN_ON,
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import DaikinOneLocalConfigEntry, DaikinOneLocalCoordinator
from .entity import DaikinOneLocalEntity

FAN_SCHEDULE = "schedule"

_DAIKIN_TO_HVAC_MODE: dict[ThermostatMode, HVACMode] = {
    ThermostatMode.OFF: HVACMode.OFF,
    ThermostatMode.HEAT: HVACMode.HEAT,
    ThermostatMode.COOL: HVACMode.COOL,
    ThermostatMode.AUTO: HVACMode.HEAT_COOL,
    # Home Assistant has no native EMERGENCY_HEAT HVACMode; surface it as HEAT on reads.
    ThermostatMode.EMERGENCY_HEAT: HVACMode.HEAT,
    ThermostatMode.FAN_ONLY: HVACMode.FAN_ONLY,
    ThermostatMode.DRY: HVACMode.DRY,
}

_HVAC_TO_DAIKIN_MODE: dict[HVACMode, ThermostatMode] = {
    HVACMode.OFF: ThermostatMode.OFF,
    HVACMode.HEAT: ThermostatMode.HEAT,
    HVACMode.COOL: ThermostatMode.COOL,
    HVACMode.HEAT_COOL: ThermostatMode.AUTO,
    HVACMode.FAN_ONLY: ThermostatMode.FAN_ONLY,
    HVACMode.DRY: ThermostatMode.DRY,
}

_EQUIPMENT_STATE_TO_ACTION: dict[EquipmentState, HVACAction] = {
    EquipmentState.COOLING: HVACAction.COOLING,
    EquipmentState.OVERCOOLING: HVACAction.DRYING,
    EquipmentState.HEATING: HVACAction.HEATING,
    EquipmentState.FAN: HVACAction.FAN,
    EquipmentState.IDLE: HVACAction.IDLE,
    EquipmentState.WAITING_TO_COOL: HVACAction.IDLE,
    EquipmentState.WAITING_TO_HEAT: HVACAction.IDLE,
    EquipmentState.AUX_FAN: HVACAction.FAN,
}

_DAIKIN_TO_FAN_MODE: dict[FanMode, str] = {
    FanMode.AUTO: FAN_AUTO,
    FanMode.ON: FAN_ON,
    FanMode.SCHEDULE: FAN_SCHEDULE,
}

_FAN_TO_DAIKIN_MODE: dict[str, FanMode] = {
    value: key for key, value in _DAIKIN_TO_FAN_MODE.items()
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaikinOneLocalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Daikin One Local API climate entity from a config entry."""
    async_add_entities([DaikinOneLocalClimate(entry.runtime_data)])


class DaikinOneLocalClimate(DaikinOneLocalEntity, ClimateEntity):
    """Representation of a Daikin One thermostat."""

    _attr_name = None
    _attr_translation_key = "thermostat"
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator: DaikinOneLocalCoordinator) -> None:
        """Initialize the climate entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._device_identifier}_climate"

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """Return the dynamically detected supported features."""
        modes = set(self.coordinator.data.available_modes)
        features = ClimateEntityFeature(0)

        if modes & {
            ThermostatMode.HEAT,
            ThermostatMode.COOL,
            ThermostatMode.EMERGENCY_HEAT,
        }:
            features |= ClimateEntityFeature.TARGET_TEMPERATURE

        if ThermostatMode.AUTO in modes:
            features |= ClimateEntityFeature.TARGET_TEMPERATURE_RANGE

        if (
            self.coordinator.capabilities is not None
            and self.coordinator.capabilities.supports_fan_control
        ):
            features |= ClimateEntityFeature.FAN_MODE

        if ThermostatMode.OFF in modes:
            features |= ClimateEntityFeature.TURN_OFF
            if len(modes) > 1:
                features |= ClimateEntityFeature.TURN_ON

        return features

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Return available HVAC modes reported by the thermostat."""
        modes: list[HVACMode] = []
        for mode in self.coordinator.data.available_modes:
            if (mapped := _DAIKIN_TO_HVAC_MODE.get(mode)) is not None and (
                mapped not in modes
            ):
                modes.append(mapped)
        return modes

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return current HVAC mode."""
        if (mode := self.coordinator.data.mode) is None:
            return None
        return _DAIKIN_TO_HVAC_MODE.get(mode)

    @property
    def hvac_action(self) -> HVACAction | None:
        """Return current active equipment HVAC action."""
        state = self.coordinator.data.state
        if state is None:
            return None
        if (
            state is EquipmentState.IDLE
            and self.coordinator.data.mode is ThermostatMode.OFF
        ):
            # Local API v1 reports EquipmentState.IDLE even when mode is OFF.
            return HVACAction.OFF
        return _EQUIPMENT_STATE_TO_ACTION.get(state)

    @property
    def native_current_temperature(self) -> float:
        """Return the current indoor temperature in Celsius."""
        return self.coordinator.data.space_temp

    @property
    def current_humidity(self) -> float | None:
        """Return the current indoor relative humidity."""
        if (
            self.coordinator.capabilities is not None
            and not self.coordinator.capabilities.supports_humidity
        ):
            return None
        return self.coordinator.data.space_hum

    @property
    def native_target_temperature(self) -> float | None:
        """Return the single target temperature in Heat or Cool mode."""
        mode = self.coordinator.data.mode
        if mode in (ThermostatMode.HEAT, ThermostatMode.EMERGENCY_HEAT):
            return self.coordinator.data.heat_setpoint
        if mode is ThermostatMode.COOL:
            return self.coordinator.data.cool_setpoint
        return None

    @property
    def native_target_temperature_low(self) -> float | None:
        """Return the low (heat) target temperature in Auto mode."""
        if self.coordinator.data.mode is ThermostatMode.AUTO:
            return self.coordinator.data.heat_setpoint
        return None

    @property
    def native_target_temperature_high(self) -> float | None:
        """Return the high (cool) target temperature in Auto mode."""
        if self.coordinator.data.mode is ThermostatMode.AUTO:
            return self.coordinator.data.cool_setpoint
        return None

    @property
    def min_temp(self) -> float:
        """Return the mode-aware minimum allowed setpoint in Celsius."""
        data = self.coordinator.data
        if data.mode in (ThermostatMode.HEAT, ThermostatMode.EMERGENCY_HEAT):
            return data.heat_setpoint_min
        if data.mode is ThermostatMode.COOL:
            return data.cool_setpoint_min
        return min(data.heat_setpoint_min, data.cool_setpoint_min)

    @property
    def max_temp(self) -> float:
        """Return the mode-aware maximum allowed setpoint in Celsius."""
        data = self.coordinator.data
        if data.mode in (ThermostatMode.HEAT, ThermostatMode.EMERGENCY_HEAT):
            return data.heat_setpoint_max
        if data.mode is ThermostatMode.COOL:
            return data.cool_setpoint_max
        return max(data.heat_setpoint_max, data.cool_setpoint_max)

    @property
    def fan_modes(self) -> list[str] | None:
        """Return supported fan modes."""
        if (
            self.coordinator.capabilities is not None
            and not self.coordinator.capabilities.supports_fan_control
        ):
            return None
        return [FAN_AUTO, FAN_ON, FAN_SCHEDULE]

    @property
    def fan_mode(self) -> str | None:
        """Return current fan mode."""
        if (fan := self.coordinator.data.fan) is None:
            return None
        return _DAIKIN_TO_FAN_MODE.get(fan)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set a new HVAC mode."""
        daikin_mode = _HVAC_TO_DAIKIN_MODE.get(hvac_mode)
        if daikin_mode is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_parameter",
                translation_placeholders={
                    "error": f"Unsupported HVAC mode: {hvac_mode}"
                },
            )
        await self._async_execute_command(
            self.coordinator.client.set_control(
                mode=daikin_mode,
                current_info=self.coordinator.data,
            )
        )

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set new target temperature(s) and optionally HVAC mode."""
        target_mode: ThermostatMode | None = None
        if (raw_hvac_mode := kwargs.get(ATTR_HVAC_MODE)) is not None:
            try:
                hvac_mode = HVACMode(raw_hvac_mode)
            except ValueError as err:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="invalid_parameter",
                    translation_placeholders={
                        "error": f"Unsupported HVAC mode: {raw_hvac_mode}"
                    },
                ) from err
            target_mode = _HVAC_TO_DAIKIN_MODE.get(hvac_mode)
            if target_mode is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="invalid_parameter",
                    translation_placeholders={
                        "error": f"Unsupported HVAC mode: {hvac_mode}"
                    },
                )

        effective_mode = (
            target_mode if target_mode is not None else self.coordinator.data.mode
        )
        temp: float | None = kwargs.get(ATTR_TEMPERATURE)
        temp_low: float | None = kwargs.get(ATTR_TARGET_TEMP_LOW)
        temp_high: float | None = kwargs.get(ATTR_TARGET_TEMP_HIGH)

        heat_setpoint: float | None = None
        cool_setpoint: float | None = None

        if effective_mode is ThermostatMode.AUTO:
            heat_setpoint = temp_low
            cool_setpoint = temp_high
        elif effective_mode in (ThermostatMode.HEAT, ThermostatMode.EMERGENCY_HEAT):
            heat_setpoint = temp
        elif effective_mode is ThermostatMode.COOL:
            cool_setpoint = temp
        elif temp is not None or temp_low is not None or temp_high is not None:
            mode_label = (
                _DAIKIN_TO_HVAC_MODE[effective_mode].value
                if effective_mode in _DAIKIN_TO_HVAC_MODE
                else str(effective_mode)
            )
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unsupported_mode_for_temperature",
                translation_placeholders={"mode": mode_label},
            )

        if target_mode is None and heat_setpoint is None and cool_setpoint is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_parameter",
                translation_placeholders={
                    "error": "No valid temperature or HVAC mode provided"
                },
            )

        await self._async_execute_command(
            self.coordinator.client.set_control(
                mode=target_mode,
                heat_setpoint=heat_setpoint,
                cool_setpoint=cool_setpoint,
                current_info=self.coordinator.data,
            )
        )

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Set a new fan mode."""
        daikin_fan = _FAN_TO_DAIKIN_MODE.get(fan_mode)
        if daikin_fan is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_parameter",
                translation_placeholders={"error": f"Unsupported fan mode: {fan_mode}"},
            )
        await self._async_execute_command(
            self.coordinator.client.set_control(
                fan=daikin_fan,
                current_info=self.coordinator.data,
            )
        )
