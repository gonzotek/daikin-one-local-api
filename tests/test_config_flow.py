"""Tests for the Daikin One Local API config and options flows."""

from __future__ import annotations

from ipaddress import ip_address
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from aiodaikin_one_local import (
    DaikinAPIError,
    DaikinConnectionError,
    DaikinInvalidResponseError,
    DaikinTimeoutError,
    DaikinValidationError,
)
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from pytest_homeassistant.common import MockConfigEntry

from custom_components.daikin_one_local_api.config_flow import (
    _CONF_DEVICE,
    _MANUAL_OPTION,
    _DiscoveredThermostat,
    _is_daikin_mdns_properties,
    format_host_port,
    parse_host_port,
)
from custom_components.daikin_one_local_api.const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

from .conftest import TEST_HOST, TEST_MAC, TEST_PORT


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("thermostat", ("thermostat", 80)),
        ("thermostat:8088", ("thermostat", 8088)),
        ("thermostat.lan:80", ("thermostat.lan", 80)),
        ("tstat-06be23.local", ("tstat-06be23.local", 80)),
        ("tstat-06be23.local.", ("tstat-06be23.local", 80)),
        ("192.0.2.10:80", ("192.0.2.10", 80)),
        ("192.0.2.10:8088", ("192.0.2.10", 8088)),
        ("  192.0.2.10  ", ("192.0.2.10", 80)),
        ("[2001:db8::1]:8080", ("2001:db8::1", 8080)),
        ("[2001:db8::1]", ("2001:db8::1", 80)),
        ("2001:db8::1", ("2001:db8::1", 80)),
    ],
)
def test_parse_host_port_valid(raw: str, expected: tuple[str, int]) -> None:
    """Verify valid host and host:port strings parse cleanly."""
    assert parse_host_port(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "http://192.0.2.10",
        "192.0.2.10/query/info",
        "host name",
        "thermostat:",
        "thermostat:abc",
        "thermostat:0",
        "thermostat:65536",
        ":80",
        "[2001:db8::1",
        "[]:80",
        "[2001:db8::1]extra",
    ],
)
def test_parse_host_port_invalid(raw: str) -> None:
    """Verify malformed host or port inputs raise DaikinValidationError."""
    with pytest.raises(DaikinValidationError):
        parse_host_port(raw)


def test_format_host_port() -> None:
    """Verify formatting omits default port 80 and brackets IPv6 with custom ports."""
    assert format_host_port("192.0.2.10", 80) == "192.0.2.10"
    assert format_host_port("192.0.2.10", 8088) == "192.0.2.10:8088"
    assert format_host_port("2001:db8::1", 80) == "2001:db8::1"
    assert format_host_port("2001:db8::1", 8088) == "[2001:db8::1]:8088"


async def test_user_flow_success(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test manual user flow creates an entry with host and optional port."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"

    with patch(
        "custom_components.daikin_one_local_api.async_setup_entry", return_value=True
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: f"{TEST_HOST}:8088"},
        )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Thermostat"
    assert result2["data"] == {CONF_HOST: TEST_HOST, CONF_PORT: 8088}


async def test_user_flow_active_discovery_select(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test user flow shows picker when active mDNS scan finds a thermostat."""
    discovered = _DiscoveredThermostat(
        host=TEST_HOST,
        port=TEST_PORT,
        mac=TEST_MAC,
        name="Thermostat",
        model="ONEPLUS",
    )
    with patch(
        "custom_components.daikin_one_local_api.config_flow._async_discover_thermostats",
        return_value=[discovered],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    with patch(
        "custom_components.daikin_one_local_api.async_setup_entry", return_value=True
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {_CONF_DEVICE: TEST_MAC},
        )

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Thermostat"
    assert result2["data"] == {
        CONF_HOST: TEST_HOST,
        CONF_PORT: TEST_PORT,
        CONF_MAC: TEST_MAC,
    }
    assert result2["result"].unique_id == TEST_MAC


async def test_user_flow_active_discovery_manual_choice(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test selecting manual setup from the discovery picker opens manual form."""
    discovered = _DiscoveredThermostat(
        host=TEST_HOST,
        port=TEST_PORT,
        mac=TEST_MAC,
        name="Thermostat",
        model="ONEPLUS",
    )
    with patch(
        "custom_components.daikin_one_local_api.config_flow._async_discover_thermostats",
        return_value=[discovered],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

    assert result["step_id"] == "user"
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {_CONF_DEVICE: _MANUAL_OPTION},
    )
    assert result2["type"] is FlowResultType.FORM
    assert result2["step_id"] == "manual"


async def test_user_flow_active_discovery_filters_configured(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test already-configured thermostats are omitted and fall back to manual."""
    existing = MockConfigEntry(
        domain=DOMAIN,
        unique_id=TEST_MAC,
        data={CONF_HOST: TEST_HOST, CONF_PORT: TEST_PORT, CONF_MAC: TEST_MAC},
    )
    existing.add_to_hass(hass)

    discovered = _DiscoveredThermostat(
        host=TEST_HOST,
        port=TEST_PORT,
        mac=TEST_MAC,
        name="Thermostat",
        model="ONEPLUS",
    )
    with patch(
        "custom_components.daikin_one_local_api.config_flow._async_discover_thermostats",
        return_value=[discovered],
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"


@pytest.mark.parametrize(
    ("props", "expected"),
    [
        ({"api_ver": "1", "brand": "DK", "model": "ONEPLUS"}, True),
        ({"API_VER": "1", "Brand": "dk"}, True),
        ({"api_ver": "1", "model": "ONETOUCH"}, True),
        ({"brand": "DK", "model": "ONEPLUS"}, False),
        ({"api_ver": "1", "brand": "OTHER", "model": "OTHER"}, False),
    ],
)
def test_is_daikin_mdns_properties(
    props: dict[str, str | None],
    expected: bool,
) -> None:
    """Verify mDNS TXT property matcher handles case variations cleanly."""
    assert _is_daikin_mdns_properties(props) is expected


@pytest.mark.parametrize(
    ("side_effect", "expected_error"),
    [
        (DaikinConnectionError("refused"), "cannot_connect"),
        (DaikinTimeoutError("timed out"), "cannot_connect"),
        (DaikinInvalidResponseError("bad json"), "invalid_response"),
        (DaikinAPIError("error"), "invalid_response"),
        (RuntimeError("boom"), "unknown"),
    ],
)
async def test_user_flow_errors(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    side_effect: Exception,
    expected_error: str,
) -> None:
    """Test manual user flow maps client exceptions to translated errors."""
    mock_client.get_device_info.side_effect = side_effect

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: TEST_HOST},
    )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"] == {"base": expected_error}


async def test_user_flow_invalid_host(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test manual user flow rejects malformed host:port before network I/O."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "http://192.0.2.10"},
    )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"] == {"base": "invalid_host"}
    mock_client.get_device_info.assert_not_called()


async def test_user_flow_duplicate_host(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test manual user flow aborts when host+port is already configured."""
    existing = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT},
    )
    existing.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: TEST_HOST},
    )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "already_configured"


def _make_zeroconf_info(
    mdns_payload: dict[str, Any],
    *,
    host: str = TEST_HOST,
    port: int = TEST_PORT,
) -> ZeroconfServiceInfo:
    return ZeroconfServiceInfo(
        ip_address=ip_address(host),
        ip_addresses=[ip_address(host)],
        hostname=mdns_payload["hostname"],
        name=f"{mdns_payload['instance_name']}.{mdns_payload['service_type']}",
        port=port,
        type=mdns_payload["service_type"],
        properties=mdns_payload["properties"],
    )


async def test_zeroconf_flow_success(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    mdns_payload: dict[str, Any],
) -> None:
    """Test zeroconf discovery confirms and creates entry with MAC unique_id."""
    discovery = _make_zeroconf_info(mdns_payload)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery,
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"

    with patch(
        "custom_components.daikin_one_local_api.async_setup_entry", return_value=True
    ):
        result2 = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Thermostat"
    assert result2["data"] == {
        CONF_HOST: TEST_HOST,
        CONF_PORT: TEST_PORT,
        CONF_MAC: TEST_MAC,
    }
    assert result2["result"].unique_id == TEST_MAC


async def test_zeroconf_updates_ip_on_existing_unique_id(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    mdns_payload: dict[str, Any],
) -> None:
    """Test zeroconf updates host when an existing thermostat changes IP via DHCP."""
    existing = MockConfigEntry(
        domain=DOMAIN,
        unique_id=TEST_MAC,
        data={CONF_HOST: "192.0.2.99", CONF_PORT: DEFAULT_PORT, CONF_MAC: TEST_MAC},
    )
    existing.add_to_hass(hass)

    discovery = _make_zeroconf_info(mdns_payload, host="192.0.2.25")
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery,
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert existing.data[CONF_HOST] == "192.0.2.25"


async def test_zeroconf_aborts_if_manual_host_exists(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    mdns_payload: dict[str, Any],
) -> None:
    """Test zeroconf aborts when a manual entry already exists for the same host."""
    existing = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT},
    )
    existing.add_to_hass(hass)

    discovery = _make_zeroconf_info(mdns_payload)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery,
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_zeroconf_aborts_on_connection_error(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    mdns_payload: dict[str, Any],
) -> None:
    """Test zeroconf aborts cleanly when the discovered device is unreachable."""
    mock_client.get_device_info.side_effect = DaikinConnectionError("unreachable")
    discovery = _make_zeroconf_info(mdns_payload)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery,
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


@pytest.mark.parametrize(
    "side_effect",
    [
        DaikinInvalidResponseError("bad json"),
        DaikinAPIError("error"),
    ],
)
async def test_zeroconf_aborts_on_invalid_response(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    mdns_payload: dict[str, Any],
    side_effect: Exception,
) -> None:
    """Test zeroconf aborts with invalid_response on malformed API replies."""
    mock_client.get_device_info.side_effect = side_effect
    discovery = _make_zeroconf_info(mdns_payload)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery,
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "invalid_response"


async def test_zeroconf_without_mac_property(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    mdns_payload: dict[str, Any],
) -> None:
    """Test zeroconf succeeds cleanly when TXT properties omit MAC."""
    payload_no_mac = {
        **mdns_payload,
        "properties": {
            key: value
            for key, value in mdns_payload["properties"].items()
            if key != "mac"
        },
    }
    discovery = _make_zeroconf_info(payload_no_mac)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_ZEROCONF},
        data=discovery,
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"

    with patch(
        "custom_components.daikin_one_local_api.async_setup_entry", return_value=True
    ):
        result2 = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["data"] == {CONF_HOST: TEST_HOST, CONF_PORT: TEST_PORT}
    assert result2["result"].unique_id is None


def _make_dhcp_info(
    *,
    ip: str = TEST_HOST,
    hostname: str = "daikinone-thermostat-005301",
    macaddress: str = "00005e005301",
) -> DhcpServiceInfo:
    return DhcpServiceInfo(ip=ip, hostname=hostname, macaddress=macaddress)


async def test_dhcp_flow_success(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test DHCP discovery confirms and creates entry with normalized MAC unique_id."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_DHCP},
        data=_make_dhcp_info(),
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"

    with patch(
        "custom_components.daikin_one_local_api.async_setup_entry", return_value=True
    ):
        result2 = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert result2["title"] == "Thermostat"
    assert result2["data"] == {
        CONF_HOST: TEST_HOST,
        CONF_PORT: DEFAULT_PORT,
        CONF_MAC: TEST_MAC,
    }
    assert result2["result"].unique_id == TEST_MAC


async def test_dhcp_updates_ip_on_existing_unique_id(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test DHCP updates host when an existing thermostat receives a new IP."""
    existing = MockConfigEntry(
        domain=DOMAIN,
        unique_id=TEST_MAC,
        data={CONF_HOST: "192.0.2.99", CONF_PORT: DEFAULT_PORT, CONF_MAC: TEST_MAC},
    )
    existing.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_DHCP},
        data=_make_dhcp_info(ip="192.0.2.25"),
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert existing.data[CONF_HOST] == "192.0.2.25"


async def test_dhcp_aborts_if_manual_host_exists(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test DHCP aborts when a manual entry already exists for the same host."""
    existing = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT},
    )
    existing.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_DHCP},
        data=_make_dhcp_info(),
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_dhcp_aborts_when_local_api_disabled(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test DHCP silently aborts if thermostat Local API is disabled/unreachable."""
    mock_client.get_device_info.side_effect = DaikinConnectionError("refused")

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_DHCP},
        data=_make_dhcp_info(),
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


async def test_reconfigure_flow_success(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test reconfigure updates host and port and reloads the entry."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=TEST_MAC,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT, CONF_MAC: TEST_MAC},
    )
    entry.add_to_hass(hass)

    result = await entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"

    with patch(
        "custom_components.daikin_one_local_api.async_setup_entry", return_value=True
    ):
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "198.51.100.20:8080"},
        )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "reconfigure_successful"
    assert entry.data[CONF_HOST] == "198.51.100.20"
    assert entry.data[CONF_PORT] == 8080
    assert entry.data[CONF_MAC] == TEST_MAC


async def test_reconfigure_flow_conflict(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test reconfigure aborts if the new host matches another config entry."""
    entry1 = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.0.2.10", CONF_PORT: DEFAULT_PORT},
    )
    entry2 = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: "192.0.2.20", CONF_PORT: DEFAULT_PORT},
    )
    entry1.add_to_hass(hass)
    entry2.add_to_hass(hass)

    result = await entry1.start_reconfigure_flow(hass)
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: "192.0.2.20"},
    )

    assert result2["type"] is FlowResultType.ABORT
    assert result2["reason"] == "already_configured"


@pytest.mark.parametrize(
    ("host_input", "side_effect", "expected_error"),
    [
        ("http://198.51.100.20", None, "invalid_host"),
        ("198.51.100.20", DaikinConnectionError("refused"), "cannot_connect"),
        ("198.51.100.20", DaikinInvalidResponseError("bad json"), "invalid_response"),
        ("198.51.100.20", RuntimeError("boom"), "unknown"),
    ],
)
async def test_reconfigure_flow_errors(
    hass: HomeAssistant,
    mock_client: AsyncMock,
    host_input: str,
    side_effect: Exception | None,
    expected_error: str,
) -> None:
    """Test reconfigure maps validation and client errors to translated errors."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT},
    )
    entry.add_to_hass(hass)

    if side_effect is not None:
        mock_client.get_device_info.side_effect = side_effect

    result = await entry.start_reconfigure_flow(hass)
    result2 = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_HOST: host_input},
    )

    assert result2["type"] is FlowResultType.FORM
    assert result2["errors"] == {"base": expected_error}


async def test_options_flow_updates_scan_interval(
    hass: HomeAssistant,
    mock_client: AsyncMock,
) -> None:
    """Test post-setup options flow defaults to 30s and persists changes."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: TEST_HOST, CONF_PORT: DEFAULT_PORT},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.runtime_data.update_interval is not None
    assert entry.runtime_data.update_interval.total_seconds() == DEFAULT_SCAN_INTERVAL

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"

    result2 = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_SCAN_INTERVAL: 60},
    )
    await hass.async_block_till_done()

    assert result2["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SCAN_INTERVAL] == 60
    assert entry.runtime_data.update_interval is not None
    assert entry.runtime_data.update_interval.total_seconds() == 60
