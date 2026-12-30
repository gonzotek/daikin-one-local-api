# Daikin One Local API for Home Assistant

A local-first Home Assistant Custom Integration (`daikin_one_local`) for Daikin One and compatible Amana smart thermostats using the official [Daikin One Local API](https://daikincomfort.com/dakin-one-local-api).

> **Status:** Early development (Phase 0 — architecture & documentation). No installable release is published yet. Track progress in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

## Overview

This integration communicates directly with your thermostats over your local area network (LAN)—no Daikin cloud account, API key, or internet access is required.

### Planned Capabilities
- **Automatic & Manual Discovery:** Discovers thermostats automatically via mDNS (`_http._tcp.local.`) or allows manual setup by IP address/hostname. Each thermostat is registered as its own device/config entry.
- **Full Local API v1.0 Support:**
  - **Climate (`climate`):** Indoor temperature and humidity, HVAC modes, heating/cooling setpoints, and fan modes where supported by the connected HVAC equipment.
  - **Telemetry & Diagnostics (`sensor`):** Read-only telemetry sensors and diagnostic metadata (API version, firmware).
  - **Thermostat Settings (`number` / `select`):** Writable device settings exposed by the `/settings` endpoint (such as setpoint delta and display units).
- **Built for Future API Expansion:** Features and entity platforms are gated on API version (`api_ver`) and capability detection so future Daikin Local API additions can be supported cleanly without breaking existing setups.
- **Clean Architecture:** Protocol I/O is isolated in a dedicated async Python client library (`aiodaikin-one-local`, planned on PyPI) that reuses Home Assistant's shared `aiohttp` session.

## Supported Hardware & Prerequisites

Per the Daikin One Local API v1.0 specification:
- **Supported:** Daikin One+, Daikin One Touch, and compatible Amana brand smart thermostats.
- **Not Supported (by Daikin Local API v1.0):** Goodman Smart Thermostats and Daikin One Lite.

### Enabling the Local API on Your Thermostat
The Local API is disabled by default. On each thermostat touchscreen, enable it via:

`Settings` → `Wi-Fi` → `Local API` → `ON`

## Installation (Upcoming)

Once released, this integration will be distributed via the **Home Assistant Marketplace** (following current [Home Assistant custom integration guidelines](https://contributors.home-assistant.io/core/integrations/create/)).

## Development & Contributing

- Project architecture, quality standards, and safety/security guardrails are documented in [AGENTS.md](AGENTS.md).
- Current milestones, open tasks, and explicit setup steps live in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md).

## License

Licensed under the **Apache License, Version 2.0**. See [LICENSE](LICENSE) for full terms.
