"""Config and options flows for the Daikin One Local API integration."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from ipaddress import ip_address
from typing import Any

import probatio as vol
from aiodaikin_one_local import (
    DaikinAPIError,
    DaikinConnectionError,
    DaikinInvalidResponseError,
    DaikinOneLocalClient,
    DaikinValidationError,
    DeviceInfo,
    ThermostatInfo,
)
from homeassistant.components import zeroconf
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from zeroconf import DNSQuestionType, IPVersion, ServiceStateChange, Zeroconf
from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo

from .const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

_MDNS_SERVICE_TYPE = "_http._tcp.local."
_MDNS_SCAN_TIMEOUT = 2.5
_MDNS_REQUEST_TIMEOUT_MS = 2000
_CONF_DEVICE = "device"
_MANUAL_OPTION = "__manual__"


@dataclass(frozen=True, slots=True)
class _DiscoveredThermostat:
    """Thermostat discovered via on-demand mDNS scan during setup."""

    host: str
    port: int
    mac: str | None
    name: str
    model: str | None


def parse_host_port(value: str) -> tuple[str, int]:
    """Parse ``host`` or ``host:port`` (including IPv6) into ``(host, port)``."""
    raw = value.strip()
    if not raw or any(ch.isspace() for ch in raw) or "://" in raw or "/" in raw:
        raise DaikinValidationError("Invalid host or host:port format")

    host: str
    port: int = DEFAULT_PORT

    if raw.startswith("["):
        end_bracket = raw.find("]")
        if end_bracket == -1:
            raise DaikinValidationError("Unclosed IPv6 bracket in host")
        host = raw[1:end_bracket].strip()
        remainder = raw[end_bracket + 1 :]
        if remainder:
            if not remainder.startswith(":"):
                raise DaikinValidationError("Invalid characters after IPv6 host")
            port = _parse_port(remainder[1:])
    elif raw.count(":") == 1:
        host_part, port_part = raw.rsplit(":", 1)
        host = host_part.strip()
        port = _parse_port(port_part)
    else:
        # Plain hostname, IPv4, or unbracketed IPv6 address without port
        host = raw

    host = host.rstrip(".")
    if not host:
        raise DaikinValidationError("Host must not be empty")

    return host, port


def _parse_port(port_str: str) -> int:
    if not port_str.isdigit():
        raise DaikinValidationError(f"Port must be an integer, got {port_str!r}")
    port = int(port_str)
    if not (1 <= port <= 65535):
        raise DaikinValidationError(f"Port must be between 1 and 65535, got {port}")
    return port


def format_host_port(host: str, port: int) -> str:
    """Format host and port back into a single user-editable string."""
    if port == DEFAULT_PORT:
        return host
    if ":" in host and not host.startswith("["):
        return f"[{host}]:{port}"
    return f"{host}:{port}"


def _is_daikin_mdns_properties(props: dict[str, str | None]) -> bool:
    """Return True if decoded mDNS TXT properties identify a Daikin One thermostat."""
    normalized = {key.lower(): (val or "").lower() for key, val in props.items()}
    if "api_ver" not in normalized:
        return False
    return normalized.get("brand") == "dk" or normalized.get("model") in (
        "oneplus",
        "onetouch",
    )


async def _async_discover_thermostats(
    hass: HomeAssistant,
    timeout: float = _MDNS_SCAN_TIMEOUT,
) -> list[_DiscoveredThermostat]:
    """Run a brief active QU mDNS browse for Daikin One thermostats on the LAN."""
    if "zeroconf" not in hass.config.components:
        return []

    try:
        aiozc = await zeroconf.async_get_async_instance(hass)
    except Exception:
        _LOGGER.debug("Zeroconf unavailable for active discovery", exc_info=True)
        return []

    zc = aiozc.zeroconf
    seen_names: set[str] = set()

    def _on_service_state_change(
        zeroconf: Zeroconf,
        service_type: str,
        name: str,
        state_change: ServiceStateChange,
    ) -> None:
        if state_change is not ServiceStateChange.Removed:
            seen_names.add(name)

    # DNSQuestionType.QU requests unicast replies directly to Home Assistant,
    # avoiding Wi-Fi multicast drops that can leave _http._tcp.local. unresolved.
    browser = AsyncServiceBrowser(
        zc,
        _MDNS_SERVICE_TYPE,
        handlers=[_on_service_state_change],
        question_type=DNSQuestionType.QU,
    )
    try:
        await asyncio.sleep(timeout)
    finally:
        await browser.async_cancel()

    if not seen_names:
        return []

    async def _resolve(service_name: str) -> _DiscoveredThermostat | None:
        info = AsyncServiceInfo(_MDNS_SERVICE_TYPE, service_name)
        if not info.load_from_cache(zc) or not info.decoded_properties:
            await info.async_request(
                zc,
                timeout=_MDNS_REQUEST_TIMEOUT_MS,
                question_type=DNSQuestionType.QU,
            )
        props = info.decoded_properties
        if not _is_daikin_mdns_properties(props):
            return None

        host: str | None = None
        for addr_str in info.parsed_addresses(IPVersion.All):
            addr = ip_address(addr_str)
            if not addr.is_link_local and not addr.is_unspecified:
                host = addr_str
                break
        if host is None:
            return None

        normalized = {key.lower(): val for key, val in props.items()}
        raw_mac = normalized.get("mac")
        mac = format_mac(raw_mac) if isinstance(raw_mac, str) and raw_mac else None
        instance_name = service_name.removesuffix(f".{_MDNS_SERVICE_TYPE}")
        return _DiscoveredThermostat(
            host=host,
            port=info.port or DEFAULT_PORT,
            mac=mac,
            name=instance_name or host,
            model=normalized.get("model"),
        )

    results = await asyncio.gather(
        *(_resolve(name) for name in sorted(seen_names)),
        return_exceptions=True,
    )

    discovered: list[_DiscoveredThermostat] = []
    seen_keys: set[str] = set()
    for item in results:
        if not isinstance(item, _DiscoveredThermostat):
            continue
        dedup_key = item.mac or format_host_port(item.host, item.port)
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)
        discovered.append(item)
    return discovered


async def _async_validate_host(
    hass: HomeAssistant,
    host: str,
    port: int,
) -> tuple[DeviceInfo, ThermostatInfo]:
    """Validate connectivity to a Daikin One thermostat and return metadata/state."""
    session = async_get_clientsession(hass)
    client = DaikinOneLocalClient(host=host, port=port, session=session)
    device_info = await client.get_device_info()
    info = await client.get_info()
    return device_info, info


class DaikinOneLocalConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Daikin One Local API."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovered_host: str | None = None
        self._discovered_port: int = DEFAULT_PORT
        self._discovered_mac: str | None = None
        self._discovered_name: str | None = None
        self._discovered_model: str | None = None
        self._discovered_devices: dict[str, _DiscoveredThermostat] = {}

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> OptionsFlowWithReload:
        """Return the options flow handler."""
        return DaikinOneLocalOptionsFlow()

    def _is_already_configured(self, device: _DiscoveredThermostat) -> bool:
        """Return True if a discovered thermostat matches an existing config entry."""
        for entry in self._async_current_entries():
            if device.mac is not None and entry.unique_id == device.mac:
                return True
            if (
                entry.data.get(CONF_HOST) == device.host
                and entry.data.get(CONF_PORT, DEFAULT_PORT) == device.port
            ):
                return True
        return False

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle user-initiated setup with active mDNS discovery + manual fallback."""
        errors: dict[str, str] = {}

        if user_input is not None:
            selected = user_input[_CONF_DEVICE]
            if selected == _MANUAL_OPTION:
                return await self.async_step_manual()

            device = self._discovered_devices.get(selected)
            if device is None:
                return await self.async_step_manual()

            if device.mac is not None:
                await self.async_set_unique_id(device.mac)
                self._abort_if_unique_id_configured(
                    updates={CONF_HOST: device.host, CONF_PORT: device.port}
                )
            self._async_abort_entries_match(
                {CONF_HOST: device.host, CONF_PORT: device.port}
            )

            try:
                _device_info, info = await _async_validate_host(
                    self.hass, device.host, device.port
                )
            except DaikinValidationError:
                errors["base"] = "invalid_host"
            except DaikinConnectionError:
                errors["base"] = "cannot_connect"
            except DaikinInvalidResponseError, DaikinAPIError:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error validating Daikin One thermostat")
                errors["base"] = "unknown"
            else:
                data: dict[str, Any] = {
                    CONF_HOST: device.host,
                    CONF_PORT: device.port,
                }
                if device.mac is not None:
                    data[CONF_MAC] = device.mac
                return self.async_create_entry(
                    title=info.name or device.name,
                    data=data,
                )
        else:
            discovered = await _async_discover_thermostats(self.hass)
            self._discovered_devices = {
                (d.mac or format_host_port(d.host, d.port)): d
                for d in discovered
                if not self._is_already_configured(d)
            }
            if not self._discovered_devices:
                return await self.async_step_manual()

        options: list[SelectOptionDict] = []
        for key, device in self._discovered_devices.items():
            host_display = format_host_port(device.host, device.port)
            model_part = f"{device.model} — " if device.model else ""
            options.append(
                SelectOptionDict(
                    value=key,
                    label=f"{device.name} ({model_part}{host_display})",
                )
            )
        options.append(
            SelectOptionDict(
                value=_MANUAL_OPTION,
                label="Enter IP address or hostname manually",
            )
        )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(_CONF_DEVICE, default=options[0]["value"]): (
                        SelectSelector(
                            SelectSelectorConfig(
                                options=options,
                                mode=SelectSelectorMode.DROPDOWN,
                            )
                        )
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_manual(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle manual host/IP entry."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                host, port = parse_host_port(user_input[CONF_HOST])
            except DaikinValidationError:
                errors["base"] = "invalid_host"
            else:
                self._async_abort_entries_match({CONF_HOST: host, CONF_PORT: port})
                try:
                    _device_info, info = await _async_validate_host(
                        self.hass, host, port
                    )
                except DaikinValidationError:
                    errors["base"] = "invalid_host"
                except DaikinConnectionError:
                    errors["base"] = "cannot_connect"
                except DaikinInvalidResponseError, DaikinAPIError:
                    errors["base"] = "invalid_response"
                except Exception:
                    _LOGGER.exception("Unexpected error validating Daikin One host")
                    errors["base"] = "unknown"
                else:
                    return self.async_create_entry(
                        title=info.name or host,
                        data={
                            CONF_HOST: host,
                            CONF_PORT: port,
                        },
                    )

        default_host = user_input[CONF_HOST] if user_input else ""
        return self.async_show_form(
            step_id="manual",
            data_schema=vol.Schema(
                {vol.Required(CONF_HOST, default=default_host): str}
            ),
            errors=errors,
        )

    async def _async_handle_discovery(
        self,
        *,
        host: str,
        port: int,
        mac: str | None,
        fallback_name: str,
    ) -> ConfigFlowResult:
        """Validate a discovered thermostat and transition to confirmation."""
        if mac is not None:
            await self.async_set_unique_id(mac)
            self._abort_if_unique_id_configured(
                updates={CONF_HOST: host, CONF_PORT: port}
            )

        # Avoid duplicate discovery if the user already added this host manually
        self._async_abort_entries_match({CONF_HOST: host, CONF_PORT: port})

        try:
            device_info, info = await _async_validate_host(self.hass, host, port)
        except DaikinConnectionError:
            return self.async_abort(reason="cannot_connect")
        except DaikinInvalidResponseError, DaikinAPIError, DaikinValidationError:
            return self.async_abort(reason="invalid_response")

        self._discovered_host = host
        self._discovered_port = port
        self._discovered_mac = mac
        self._discovered_name = info.name or fallback_name
        self._discovered_model = device_info.model

        self.context["title_placeholders"] = {
            "name": self._discovered_name,
            "host": host,
        }

        return await self.async_step_discovery_confirm()

    async def async_step_zeroconf(
        self,
        discovery_info: ZeroconfServiceInfo,
    ) -> ConfigFlowResult:
        """Handle mDNS / Zeroconf discovery of a Daikin One thermostat."""
        # Local API v1 exposes MAC only in discovery metadata, not HTTP responses,
        # so zeroconf/DHCP provide the canonical MAC-based unique_id for IP tracking.
        raw_mac = discovery_info.properties.get("mac")
        mac = format_mac(raw_mac) if isinstance(raw_mac, str) and raw_mac else None
        return await self._async_handle_discovery(
            host=discovery_info.host,
            port=discovery_info.port or DEFAULT_PORT,
            mac=mac,
            fallback_name=discovery_info.name.split(".")[0],
        )

    async def async_step_dhcp(
        self,
        discovery_info: DhcpServiceInfo,
    ) -> ConfigFlowResult:
        """Handle DHCP discovery of a Daikin One thermostat."""
        mac = (
            format_mac(discovery_info.macaddress) if discovery_info.macaddress else None
        )
        return await self._async_handle_discovery(
            host=discovery_info.ip,
            port=DEFAULT_PORT,
            mac=mac,
            fallback_name=discovery_info.hostname or discovery_info.ip,
        )

    async def async_step_discovery_confirm(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Confirm adding a discovered Daikin One thermostat."""
        assert self._discovered_host is not None
        assert self._discovered_name is not None

        if user_input is not None:
            data: dict[str, Any] = {
                CONF_HOST: self._discovered_host,
                CONF_PORT: self._discovered_port,
            }
            if self._discovered_mac is not None:
                data[CONF_MAC] = self._discovered_mac
            return self.async_create_entry(
                title=self._discovered_name,
                data=data,
            )

        self._set_confirm_only()
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={
                "name": self._discovered_name,
                "model": self._discovered_model or "Daikin One",
                "host": format_host_port(self._discovered_host, self._discovered_port),
            },
        )

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Handle reconfiguring the thermostat host/port."""
        reconfigure_entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                host, port = parse_host_port(user_input[CONF_HOST])
            except DaikinValidationError:
                errors["base"] = "invalid_host"
            else:
                for entry in self._async_current_entries():
                    if (
                        entry.entry_id != reconfigure_entry.entry_id
                        and entry.data.get(CONF_HOST) == host
                        and entry.data.get(CONF_PORT, DEFAULT_PORT) == port
                    ):
                        return self.async_abort(reason="already_configured")

                try:
                    await _async_validate_host(self.hass, host, port)
                except DaikinValidationError:
                    errors["base"] = "invalid_host"
                except DaikinConnectionError:
                    errors["base"] = "cannot_connect"
                except DaikinInvalidResponseError, DaikinAPIError:
                    errors["base"] = "invalid_response"
                except Exception:
                    _LOGGER.exception("Unexpected error reconfiguring Daikin One host")
                    errors["base"] = "unknown"
                else:
                    return self.async_update_reload_and_abort(
                        reconfigure_entry,
                        data_updates={
                            CONF_HOST: host,
                            CONF_PORT: port,
                        },
                    )

        default_host = (
            user_input[CONF_HOST]
            if user_input
            else format_host_port(
                reconfigure_entry.data[CONF_HOST],
                reconfigure_entry.data.get(CONF_PORT, DEFAULT_PORT),
            )
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {vol.Required(CONF_HOST, default=default_host): str}
            ),
            errors=errors,
        )


class DaikinOneLocalOptionsFlow(OptionsFlowWithReload):
    """Handle post-setup options for Daikin One Local API."""

    async def async_step_init(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Manage integration options (polling interval)."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current_interval = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=current_interval,
                    ): vol.All(
                        vol.Coerce(int),
                        vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL),
                    ),
                }
            ),
        )
