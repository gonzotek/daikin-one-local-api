"""Sensor platform for the Daikin One Local API integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from aiodaikin_one_local import EquipmentState
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import DaikinOneLocalConfigEntry, DaikinOneLocalCoordinator
from .entity import DaikinOneLocalEntity

_EQUIPMENT_STATE_OPTIONS: list[str] = [state.name.lower() for state in EquipmentState]


@dataclass(frozen=True, kw_only=True)
class DaikinOneLocalSensorEntityDescription(SensorEntityDescription):
    """Describes a Daikin One Local API sensor entity."""

    value_fn: Callable[[DaikinOneLocalCoordinator], StateType]
    exists_fn: Callable[[DaikinOneLocalCoordinator], bool] = lambda _: True


SENSOR_DESCRIPTIONS: tuple[DaikinOneLocalSensorEntityDescription, ...] = (
    DaikinOneLocalSensorEntityDescription(
        key="temperature",
        translation_key="temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        suggested_display_precision=1,
        value_fn=lambda coordinator: coordinator.data.space_temp,
    ),
    DaikinOneLocalSensorEntityDescription(
        key="humidity",
        translation_key="humidity",
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        value_fn=lambda coordinator: coordinator.data.space_hum,
        exists_fn=lambda coordinator: (
            coordinator.capabilities is None
            or coordinator.capabilities.supports_humidity
        ),
    ),
    DaikinOneLocalSensorEntityDescription(
        key="equipment_state",
        translation_key="equipment_state",
        device_class=SensorDeviceClass.ENUM,
        options=_EQUIPMENT_STATE_OPTIONS,
        value_fn=lambda coordinator: (
            coordinator.data.state.name.lower()
            if coordinator.data.state is not None
            else None
        ),
    ),
    DaikinOneLocalSensorEntityDescription(
        key="api_version",
        translation_key="api_version",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda coordinator: (
            coordinator.device_info.api_ver
            if coordinator.device_info is not None
            else None
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaikinOneLocalConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Daikin One Local API sensor entities from a config entry."""
    coordinator = entry.runtime_data
    async_add_entities(
        DaikinOneLocalSensor(coordinator, description)
        for description in SENSOR_DESCRIPTIONS
        if description.exists_fn(coordinator)
    )


class DaikinOneLocalSensor(DaikinOneLocalEntity, SensorEntity):
    """Representation of a Daikin One Local API sensor."""

    entity_description: DaikinOneLocalSensorEntityDescription

    def __init__(
        self,
        coordinator: DaikinOneLocalCoordinator,
        description: DaikinOneLocalSensorEntityDescription,
    ) -> None:
        """Initialize the sensor entity."""
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{self._device_identifier}_{description.key}"

    @property
    def native_value(self) -> StateType:
        """Return the current sensor value."""
        return self.entity_description.value_fn(self.coordinator)
