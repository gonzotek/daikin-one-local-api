"""Shared pytest fixtures for Daikin One Local API integration tests."""

from __future__ import annotations

import json
from collections.abc import Generator
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from aiodaikin_one_local import DeviceInfo, ThermostatInfo

FIXTURES_DIR = Path(__file__).parent / "fixtures"

TEST_HOST = "192.0.2.10"
TEST_PORT = 80
TEST_MAC = "00:00:5e:00:53:01"


def load_fixture_json(filename: str) -> dict[str, Any]:
    """Load a sanitized JSON fixture from tests/fixtures/."""
    data: dict[str, Any] = json.loads(
        (FIXTURES_DIR / filename).read_text(encoding="utf-8")
    )
    return data


@pytest.fixture
def root_payload() -> dict[str, Any]:
    """Return the sanitized GET / response payload."""
    return load_fixture_json("root_oneplus_v1.json")


@pytest.fixture
def query_info_payload() -> dict[str, Any]:
    """Return the sanitized GET /query/info response payload."""
    return load_fixture_json("query_info_oneplus_v1.json")


@pytest.fixture
def mdns_payload() -> dict[str, Any]:
    """Return the sanitized mDNS discovery fixture."""
    return load_fixture_json("mdns_oneplus_v1.json")


@pytest.fixture
def device_info(root_payload: dict[str, Any]) -> DeviceInfo:
    """Return a parsed DeviceInfo fixture."""
    return DeviceInfo.from_dict(root_payload)


@pytest.fixture
def thermostat_info(query_info_payload: dict[str, Any]) -> ThermostatInfo:
    """Return a parsed ThermostatInfo fixture."""
    return ThermostatInfo.from_dict(query_info_payload)


@pytest.fixture
def mock_client(
    device_info: DeviceInfo,
    thermostat_info: ThermostatInfo,
) -> Generator[AsyncMock]:
    """Patch DaikinOneLocalClient across integration modules."""
    client = AsyncMock()
    client.get_device_info.return_value = device_info
    client.get_info.return_value = thermostat_info

    with (
        patch(
            "custom_components.daikin_one_local_api.DaikinOneLocalClient",
            return_value=client,
        ),
        patch(
            "custom_components.daikin_one_local_api.config_flow.DaikinOneLocalClient",
            return_value=client,
        ),
    ):
        yield client
