"""Number platform for the Daikin One Local integration."""

from __future__ import annotations

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberMode,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DaikinOneLocalConfigEntry, DaikinOneLocalCoordinator
from .entity import DaikinOneLocalEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaikinOneLocalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Daikin One Local number entities from a config entry."""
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
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = 0.5
    _attr_native_max_value = 10.0
    _attr_native_step = 0.1
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: DaikinOneLocalCoordinator) -> None:
        """Initialize the setpoint deadband number entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._device_identifier}_setpoint_delta"

    @property
    def native_value(self) -> float:
        """Return the current setpoint deadband in Celsius."""
        return self.coordinator.data.setpoint_delta

    async def async_set_native_value(self, value: float) -> None:
        """Update the thermostat setpoint deadband via POST /settings."""
        await self._async_execute_command(
            self.coordinator.client.set_settings(setpoint_delta=value)
        )
