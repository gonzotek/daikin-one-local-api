"""Tests for Daikin One Local API diagnostics and PII redaction."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock

from homeassistant.components.diagnostics import REDACTED
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PORT
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry

from custom_components.daikin_one_local_api.const import DEFAULT_PORT, DOMAIN
from custom_components.daikin_one_local_api.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import TEST_HOST, TEST_MAC


async def test_diagnostics_redacts_pii_and_is_json_serializable(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Verify diagnostics strips host/MAC/unique_id and serializes cleanly to JSON."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Thermostat",
        unique_id=TEST_MAC,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT, CONF_MAC: TEST_MAC},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    diag = await async_get_config_entry_diagnostics(hass, entry)

    assert diag["entry"]["data"][CONF_HOST] == REDACTED
    assert diag["entry"]["data"][CONF_MAC] == REDACTED
    assert diag["entry"]["unique_id"] == REDACTED
    assert diag["device_info"]["model"] == "ONEPLUS"
    assert diag["thermostat_info"]["space_temp"] == 20.7
    assert "HEAT" in diag["capabilities"]["supported_modes"]

    # Ensure no raw sensitive identifiers leak anywhere in serialized JSON
    serialized = json.dumps(diag)
    assert TEST_HOST not in serialized
    assert TEST_MAC not in serialized
