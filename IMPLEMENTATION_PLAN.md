# Implementation Plan — Daikin One Local API

> **Maintenance Protocol (Required for Every Session)**
> 1. Update checkboxes (`[ ]` → `[/]` in progress → `[x]` done) as work progresses.
> 2. Add newly discovered requirements, protocol quirks, or follow-up tasks directly to the appropriate phase.
> 3. **Explicit Human Steps:** Any step requiring the human to act (pushing commits/tags to remote, creating/linking repos, enabling thermostat settings, capturing live LAN output, installing tools, managing PyPI/GitHub releases) **must** be marked `[Human Action]` and accompanied by clear, complete, step-by-step instructions explaining what to do, how to do it, and what to report back.
> 4. **Git & Versioning Policy:** Agents may commit verified changes locally, but **never push to remote**. Releases use CalVer `YYYY.M.N` (year.month.releaseInteger, e.g., `2026.12.1`, `2026.12.2`, `2027.1.1`) via [scripts/release.sh](scripts/release.sh).

**Last Updated:** 2027-01-01  
**Current Phase:** Phase 5 (Testing, CI, Quality Scale & Marketplace Release) — Automated Work Complete; Ready for Human Live Testing & Release

---

## Phase 0: Research & Project Foundation

- [x] Research Home Assistant Marketplace custom integration requirements (`custom_components/<domain>/`, `manifest.json`, `hacs.json`, `brand/`, `pytest-homeassistant-custom-component`).
- [x] Research Daikin One Local API v1.0 overview (mDNS `_http._tcp.local.`, `GET /`, `GET /query/info`, `POST /control`, `POST /settings`, form-urlencoded POSTs, Celsius °C).
- [x] Align on architecture & scope (`daikin_one_local_api` — renamed from `daikin_one_local` to avoid collision, separate PyPI client `aiodaikin-one-local`, 1 config entry per thermostat, full v1.0 coverage, Gold/Platinum target, Apache 2.0).
- [x] Create [AGENTS.md](AGENTS.md) with project plan, human-action protocol, and safety/security guardrails.
- [x] Create [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) living roadmap.
- [x] Update [README.md](README.md) with project overview, prerequisites, and architecture.
- [x] Create [LICENSE](LICENSE) (Apache License 2.0, `Copyright 2026 A. Cassidy Napoli`).
- [x] Create [scripts/release.sh](scripts/release.sh) for `YYYY.M.N` CalVer release tagging (local commit + tag only; prints push commands for human).
- [x] **[Human Action] Push Phase 0 commits to GitHub** once reviewed (`git push origin main`).

---

## Phase 1: Protocol Verification & Sanitized Fixtures

Goal: Confirm the exact v1.0 JSON schemas, field names, enum values, mDNS TXT records, and error responses from real Daikin One hardware before writing the client library.

- [x] **[Human Action] Enable Local API on physical Daikin One thermostat(s):**
  1. On the thermostat touchscreen, navigate to **Settings → Wi-Fi → Local API** and toggle it **ON**.
  2. Confirm the thermostat is on the same LAN/VLAN as your development machine (mDNS does not cross subnets without an mDNS reflector).
- [x] **[Human Action] Capture mDNS advertisement & `GET` responses for fixture creation:**
  1. On macOS, discover the thermostat(s) via mDNS:
     ```bash
     dns-sd -B _http._tcp local
     ```
     Press `Ctrl+C` once the thermostat name(s) appear, then inspect a service instance (replace `<InstanceName>` with the name shown):
     ```bash
     dns-sd -L "<InstanceName>" _http._tcp local
     ```
  2. Query the two read-only endpoints (replace `<THERMOSTAT_IP>` with the thermostat's local IP):
     ```bash
     curl -i "http://<THERMOSTAT_IP>/"
     curl -i "http://<THERMOSTAT_IP>/query/info"
     ```
  3. Paste the outputs into the chat (or save locally outside git) so we can analyze every field and produce **sanitized** fixtures using RFC 5737 IPs (`192.0.2.10`), dummy MACs (`00:00:5E:00:53:01`), and placeholder serials/hostnames.
- [x] **[Human Action] Verify exact `POST /control` and `POST /settings` behavior & error responses** (safe no-op + invalid-param probes against live thermostat, cross-checked with Daikin One Local API v1.0 spec — confirmed HTTP `200 OK` empty body on success and HTTP `200 OK` JSON `{"error":true,"reason":"..."}` on validation errors).
- [x] Document the verified v1.0 protocol contract ([docs/protocol-v1.md](docs/protocol-v1.md)) and commit sanitized fixtures ([tests/fixtures/](tests/fixtures/)) using RFC 5737/7042 placeholders for use by `aiodaikin-one-local` and `daikin_one_local_api`.

---

## Phase 2: Standalone PyPI Client Library (`aiodaikin-one-local`)

Goal: Build a clean, strictly typed, async Python library with zero Home Assistant dependencies so I/O is cleanly separated from day one.

- [x] **[Human Action] Create & link the standalone client repository (when ready to start Phase 2):**
  1. On GitHub, create a new public repository named `aiodaikin-one-local` under `gonzotek` (Apache 2.0 license, or empty repo so we can initialize it cleanly).
  2. Clone it locally alongside this repo (e.g., `/Users/cassidy/github/aiodaikin-one-local`) and verify `git remote -v` points to `git@github.com-gonzotek:gonzotek/aiodaikin-one-local.git`.
  3. Add `/Users/cassidy/github/aiodaikin-one-local` to this Antigravity workspace (or open it in a dedicated session) so the agent can edit it directly.
  4. *(Optional, for publishing later)* Set up a PyPI account + Trusted Publisher (GitHub Actions OIDC) for `aiodaikin-one-local` so releases publish without storing long-lived API tokens.
- [x] Scaffold `aiodaikin-one-local` (`pyproject.toml`, `src/aiodaikin_one_local/`, `tests/`, `ruff`, `mypy`, `pytest`, GitHub Actions CI).
- [x] Implement async client accepting an injected `aiohttp.ClientSession` (with optional context-managed session for standalone CLI/script use).
- [x] Implement typed data models for `GET /` (device/API info) and `GET /query/info` (thermostat telemetry/state) with safe handling of unknown/future fields.
- [x] Implement capability detection keyed on `api_ver`, `model`, `type`, and payload fields (ready for future `api_ver >= 2` adapters).
- [x] Implement `POST /control` and `POST /settings` with `application/x-www-form-urlencoded` encoding, input validation, HTTP `200 OK` `{"error":true,"reason":"..."}` error-envelope parsing, and typed exception hierarchy (`DaikinLocalError`, `DaikinAPIError`, `DaikinConnectionError`, `DaikinTimeoutError`, `DaikinInvalidResponseError`).
- [x] Write comprehensive unit tests using sanitized fixtures from Phase 1 (`aioresponses` or `pytest-aiohttp`).
- [x] **[Human Action] Tag & publish `aiodaikin-one-local` initial `2026.12.1` release to PyPI** — published at `https://pypi.org/project/aiodaikin-one-local/2026.12.1/`.

---

## Phase 3: Home Assistant Custom Integration Core & Discovery

Goal: Build the `custom_components/daikin_one_local_api/` foundation meeting Home Assistant Marketplace and Bronze/Silver/Gold structural requirements.

- [x] **[Human Action] Approve local Python dev environment setup (when ready to run HA tests locally):**
  - Approved and created project-local `.venv/` (Python 3.14) with `pytest-homeassistant` (official replacement for deprecated `pytest-homeassistant-custom-component`), `ruff`, `mypy`, and `aiodaikin-one-local==2026.12.1`.
- [x] Create `custom_components/daikin_one_local_api/` structure, `manifest.json` (with `version`, `issue_tracker`, `categories: ["climate"]`, `zeroconf`, `requirements: ["aiodaikin-one-local==2026.12.1"]`), and root `hacs.json`.
- [x] Add `brand/icon.png` and `brand/logo.png` (original, trademark-safe dual-tone black glass + brushed silver artwork with vertical tick rail & radial dial; documented in [docs/brand-assets.md](docs/brand-assets.md)).
- [x] Implement `config_flow.py`:
  - `async_step_zeroconf` + confirmation step (matching Daikin mDNS records and validating via `GET /` + `GET /query/info`).
  - `async_step_user` for manual `host` or `host:port` entry (IPv4, hostname, `.local`, and IPv6).
  - Unique ID assignment & deduplication (one Config Entry per thermostat, `integration_type: "device"`, DHCP IP auto-update on MAC match).
  - `async_step_reconfigure` for updating host/port if a thermostat's address changes.
  - Post-setup `OptionsFlowWithReload` for configurable polling interval (`scan_interval`, default `30s`, range `10–300s`).
- [x] Implement `coordinator.py` (`DataUpdateCoordinator` with `30s` default polling interval, `_async_setup` static metadata fetch, `UpdateFailed` handling, and availability tracking) and `entity.py` (shared `CoordinatorEntity` base + `DeviceInfo`).
- [x] Implement `diagnostics.py` with `TO_REDACT` stripping host/IP, MAC, serial, and unique identifiers.
- [x] Add `strings.json` and `translations/en.json` for config flow, options flow, errors, and abort messages.

---

## Phase 4: Entity Platforms (Full Daikin One Local API v1.0 Coverage)

Goal: Expose all supported v1.0 capabilities cleanly across Home Assistant platforms, gated by device capability detection.

- [x] **`climate.py`**:
  - Map Daikin HVAC modes to HA `HVACMode` (`OFF`, `HEAT`, `COOL`, `HEAT_COOL`, plus `FAN_ONLY`/`DRY` only when device reports support, and `EMERGENCY_HEAT` read fallback to `HEAT`).
  - Map current temperature, indoor humidity, target temperature / target high & low setpoints (`UnitOfTemperature.CELSIUS` native unit, automatic HA °F/°C conversion and precision, respecting thermostat deadband/delta and mode-aware min/max bounds).
  - Map all 8 `EquipmentState` values to `HVACAction` (including `IDLE` + `OFF` → `HVACAction.OFF`).
  - Support fan modes (`auto`, `on`, `schedule`) gated on `capabilities.supports_fan_control`.
  - Translate API/validation errors into `HomeAssistantError` / `ServiceValidationError` with translated messages; trigger coordinator refresh after writes.
- [x] **`sensor.py`**:
  - Expose read-only telemetry & operational sensors (`temperature`, `humidity` gated on `supports_humidity`, and `equipment_state` enum).
  - Expose `api_version` diagnostic sensor (`EntityCategory.DIAGNOSTIC`, disabled by default; firmware version exposed via `DeviceInfo.sw_version`).
- [x] **`number.py` & `select.py`** (`/settings` endpoint):
  - Expose writable device settings as `EntityCategory.CONFIG` entities (`setpoint_delta` as `NumberDeviceClass.TEMPERATURE_DELTA` `number`, `temp_units` as `select`), gated on `capabilities.supports_settings`.

---

## Phase 5: Testing, CI, Quality Scale & Marketplace Release

Goal: Achieve Gold/Platinum quality discipline, green CI, live validation, and publication to the Home Assistant Marketplace.

- [x] Write full `pytest-homeassistant` test suite:
  - Config flow (user, zeroconf, already_configured, cannot_connect, invalid_response, reconfigure, options).
  - Coordinator polling, transient errors, recovery, and entity availability.
  - `climate`, `sensor`, `number`, and `select` entity state & service calls.
  - Diagnostics output and PII redaction verification, plus `strings.json` ↔ `translations/en.json` sync check.
- [x] Add GitHub Actions workflows:
  - `pytest` + `ruff` + `mypy` (strict) on Python 3.14 (`.github/workflows/ci.yml`).
  - `hassfest` validation (`.github/workflows/hassfest.yml`).
  - HACS / Marketplace validation with zero ignores (`.github/workflows/hacs.yml`).
- [x] Update `hacs.json` (remove deprecated `render_readme`), `manifest.json` (`categories`, `dhcp`, `after_dependencies`), `pyproject.toml` (Python 3.14 + PEP 735 `[dependency-groups]`), `LICENSE` (verbatim Apache-2.0), `README.md` (Marketplace-ready with exclusion tags), and `AGENTS.md`.
- [x] Add 3-layer discovery (active `QU` mDNS scan in `async_step_user` for 1-click Marketplace install + background `dhcp` and `zeroconf` discovery) and automatic `°F`/`°C` unit matching for the `setpoint_delta` deadband number entity.
- [x] Rename integration domain to `daikin_one_local_api` ("Daikin One Local API") to avoid third-party domain collision and redesign `brand/icon.png` & `brand/logo.png` to abstractly reflect the Daikin One hardware family (One Touch, One+, One Lite).
- [ ] **[Human Action] Test manually on a live Home Assistant instance:**
  1. Copy `custom_components/daikin_one_local_api/` into your Home Assistant `<config>/custom_components/` directory (removing any prior `daikin_one_local/` test folder) and restart Home Assistant.
  2. Verify mDNS auto-discovery appears in **Settings → Devices & Services**, complete setup, and test reading state + changing mode/setpoints/settings.
  3. Export diagnostics from the device page and confirm all sensitive fields are redacted.
- [ ] **[Human Action] Cut & publish initial `YYYY.M.N` GitHub Release & submit to Marketplace:**
  1. Run `./scripts/release.sh --dry-run` to preview the next `YYYY.M.N` version (e.g., `2026.12.1` or `2027.1.1`), then run `./scripts/release.sh` to update `manifest.json`, commit locally, and create the annotated local git tag.
  2. Review the release commit (`git show --stat HEAD`) and push the branch and tag to GitHub:
     ```bash
     git push origin main
     git push origin <version>
     ```
  3. Create and publish the GitHub Release for tag `<version>` on `gonzotek/daikin-one-local-api`.
  4. Submit a PR to `hacs/default` so the integration appears in Home Assistant's **Settings → Marketplace** catalog.

---

## Phase 6: Future Daikin Local API Expansion (Backlog)

- [ ] Collect community-contributed sanitized fixtures for additional equipment types (`P1P2` VRV/skyair, `S21` mini-split, conventional 24V, Amana/Goodman brand variants, `ONETOUCH`/`ONELITE` models) to expand and verify equipment-specific features (e.g., `FAN_ONLY`, `DRY`, `EM_HEAT`, fan speed modes).
- [ ] Monitor Daikin One Local API releases beyond v1.0 (`api_ver >= 2`).
- [ ] Add versioned protocol adapters in `aiodaikin-one-local` and corresponding HA entities when Daikin exposes additional features (e.g., schedules/away/hold presets, indoor air quality / AQ sensors, auxiliary/emergency heat, multi-zone support, or local push/SSE).
- [ ] Evaluate graduating the integration to Home Assistant Core once mature and widely tested.
