# Brand Assets — Daikin One Local API

This document records the locations, technical specifications, and design intent of the integration's local brand assets so they can be easily reviewed or replaced in the future.

## Asset Locations

Home Assistant loads custom integration brand assets directly from `custom_components/daikin_one_local_api/brand/`:

| File | Dimensions | Purpose |
| --- | --- | --- |
| `custom_components/daikin_one_local_api/brand/icon.png` | `256×256` px (RGBA PNG, transparent background) | Compact square integration icon (integration cards, discovery tiles, sidebar lists). |
| `custom_components/daikin_one_local_api/brand/logo.png` | `512×192` px (RGBA PNG, transparent background) | Landscape integration logo (integration details page and Marketplace listing). |

Optional future additions supported by Home Assistant:
- `icon@2x.png` (`512×512`) and `logo@2x.png` (`1024×384`) for HiDPI displays.
- `dark_icon.png` / `dark_logo.png` if dark-mode contrast adjustments are desired.

## Design Intent & Trademark Boundaries

- **No Daikin IP / Trademarks:** Assets must not copy Daikin's corporate wordmark, triangle/emblem, or proprietary UI graphics.
- **Shared Hardware DNA (Dual-Tone Split + Tick Rail):** Abstractly unifies the Daikin One thermostat family (One Touch, One+, and One Lite) through clean architectural geometry:
  - **Two-tone enclosure:** Matte deep-black glass (`#0B0E14`) paired with a brushed silver/aluminum metallic surface (`#D8DDE4` → `#A8B1BE`) and a crisp outer rim so both assets read cleanly on light and dark Home Assistant themes.
  - **Vertical temperature tick rail:** Signature vertical tick scale with a subtle deadband band and glowing dual setpoint pills — cyan/sky-blue (`#22D3EE`) for cooling above warm red-orange (`#F97316`) for heating.
  - **`icon.png` (`256×256`):** Rounded-square portrait-split slab (matte black glass upper ~68% over a brushed silver lower chin, evoking One Touch & One Lite) with a minimalist abstract readout bar and the vertical dual-setpoint tick rail.
  - **`logo.png` (`512×192`):** Landscape split panel (evoking One+) — matte black glass left half with minimalist readout and vertical dual-setpoint tick rail, joined to a brushed silver right half featuring an abstract circular radial tick dial ring.

## Regenerating or Replacing Assets

To replace with custom-designed artwork, overwrite `icon.png` (`256×256`, transparent PNG, tightly trimmed) and `logo.png` (landscape, shortest side `128–256` px, transparent PNG, tightly trimmed).
