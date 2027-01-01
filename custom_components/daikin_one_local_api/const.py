"""Constants for the Daikin One Local API integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "daikin_one_local_api"

DEFAULT_PORT: Final = 80
DEFAULT_SCAN_INTERVAL: Final = 30
MIN_SCAN_INTERVAL: Final = 10
MAX_SCAN_INTERVAL: Final = 300

CONF_SCAN_INTERVAL: Final = "scan_interval"

BRAND_NAMES: Final[dict[str, str]] = {
    "DK": "Daikin",
}
