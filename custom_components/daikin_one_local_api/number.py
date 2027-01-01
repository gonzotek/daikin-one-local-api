"""Number platform for the Daikin One Local API integration."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.unit_conversion import TemperatureDeltaConverter

from .coordinator import DaikinOneLocalConfigEntry, DaikinOneLocalCoordinator
from .entity import DaikinOneLocalEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaikinOneLocalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Daikin One Local API number entities from a config entry."""
    coordinator = entry.runtime_data
    if (
        coordinator.capabilities is None
        or not coordinator.capabilities.supports_settings
    ):
        return
    async_add_entities([DaikinOneLocalSetpointDeltaNumber(coordinator)])


class DaikinOneLocalSetpointDeltaNumber(DaikinOneLocalEntity, NumberEntity):
    """Config entity for the Auto-mode heat/cool setpoint deadband."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "setpoint_delta"
    _attr_device_class = NumberDeviceClass.TEMPERATURE_DELTA
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: DaikinOneLocalCoordinator) -> None:
        """Initialize the setpoint deadband number entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._device_identifier}_setpoint_delta"
        # HA Core auto-converts NumberDeviceClass.TEMPERATURE, not TEMPERATURE_DELTA.
        # Match HA's configured temperature unit so US Customary users see °F by default
        # while still preserving HA's Entity Settings unit override.
        if (
            coordinator.hass.config.units.temperature_unit
            == UnitOfTemperature.FAHRENHEIT
        ):
            self._attr_native_unit_of_measurement = UnitOfTemperature.FAHRENHEIT
            self._attr_native_min_value = 1.0
            self._attr_native_max_value = 18.0
        else:
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_native_min_value = 0.5
            self._attr_native_max_value = 10.0

    @property
    def native_value(self) -> float:
        """Return the current setpoint deadband in the entity's native unit."""
        delta_c = self.coordinator.data.setpoint_delta
        if self._attr_native_unit_of_measurement == UnitOfTemperature.FAHRENHEIT:
            return round(
                TemperatureDeltaConverter.convert(
                    delta_c,
                    UnitOfTemperature.CELSIUS,
                    UnitOfTemperature.FAHRENHEIT,
                ),
                1,
            )
        return delta_c

    async def async_set_native_value(self, value: float) -> None:
        """Update the thermostat setpoint deadband via POST /settings (in °C)."""
        delta_c = (
            round(
                TemperatureDeltaConverter.convert(
                    value,
                    UnitOfTemperature.FAHRENHEIT,
                    UnitOfTemperature.CELSIUS,
                ),
                1,
            )
            if self._attr_native_unit_of_measurement == UnitOfTemperature.FAHRENHEIT
            else value
        )
        await self._async_execute_command(
            self.coordinator.client.set_settings(setpoint_delta=delta_c)
        )
