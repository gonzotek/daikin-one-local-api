"""DataUpdateCoordinator for the Daikin One Local API integration."""

from __future__ import annotations

import logging
from datetime import timedelta

from aiodaikin_one_local import (
    DaikinLocalError,
    DaikinOneLocalClient,
    DeviceCapabilities,
    DeviceInfo,
    ThermostatInfo,
    detect_capabilities,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL, DOMAIN

_LOGGER = logging.getLogger(__name__)

type DaikinOneLocalConfigEntry = ConfigEntry[DaikinOneLocalCoordinator]


class DaikinOneLocalCoordinator(DataUpdateCoordinator[ThermostatInfo]):
    """Coordinator managing polling for a single Daikin One thermostat."""

    config_entry: DaikinOneLocalConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: DaikinOneLocalConfigEntry,
        client: DaikinOneLocalClient,
    ) -> None:
        """Initialize the coordinator."""
        scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self.device_info: DeviceInfo | None = None
        self.capabilities: DeviceCapabilities | None = None

    async def _async_setup(self) -> None:
        """Fetch static device metadata once during initial setup."""
        try:
            self.device_info = await self.client.get_device_info()
        except DaikinLocalError as err:
            raise UpdateFailed(
                f"Error fetching device metadata from Daikin One thermostat: {err}"
            ) from err

    async def _async_update_data(self) -> ThermostatInfo:
        """Fetch current thermostat state from GET /query/info."""
        try:
            info = await self.client.get_info()
        except DaikinLocalError as err:
            raise UpdateFailed(
                f"Error communicating with Daikin One thermostat: {err}"
            ) from err

        if self.device_info is not None:
            self.capabilities = detect_capabilities(self.device_info, info)

        return info
