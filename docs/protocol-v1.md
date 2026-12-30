# Daikin One Local API v1.0 — Verified Protocol Contract

This document records the verified wire protocol of the Daikin One Local API (`api_ver: 1`), confirmed against real hardware (`Daikin One+` / `ONEPLUS`, firmware `4.1.6`, communicating 24V unitary AC + gas furnace) and cross-checked with Daikin's Local API v1.0 specification.

All examples below use sanitized RFC 5737 / RFC 7042 placeholders (`192.0.2.10`, `00:00:5E:00:53:01`, `daikinone-thermostat-005301.local.`).

---

## 1. Discovery (mDNS / Zeroconf)

- **Service Type:** `_http._tcp.local.`
- **Port:** `80` (unauthenticated HTTP over LAN)
- **Instance Name:** User-configured thermostat name (e.g., `Thermostat`, `Living Room`). **Do not match on instance name alone.**
- **Hostname Pattern:** `daikinone-thermostat-<mac_last_6_hex>.local.` (e.g., `daikinone-thermostat-005301.local.`)
- **TXT Record Properties:**

| Key | Example Value | Notes |
| --- | --- | --- |
| `model` | `ONEPLUS` | Thermostat model identifier (e.g., `ONEPLUS`, `ONETOUCH`, `ONELITE`). |
| `brand` | `DK` | Brand code (`DK` for Daikin; Amana/Goodman variants may differ). |
| `type` | `residential` | Installation type (`residential` / `commercial`). |
| `mac` | `00:00:5e:00:53:01` | Lowercase colon-separated MAC address. **Present only in mDNS TXT, not in HTTP responses.** |
| `api_ver` | `1` | String integer API version. |
| `firmware` | `4.1.6` | Thermostat firmware version string. |

> **Unique ID Note:** Because `mac` is exposed only via mDNS TXT records and not by `GET /` or `GET /query/info`, zeroconf discovery provides a canonical MAC-based `unique_id`, while manual IP setup must handle the absence of `mac` cleanly (e.g., optional mDNS lookup or fallback identifier).

---

## 2. Read Endpoints

### `GET /`

Returns basic device and API metadata.

- **Status:** `200 OK`
- **Headers:** `content-type: application/json`
- **Body:**
  ```json
  {
    "api_ver": 1,
    "type": "residential",
    "model": "ONEPLUS",
    "brand": "DK",
    "firmware": "4.1.6"
  }
  ```

| Field | Type | Description |
| --- | --- | --- |
| `api_ver` | `int` | Local API protocol version (`1`). Gate future adapters on this field. |
| `type` | `str` | Device/installation type (e.g., `"residential"`). |
| `model` | `str` | Thermostat model (e.g., `"ONEPLUS"`). |
| `brand` | `str` | Brand code (e.g., `"DK"`). |
| `firmware` | `str` | Firmware version string. |

---

### `GET /query/info`

Returns current thermostat telemetry, setpoints, limits, and active equipment state.

- **Status:** `200 OK`
- **Headers:** `content-type: application/json`
- **Body:**
  ```json
  {
    "name": "Thermostat",
    "mode": 1,
    "availableModes": [0, 1, 2, 3],
    "state": 5,
    "fan": 0,
    "fanState": 0,
    "tempUnits": 0,
    "spaceTemp": 20.7,
    "heatSetpoint": 20.6,
    "coolSetpoint": 22.8,
    "coolSetpointMax": 26.7,
    "coolSetpointMin": 17.3,
    "heatSetpointMax": 25,
    "heatSetpointMin": 15.6,
    "setpointDelta": 1.7,
    "spaceHum": 42
  }
  ```

#### Field Reference

| Field | JSON Type | Unit / Semantics |
| --- | --- | --- |
| `name` | `str` | User-assigned thermostat name. |
| `mode` | `int` | Active HVAC mode enum (see below). |
| `availableModes` | `list[int]` | Supported `mode` values for the connected HVAC equipment. |
| `state` | `int` | Active equipment operational state enum (see below; **distinct from `mode`**). |
| `fan` | `int` | Configured fan mode enum (see below). |
| `fanState` | `int` | Active blower fan state (`0` = off, `1` = running). |
| `tempUnits` | `int` | Thermostat display unit (`0` = Fahrenheit, `1` = Celsius). |
| `spaceTemp` | `float \| int` | Indoor temperature in **°C** (always Celsius, even when `tempUnits == 0`). |
| `heatSetpoint` | `float \| int` | Target heat setpoint in **°C**. |
| `coolSetpoint` | `float \| int` | Target cool setpoint in **°C**. |
| `coolSetpointMax` | `float \| int` | Maximum allowed cool setpoint in **°C**. |
| `coolSetpointMin` | `float \| int` | Minimum allowed cool setpoint in **°C**. |
| `heatSetpointMax` | `float \| int` | Maximum allowed heat setpoint in **°C** (may serialize as JSON integer, e.g. `25`). |
| `heatSetpointMin` | `float \| int` | Minimum allowed heat setpoint in **°C**. |
| `setpointDelta` | `float \| int` | Minimum deadband gap between heat and cool setpoints in Auto mode, in **°C** (e.g., `1.7` ≈ 3 °F). |
| `spaceHum` | `int \| float` | Indoor relative humidity (%). |

#### Important Wire Quirks
- **Always Celsius:** All temperatures and `setpointDelta` are transmitted in °C on both `GET` and `POST`, regardless of `tempUnits` (which controls the thermostat touchscreen display only).
- **Mixed numeric types:** Whole-degree values may appear as JSON integers (`25`) while fractional values appear as floats (`20.7`). Parsers must coerce numeric fields to `float`.
- **Forward compatibility:** Clients must ignore unknown keys in `GET /` and `GET /query/info` so future firmware / `api_ver` additions do not break deserialization.

#### Enum Values

**`mode` & `availableModes`**
| Value | Meaning |
| --- | --- |
| `0` | Off |
| `1` | Heat |
| `2` | Cool |
| `3` | Auto (`HEAT_COOL`) |
| `4` | Emergency Heat (equipment-dependent) |
| `5` | Fan Only (equipment-dependent, e.g. `P1P2`/`S21`) |
| `6` | Dry (equipment-dependent, e.g. `P1P2`/`S21`) |

**`state` (Active Equipment State)**
| Value | Meaning |
| --- | --- |
| `1` | Cooling |
| `2` | Overcooling for dehumidification |
| `3` | Heating |
| `4` | Fan running |
| `5` | Idle |
| `6` | Waiting to cool |
| `7` | Waiting to heat |
| `8` | Auxiliary fan |

**`fan` (Fan Setting)**
| Value | Meaning |
| --- | --- |
| `0` | Auto / Off |
| `1` | Always On |
| `2` | Schedule |

**`tempUnits`**
| Value | Meaning |
| --- | --- |
| `0` | Fahrenheit (°F) display |
| `1` | Celsius (°C) display |

---

## 3. Write Endpoints

Both write endpoints accept `Content-Type: application/x-www-form-urlencoded`. All parameters are optional; omitted parameters retain their current values.

### Critical Response & Error Behavior (Hardware-Verified)

**Both successful writes and validation errors return `HTTP/1.1 200 OK`:**

- **Success:**
  ```http
  HTTP/1.1 200 OK
  content-type:
  content-length: 0
  ```
  Empty body (`content-length: 0`).

- **Validation / Application Error:**
  ```http
  HTTP/1.1 200 OK
  content-type: application/json
  content-length: 64

  {"error":true,"reason":"Mode not available for this thermostat"}
  ```
  Non-empty JSON body with `"error": true` and a human-readable `"reason"` string.

> **Client Requirement:** Never assume `HTTP 200` means a `POST` succeeded. Always inspect the response body: if non-empty JSON contains `"error": true`, raise a typed API error (`DaikinAPIError`) carrying `reason`. Still handle non-2xx HTTP statuses defensively as transport/protocol errors.

---

### `POST /control`

Modifies operational HVAC mode, fan setting, and/or setpoints.

- **Parameters (all optional):**
  - `mode`: integer (`0`–`6`, must be in `availableModes`)
  - `fan`: integer (`0`–`2`)
  - `heatSetpoint`: float in °C (within `[heatSetpointMin, heatSetpointMax]`)
  - `coolSetpoint`: float in °C (within `[coolSetpointMin, coolSetpointMax]`)
- **Deadband Constraint:** In Auto mode (`mode=3`), `coolSetpoint - heatSetpoint >= setpointDelta`. Clients should validate bounds and deadband before sending (and surface device `"reason"` errors if rejected).
- **Example:**
  ```text
  mode=1&heatSetpoint=20.6
  ```

---

### `POST /settings`

Modifies persistent thermostat configuration.

- **Parameters (all optional):**
  - `tempUnits`: integer (`0` = Fahrenheit display, `1` = Celsius display)
  - `setpointDelta`: float in °C (minimum heat/cool separation in Auto mode)
- **Example:**
  ```text
  tempUnits=0&setpointDelta=1.7
  ```

---

## 4. Sanitized Fixtures

Sanitized fixtures derived from real hardware captures live in [tests/fixtures/](../tests/fixtures/):
- `mdns_oneplus_v1.json` — mDNS TXT & service metadata
- `root_oneplus_v1.json` — `GET /` response
- `query_info_oneplus_v1.json` — `GET /query/info` response
- `error_control_invalid_mode.json` — `POST /control` HTTP 200 error envelope
- `error_settings_invalid_temp_units.json` — `POST /settings` HTTP 200 error envelope
