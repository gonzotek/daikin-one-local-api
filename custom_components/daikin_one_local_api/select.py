"""Select platform for the Daikin One Local API integration."""

from __future__ import annotations

from aiodaikin_one_local import TempUnits
from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import DaikinOneLocalConfigEntry, DaikinOneLocalCoordinator
from .entity import DaikinOneLocalEntity

_TEMP_UNITS_TO_OPTION: dict[TempUnits, str] = {
    TempUnits.FAHRENHEIT: "fahrenheit",
    TempUnits.CELSIUS: "celsius",
}

_OPTION_TO_TEMP_UNITS: dict[str, TempUnits] = {
    value: key for key, value in _TEMP_UNITS_TO_OPTION.items()
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaikinOneLocalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Daikin One Local API select entities from a config entry."""
    coordinator = entry.runtime_data
    if (
        coordinator.capabilities is None
        or not coordinator.capabilities.supports_settings
    ):
        return
    async_add_entities([DaikinOneLocalTempUnitsSelect(coordinator)])


class DaikinOneLocalTempUnitsSelect(DaikinOneLocalEntity, SelectEntity):
    """Config entity for the thermostat touchscreen display temperature unit."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "temp_units"

    def __init__(self, coordinator: DaikinOneLocalCoordinator) -> None:
        """Initialize the display temperature unit select entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{self._device_identifier}_temp_units"
        self._attr_options = ["fahrenheit", "celsius"]

    @property
    def current_option(self) -> str | None:
        """Return the active thermostat touchscreen temperature unit."""
        if (units := self.coordinator.data.temp_units) is None:
            return None
        return _TEMP_UNITS_TO_OPTION.get(units)

    async def async_select_option(self, option: str) -> None:
        """Update the thermostat display temperature unit via POST /settings."""
        temp_units = _OPTION_TO_TEMP_UNITS.get(option)
        if temp_units is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_parameter",
                translation_placeholders={
                    "error": f"Unsupported temperature unit: {option}"
                },
            )
        await self._async_execute_command(
            self.coordinator.client.set_settings(temp_units=temp_units)
        )
