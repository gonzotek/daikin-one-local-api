# Daikin One Local API for Home Assistant

A local-first Home Assistant custom integration (`daikin_one_local_api`) for **Daikin One+**, **Daikin One Touch**, and compatible **Amana** smart thermostats using the official [Daikin One Local API](https://daikincomfort.com/dakin-one-local-api).

Communicates directly with your thermostats over your local area network (LAN)—no Daikin cloud account, API key, or internet access required.

<!-- ha-marketplace:exclude-start -->
## Installation

### Home Assistant Marketplace (Recommended)

[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=gonzotek&repository=daikin-one-local-api&category=integration)

1. Click the badge above (or open **Settings → Marketplace → ⋮ → Custom repositories**, add `https://github.com/gonzotek/daikin-one-local-api` with category **Integration**).
2. Install **Daikin One Local API** and restart Home Assistant.

### Manual Installation

1. Download the latest release archive from [GitHub Releases](https://github.com/gonzotek/daikin-one-local-api/releases).
2. Copy `custom_components/daikin_one_local_api/` into your Home Assistant `<config>/custom_components/` directory.
3. Restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Supported Hardware & Prerequisites

Per the Daikin One Local API v1.0 specification:
- **Supported:** Daikin One+, Daikin One Touch, and compatible Amana brand smart thermostats.
- **Not Supported (by Daikin Local API v1.0):** Goodman Smart Thermostats and Daikin One Lite.
- **Minimum Home Assistant Version:** `2026.11.0`

### Enable the Local API on Each Thermostat

The Local API is disabled by default. On each thermostat touchscreen, navigate to:

`Settings` → `Wi-Fi` → `Local API` → `ON`

Ensure your thermostat is on the same LAN/VLAN as Home Assistant (or that an mDNS reflector is configured for automatic discovery).

## Configuration

Each thermostat is configured as its own device entry:

- **Guided Setup (Marketplace Install / Add Integration):** Opening **Daikin One Local API** (either automatically right after installing from the Marketplace or via **Settings → Devices & Services → Add Integration**) scans your local network for Daikin One thermostats and lets you pick one from a dropdown—or choose **Enter IP address or hostname manually** (e.g., `192.0.2.10`, `thermostat.local`, or `192.0.2.10:8088`).
- **Background Auto-Discovery (DHCP & mDNS):** Enabled thermostats are also discovered automatically in the background via DHCP (`daikinone-*`) and mDNS (`_http._tcp.local.`) under **Settings → Devices & Services**. If a thermostat's IP changes via DHCP, its MAC-based unique ID updates the stored address automatically.
- **Reconfigure:** Use **⋮ → Reconfigure** on an existing thermostat entry to update its host or port without removing entities.
- **Options:** Use **Configure** on an existing entry to adjust the local polling interval (`10–300` seconds; default `30` seconds).

## Entities & Features

Features are gated dynamically based on the thermostat's reported `availableModes` and Local API capabilities:

| Platform | Entity | Category | Notes |
| --- | --- | --- | --- |
| `climate` | Thermostat | Primary | Indoor temperature & humidity, HVAC modes (`Off`, `Heat`, `Cool`, `Heat/Cool`, plus `Fan Only` / `Dry` when supported by equipment), active HVAC action, mode-aware setpoint bounds & Auto deadband, and fan modes (`Auto`, `On`, `Schedule`). |
| `sensor` | Indoor temperature | Primary | Native °C converted automatically to your Home Assistant unit system. |
| `sensor` | Indoor humidity | Primary | Relative humidity (`%`), created when supported by the thermostat. |
| `sensor` | Equipment state | Primary | Active equipment state (`cooling`, `overcooling`, `heating`, `fan`, `idle`, `waiting_to_cool`, `waiting_to_heat`, `aux_fan`). |
| `sensor` | Local API version | Diagnostic | Disabled by default; firmware version is shown on the Device Info card. |
| `number` | Setpoint deadband | Config | Minimum heat/cool separation in Auto mode (`POST /settings`); automatically matches your Home Assistant temperature unit (`°F` or `°C`). |
| `select` | Display temperature unit | Config | Thermostat touchscreen display unit (`Fahrenheit` / `Celsius`, `POST /settings`). |

## Privacy & Diagnostics

- **100% Local Polling:** All requests stay on your LAN via the standalone [`aiodaikin-one-local`](https://pypi.org/project/aiodaikin-one-local/) Python library using Home Assistant's shared `aiohttp` session.
- **Redacted Diagnostics:** Exporting diagnostics (**⋮ → Download diagnostics**) automatically redacts hostnames/IPs, MAC addresses, and unique identifiers.

## Troubleshooting

- **Thermostat not discovered automatically:** Verify **Settings → Wi-Fi → Local API** is **ON** and that Home Assistant and the thermostat share the same broadcast domain (or use Manual Setup with the thermostat's IP address).
- **Cannot connect / timeout:** Confirm no firewall or VLAN rule blocks TCP port `80` between Home Assistant and the thermostat.
- **Bugs & Feature Requests:** Open an issue on the [issue tracker](https://github.com/gonzotek/daikin-one-local-api/issues) and attach redacted diagnostics if relevant.

## Development & Contributing

- Architecture, quality standards, and guardrails: [AGENTS.md](AGENTS.md)
- Verified Daikin One Local API v1.0 protocol notes: [docs/protocol-v1.md](docs/protocol-v1.md)
- Roadmap & release checklist: [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)

## License

Licensed under the **Apache License, Version 2.0**. See [LICENSE](LICENSE) for full terms.
