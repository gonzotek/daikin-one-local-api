"""Config and options flows for the Daikin One Local integration."""

from __future__ import annotations

import logging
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
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import (
    CONF_SCAN_INTERVAL,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)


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
    """Handle a config flow for Daikin One Local."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovered_host: str | None = None
        self._discovered_port: int = DEFAULT_PORT
        self._discovered_mac: str | None = None
        self._discovered_name: str | None = None
        self._discovered_model: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> OptionsFlowWithReload:
        """Return the options flow handler."""
        return DaikinOneLocalOptionsFlow()

    async def async_step_user(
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
            step_id="user",
            data_schema=vol.Schema(
                {vol.Required(CONF_HOST, default=default_host): str}
            ),
            errors=errors,
        )

    async def async_step_zeroconf(
        self,
        discovery_info: ZeroconfServiceInfo,
    ) -> ConfigFlowResult:
        """Handle mDNS / Zeroconf discovery of a Daikin One thermostat."""
        host = discovery_info.host
        port = discovery_info.port or DEFAULT_PORT
        # Local API v1 exposes MAC only in mDNS TXT records, not HTTP responses,
        # so zeroconf provides the canonical MAC-based unique_id for DHCP tracking.
        raw_mac = discovery_info.properties.get("mac")
        mac = format_mac(raw_mac) if isinstance(raw_mac, str) and raw_mac else None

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
        self._discovered_name = info.name or discovery_info.name.split(".")[0]
        self._discovered_model = device_info.model

        self.context["title_placeholders"] = {
            "name": self._discovered_name,
            "host": host,
        }

        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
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
            step_id="zeroconf_confirm",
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
    """Handle post-setup options for Daikin One Local."""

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
