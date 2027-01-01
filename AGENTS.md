# AGENTS.md — Daikin One Local API Home Assistant Integration

This document defines the architectural plan, development standards, human-in-the-loop protocol, and safety/security guardrails for the **Daikin One Local API** (`daikin_one_local_api`) Home Assistant Custom Integration.

All AI agents and human contributors must read and follow these rules in every session.

---

## 1. Project Overview & Architectural Decisions

- **Home Assistant Domain:** `daikin_one_local_api`
- **Display Name:** `Daikin One Local API`
- **Distribution Target:** Home Assistant Marketplace (formerly HACS), structured for future Home Assistant Core eligibility.
- **Protocol:** [Daikin One Local API](https://daikincomfort.com/dakin-one-local-api) (unauthenticated HTTP over LAN, mDNS `_http._tcp.local.`, JSON responses, `application/x-www-form-urlencoded` POST payloads, temperatures in °C).
- **Standalone API Client:** From day one, protocol I/O lives in a separate async PyPI library (`aiodaikin-one-local`), pinned in `manifest.json` under `requirements`. The integration injects Home Assistant's shared `aiohttp` session (`async_get_clientsession`).
- **Device Topology:** `integration_type: "device"` — **one Config Entry per thermostat**. Each thermostat is discovered independently via mDNS (`zeroconf`) or added manually by IP/hostname, with independent polling and availability tracking.
- **Entity Scope (v1.0):** Full coverage of Daikin One Local API v1.0:
  - `climate` — HVAC modes, heat/cool setpoints (with deadband/delta handling), indoor temperature/humidity, and fan mode where supported by equipment (`P1P2`/`S21`).
  - `sensor` — Read-only telemetry (indoor temperature, indoor humidity, and any additional status/outdoor telemetry exposed by `/query/info`) plus diagnostic entities (API version, firmware).
  - `number` / `select` — Configuration entities (`EntityCategory.CONFIG`) backed by `POST /settings` (e.g., setpoint delta, display temperature units).
- **Future-Proofing:** Daikin's Local API v1.0 is currently limited relative to the thermostat hardware. Gate all entity features and platforms on capability detection and `api_ver` from `GET /` and payload introspection so new endpoints/fields can be adopted cleanly without breaking existing users.

---

## 2. Human-in-the-Loop & Explicit Human Action Protocol

Agents must **never** assume the human knows unspoken setup steps or perform privileged/external actions silently. Whenever a task requires the human to act, the agent **must** provide:

1. **What needs to be done** (clear goal and why it is needed).
2. **Exact, complete step-by-step instructions** (exact commands, URLs, UI menus, repository names, settings, or file paths).
3. **Expected result / what to hand back** so the agent can verify and continue.

- **Git Operations Policy:**
  - **Local commits are agent-safe:** Agents may stage and commit changes locally (`git add`, `git commit`) with clear, focused commit messages once verified.
  - **Pushing to remote is always a `[Human Action]`:** Agents must **never** run `git push`, push tags, or publish GitHub/PyPI releases. Always leave commits/tags local and provide the exact push/release commands for the human to review and execute.

Examples of steps that require explicit human instructions:
- Pushing local commits or release tags to GitHub (`git push`), and creating/publishing GitHub Releases.
- Creating, initializing, and linking a separate local/remote GitHub repository (such as `aiodaikin-one-local`) and adding it to the active Antigravity workspace.
- Installing software, Python environments, or system packages outside the project directory.
- Enabling the Local API on physical thermostats (`Settings → Wi-Fi → Local API → ON`).
- Running LAN commands (`dns-sd`, `curl`) against physical thermostats to capture live API/mDNS samples, and confirming redaction before committing fixtures.
- Creating PyPI accounts/tokens, configuring GitHub secrets, publishing releases, or opening PRs to external repositories (e.g., `hacs/default`).

Every human-owned step in [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) must be explicitly tagged `[Human Action]` with complete instructions.

---

## 3. Home Assistant Marketplace & Quality Standards

Follow current Home Assistant custom integration best practices ([Create an integration](https://contributors.home-assistant.io/core/integrations/create/)) and progress toward **Home Assistant Gold/Platinum Quality Scale** standards:

### Target Repository Layout (Integration Repo)
```text
daikin-one-local-api/
├── custom_components/
│   └── daikin_one_local_api/
│       ├── __init__.py
│       ├── manifest.json
│       ├── config_flow.py
│       ├── const.py
│       ├── coordinator.py
│       ├── diagnostics.py
│       ├── entity.py
│       ├── climate.py
│       ├── sensor.py
│       ├── number.py
│       ├── select.py
│       ├── strings.json
│       ├── translations/
│       │   └── en.json
│       └── brand/
│           ├── icon.png
│           └── logo.png
├── tests/
├── scripts/
│   └── release.sh
├── hacs.json
├── AGENTS.md
├── IMPLEMENTATION_PLAN.md
├── LICENSE
└── README.md
```

### Manifest & Release Requirements
- `manifest.json` must include: `domain`, `name`, `codeowners`, `config_flow`, `documentation`, `integration_type`, `iot_class` (`local_polling`), `issue_tracker`, `categories` (e.g., `["climate.thermostats_heating", "climate.heat_pumps_air_conditioning"]`), `zeroconf`, `requirements`, and `version`.
- **Versioning Scheme (CalVer `YYYY.M.N`):** Use year-month-releaseInteger versioning with no leading zero on the month or release number (e.g., `2026.12.1`, `2026.12.2`, `2027.1.1`). During active development before a release, keep a dev marker (e.g., `0.0.0-dev`) or the prior release version until cutting a release.
- **Release Workflow:** Use [scripts/release.sh](scripts/release.sh) to transition from development builds to a proper release. The script computes (or validates) the next `YYYY.M.N` version, updates `manifest.json`, commits locally, creates an annotated git tag matching `manifest.json` `version` (required by Home Assistant Marketplace), and prints the exact `git push` / GitHub Release commands for the human to run.
- Root `hacs.json` provides Marketplace catalog metadata (`name`, minimum `homeassistant` version).
- Keep `manifest.json` keys alphabetically sorted (except `domain` and `name` first, per `hassfest`).

### Engineering & Verification Bar
- **Async & Session Reuse:** All I/O is async; reuse HA's `aiohttp.ClientSession` via `async_get_clientsession(hass)`.
- **Coordinator:** Centralize polling and error handling in a `DataUpdateCoordinator` subclass.
- **Typing & Linting:** Strict `mypy` type checking and `ruff` linting/formatting.
- **Testing:** `pytest-homeassistant` with mocked HTTP responses using sanitized fixtures; cover config flow (mDNS + manual + duplicate + error + reconfigure), coordinator updates/failures, all entity platforms, and diagnostics redaction.
- **CI (GitHub Actions):** Run `pytest`, `ruff`, `mypy`, `hassfest`, and HACS/Marketplace validation on PRs and pushes.

---

## 4. Safety & Security Guardrails

1. **Zero Secrets or Network PII in Git (Strict):**
   - Never commit API keys, tokens, passwords, `.env` files, real LAN IP addresses, real MAC addresses, device serial numbers, real `.local` hostnames, home Wi-Fi SSIDs, or raw unredacted network captures.
   - Use only synthetic values in tests, fixtures, and documentation:
     - IPs: RFC 5737 documentation ranges (`192.0.2.x`, `198.51.100.x`, `203.0.113.x`).
     - MACs: RFC 7042 documentation range (`00:00:5E:00:53:xx`).
     - Serials/IDs: obvious placeholders (e.g., `DAIKIN-TEST-0001`).
   - Implement `TO_REDACT` in `diagnostics.py` so user-exported diagnostics strip hostnames/IPs/serials/unique identifiers.
2. **System Isolation:**
   - Do **not** modify files outside the project workspace(s) or install system-wide software/packages unless explicitly requested and approved by the user.
3. **No Unsolicited Network Activity:**
   - Do **not** run LAN scans, mDNS probes, or HTTP requests against physical thermostats on the user's network without explicit user consent.
4. **Defensive Protocol Handling:**
   - Treat all thermostat HTTP responses as untrusted input: enforce timeouts, validate JSON structure and value types, handle partial/unknown fields gracefully (for forward compatibility), and raise typed exceptions (`UpdateFailed`, `ConfigEntryNotReady`, `HomeAssistantError`).
   - Guard setpoint writes against invalid temperatures or deadband violations before/during `POST /control`.
5. **Licensing:**
   - All code and documentation in this repository are licensed under the **Apache License 2.0** (see [LICENSE](LICENSE)). Do not copy GPL or incompatibly licensed code into this repository.

---

## 5. Living Plan & Session Discipline

- **Always consult [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)** at the start of each session to understand current progress.
- **Always update [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)** before ending a session whenever goals or tasks are added, started, modified, or completed.
- Keep local commits small, focused, and verified against automated checks once code exists. Never push to remote—hand off push commands to the human.
