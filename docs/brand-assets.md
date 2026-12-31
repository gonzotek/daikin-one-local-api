# Brand Assets — Daikin One Local

This document records the locations, technical specifications, and design intent of the integration's local brand assets so they can be easily reviewed or replaced in the future.

## Asset Locations

Home Assistant loads custom integration brand assets directly from `custom_components/daikin_one_local/brand/`:

| File | Dimensions | Purpose |
| --- | --- | --- |
| `custom_components/daikin_one_local/brand/icon.png` | `256×256` px (RGBA PNG, transparent background) | Compact square integration icon (integration cards, discovery tiles, sidebar lists). |
| `custom_components/daikin_one_local/brand/logo.png` | `512×192` px (RGBA PNG, transparent background) | Landscape integration logo (integration details page and Marketplace listing). |

Optional future additions supported by Home Assistant:
- `icon@2x.png` (`512×512`) and `logo@2x.png` (`1024×384`) for HiDPI displays.
- `dark_icon.png` / `dark_logo.png` if dark-mode contrast adjustments are desired.

## Design Intent & Trademark Boundaries

- **No Daikin IP / Trademarks:** Assets must not copy Daikin's corporate wordmark, triangle/emblem, or proprietary UI graphics.
- **Silhouette:** Horizontal/rectangular wall-mounted smart thermostat body with subtle rounded corners and a dark glass bezel, evoking the rectangular form factor of wall-panel smart thermostats (such as One+ / One Touch) while remaining visually distinct from circular (Nest) or tall rounded-square pebble (Ecobee) thermostats.
- **Visual Language ("Local Smart Thermostat Control"):**
  - Deep slate/charcoal rectangular enclosure (`#1E293B` body, `#0F172A` recessed screen, `#334155` subtle bezel highlight).
  - Top accent status bar in cool-to-warm climate gradient (`#0EA5E9` sky blue → `#F97316` warm amber) signaling dual heating/cooling control.
  - Minimal geometric dial/bar + local LAN signal arcs on the screen to evoke local-only smart climate control without trademarked text or copyrighted UI elements.
  - Landscape `logo.png` pairs the rectangular thermostat mark with clean geometric local-control wave bars / status indicator on the right so it reads well on both light and dark Home Assistant themes.

## Regenerating or Replacing Assets

To replace with custom-designed artwork, overwrite `icon.png` (`256×256`, transparent PNG, tightly trimmed) and `logo.png` (landscape, shortest side `128–256` px, transparent PNG, tightly trimmed).
