# lia heating — Heating Tools

> **Note:** You don't type these commands yourself. Just tell Claude what you want — Claude uses these tools automatically in the background. This page is the technical reference.

`lia heating` manages HmIP weekly schedule cards and heating control. The command has two namespaces: `card` (dashboard + schedule card) and `control` (eTRV/FBH control, future).

---

## Prerequisites

- `homematicip_local` integration active
- At least one HmIP heating group configured
- For card setup: `/config/www/` must be writable

---

## Subcommands Overview

| Subcommand | Purpose | Writes |
|---|---|---|
| `card setup` | Complete card setup (scan, dashboard, room cards) | Yes |
| `card update` | Update card + dashboard | Yes |
| `card scan` | Scan heating groups (read-only) | No |
| `control` | Heating control (eTRV, FBH) — future | - |

---

## lia heating card setup

Sets up the complete weekly schedule dashboard:

1. Scans all HmIP heating groups via HA API
2. Creates dashboard YAML (`/config/dashboards/hmip-wochenprogramme/`)
3. Generates room cards for each heating group
4. Registers the custom card `lily-hmip-schedule-card.js` in `/config/www/`
5. Registers the dashboard in HA (WebSocket)

**Deterministic setup:** Result is always the same for the same heating groups. Re-running overwrites the existing configuration.

```bash
lia heating card setup
```

---

## lia heating card update

Updates existing card and dashboard without full re-setup. Useful after firmware updates or when new heating groups have been added.

```bash
lia heating card update
```

---

## lia heating card scan

Scans heating groups and shows the result — without writing files. Good for checking before setup.

```bash
lia heating card scan
```

---

## lia heating control (future)

Namespace for direct heating control (eTRV setpoints, FBH valves). Not yet implemented.

---

## Breaking Change v0.7.3

**Old:** `lia heating setup`
**New:** `lia heating card setup`

The old command no longer works. The rename reflects the new namespace structure (card vs. control).

---

## Technical Details

- Setup script: `lia_heating_card_setup.py` (Python, ~885 lines)
- Card: `lily-hmip-schedule-card.js` (Custom Lovelace Card)
- Dashboard: `/config/dashboards/hmip-wochenprogramme/`
- Dependency: `aiohttp` (for WebSocket registration)

---

*lily-agent · smarthomelily · GPL v3*
