"""Base entity for the Daikin One Local API integration."""

from __future__ import annotations

from collections.abc import Coroutine
from typing import Any

from aiodaikin_one_local import (
    DaikinAPIError,
    DaikinLocalError,
    DaikinValidationError,
)
from homeassistant.const import CONF_MAC
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import BRAND_NAMES, DOMAIN
from .coordinator import DaikinOneLocalCoordinator


class DaikinOneLocalEntity(CoordinatorEntity[DaikinOneLocalCoordinator]):
    """Base class for all Daikin One Local API entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DaikinOneLocalCoordinator) -> None:
        """Initialize the base entity and attach DeviceInfo."""
        super().__init__(coordinator)

        entry = coordinator.config_entry
        device_meta = coordinator.device_info
        identifier = entry.unique_id or entry.entry_id
        self._device_identifier = identifier

        connections: set[tuple[str, str]] = set()
        if mac := entry.data.get(CONF_MAC):
            connections.add((CONNECTION_NETWORK_MAC, mac))

        manufacturer = (
            BRAND_NAMES.get(device_meta.brand.upper(), device_meta.brand)
            if device_meta is not None
            else "Daikin"
        )

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identifier)},
            connections=connections,
            manufacturer=manufacturer,
            model=device_meta.model if device_meta is not None else None,
            name=coordinator.data.name,
            sw_version=device_meta.firmware if device_meta is not None else None,
        )

    async def _async_execute_command(self, coro: Coroutine[Any, Any, None]) -> None:
        """Run a client write call, translate errors, and refresh coordinator state."""
        try:
            await coro
        except DaikinValidationError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_parameter",
                translation_placeholders={"error": str(err)},
            ) from err
        except DaikinAPIError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="api_error",
                translation_placeholders={"reason": err.reason},
            ) from err
        except DaikinLocalError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="communication_error",
                translation_placeholders={"error": str(err)},
            ) from err

        await self.coordinator.async_request_refresh()
