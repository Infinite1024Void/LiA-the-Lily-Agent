# lia hmip — HmIP Namespace

> **Note:** You don't type these commands yourself. Just tell Claude what you want — Claude uses these tools automatically in the background. This page is the technical reference.

`lia hmip` bundles all HmIP-specific (HomeMatic IP) tools: diagnostics, button onboarding, RF health, heating hints, and schedule card management.

---

## Prerequisites

- `homematicip_local` integration active
- For `card`: `/config/www/` must be writable

---

## Subcommands Overview

| Subcommand | Purpose | Writes |
|---|---|---|
| `doctor` | Integration / runtime check | No |
| `buttons` | HmIP button onboarding wrapper | Yes |
| `rf-health` | RF / router / unavailable check | No |
| `heating` | Heating / schedule hints | No |
| `card` | Generate schedule card | Yes |

---

## lia hmip doctor

Checks the `homematicip_local` integration:
- Config entry present?
- Connection to CCU3 OK?
- Entities loaded?
- Runtime errors?

```bash
lia hmip doctor
```

---

## lia hmip buttons

Wrapper for HmIP button onboarding. Helps set up wall switches (HmIP-BSM, HmIP-KRCA, etc.) and generates matching automations.

```bash
lia hmip buttons
lia hmip buttons HmIP-BSM_Hallway
```

---

## lia hmip rf-health

RF health check for all HmIP devices:
- Find unavailable entities
- Check router mesh
- DutyCycle status (HmIP-RF only, not HmIPW)
- Signal quality

```bash
lia hmip rf-health
```

---

## lia hmip heating

Shows heating-specific hints for HmIP heating groups and schedules. For the actual card setup, see `lia heating card setup`.

```bash
lia hmip heating
lia hmip heating --schedules
```

---

## lia hmip card

Manages the HmIP schedule card (weekly schedule card):

```bash
lia hmip card list                # List all cards
lia hmip card resources           # Check card resources
lia hmip card room <ENTITY>       # Card for a room
lia hmip card overview            # Full overview
lia hmip card overview --json     # JSON output
```

---

## Distinction: lia hmip vs. lia heating

| | lia hmip | lia heating |
|---|---|---|
| Scope | HmIP hardware (RF, buttons, diagnostics) | Heating workflow (dashboard, cards) |
| `heating` | Hints about heating groups | Card setup + control |
| `card` | Card resource management | Dashboard setup |

Rule of thumb: `lia hmip` = hardware level, `lia heating` = application level.

---

*lily-agent · smarthomelily · GPL v3*
