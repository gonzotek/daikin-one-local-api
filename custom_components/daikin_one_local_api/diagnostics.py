"""Diagnostics support for the Daikin One Local API integration."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.core import HomeAssistant

from .coordinator import DaikinOneLocalConfigEntry

TO_REDACT: set[str] = {
    CONF_HOST,
    CONF_MAC,
    "host",
    "hostname",
    "ip",
    "mac",
    "unique_id",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant,
    entry: DaikinOneLocalConfigEntry,
) -> dict[str, Any]:
    """Return diagnostics for a Daikin One Local API config entry."""
    coordinator = entry.runtime_data

    device_info_data = (
        asdict(coordinator.device_info) if coordinator.device_info is not None else None
    )

    capabilities_data: dict[str, Any] | None = None
    if coordinator.capabilities is not None:
        capabilities_data = asdict(coordinator.capabilities)
        capabilities_data["supported_modes"] = [
            mode.name for mode in sorted(coordinator.capabilities.supported_modes)
        ]

    thermostat_info_data = (
        asdict(coordinator.data) if coordinator.data is not None else None
    )

    payload: dict[str, Any] = {
        "entry": {
            "title": entry.title,
            "data": dict(entry.data),
            "options": dict(entry.options),
            "unique_id": entry.unique_id,
        },
        "device_info": device_info_data,
        "capabilities": capabilities_data,
        "thermostat_info": thermostat_info_data,
    }

    return async_redact_data(payload, TO_REDACT)
