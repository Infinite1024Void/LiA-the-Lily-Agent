# More Tools — Reference

> **Note:** You don't type these commands yourself. Just tell Claude what you need — Claude uses these tools automatically in the background. This page documents the technical reference.

Compact reference for all tools without a dedicated article.

---

## lia validate — YAML Validation

Checks a YAML file for HA conformity: syntax, anti-patterns, entity references.

```bash
lia validate /config/automations.yaml
lia validate /config/automations.yaml --json
```

Exit codes: 0 = OK, 1 = blocker, 2 = warning.

---

## lia impact — Entity Impact Analysis

Finds all places that reference an entity — mandatory before rename or delete.

```bash
lia impact binary_sensor.01_hallway_motion
lia impact device abcd1234
lia impact area LivingRoom
lia impact --orphan-check timer.bad
```

---

## lia scan — Room/Area Scan

Scans a room for hardware and suggests matching automations.

```bash
lia scan --area Hallway
lia scan --all
lia scan --area Bathroom --json
```

---

## lia query — HA API Queries

Read-only access to the HA Supervisor API.

```bash
lia query states [filter]
lia query state <entity_id>
lia query attr <entity_id>
lia query devices <class>
lia query search <pattern>
lia query domains
```

---

## lia learn — Save Insights

Saves an insight to `/config/system-info.md` with automatic dating.

```bash
lia learn hardware   "01_Hallway: HmIP-SMI PIR, dead time 240s, ceiling"
lia learn design     "01_Hallway: L3 PIR, Grace 300s, hallway_normal"
lia learn workaround "Z2M: Re-enable permit-join after every update"
lia learn incident   "Kitchen Grace bug | FP2 stays on | AP-GR fix"
lia learn template   "L2 Washing machine: input_select + notify"
```

Types: `hardware`, `design`, `workaround`, `incident`, `template`.
Incidents are auto-dated.

---

## lia refcheck — Entity Reference Search

Finds all files that reference a specific entity.

```bash
lia refcheck input_boolean.fsm_01_flur_automatik
lia refcheck light.living_room_ceiling --json
```

---

## lia sensor-lookup — Sensor Datasheet

Looks up a sensor in the sensor KB.

```bash
lia sensor-lookup HmIP-SMI
lia sensor-lookup aqara
lia sensor-lookup --list
lia sensor-lookup --type pir
```

---

## lia energy-check — Energy Dashboard Validation

Validates energy dashboard sensors: `state_class`, `device_class`, `unit_of_measurement`.

```bash
lia energy-check scan               Check all sensors
lia energy-check scan --json        JSON output
lia energy-check help               Show help
```

---

## lia syntax-upgrade — Modernize YAML

Finds outdated YAML syntax: `platform` → `trigger`, `service` → `action`, `data_template` → `data`.

```bash
lia syntax-upgrade scan                     Scan (default, read-only)
lia syntax-upgrade scan --patches           Show patches
lia syntax-upgrade scan --fix               Apply patches
lia syntax-upgrade scan --json              JSON output
lia syntax-upgrade scan --include-blueprints  Include blueprints
```

---

## lia token — Token Tracking

Shows token usage and costs from the statusline hook.

```bash
lia token                  Last 7 days + monthly projection
lia token --today          Today only
lia token --month          Monthly view
lia token --all            Full history
lia token --sessions       Sessions with usage
lia token --json           JSON output
```

---

## lia migrate — Structure Diff

Checks install structure compatibility and assists path migration for upgrades.

```bash
lia migrate status         Show current status
lia migrate apply          Run migration
```

---

## lia hacs-audit — Custom Integration Audit

Checks all HACS integrations for updates and compatibility.

```bash
lia hacs-audit
lia hacs-audit --json
```

---

## lia diagnose — Automation Diagnostics

Shows trace, entity states, timer status, and trigger context of an automation.

```bash
lia diagnose automation.hallway_light
lia diagnose automation.hallway_light --json
```

---

## lia setup — Initial Setup

Guided setup on first start. Called automatically when `/config/.lily-agent/settings.json` is missing.

```bash
lia setup                  Interactive wizard
lia setup --readonly       Read-only mode (no write permissions)
lia setup --readwrite      Standard mode with write permissions
lia setup --monitoring     Set up monitoring package
```

Configures: Telegram token, system name, language, add-on monitoring.

---

## lia inventory — Entity Inventory

Lists all entities, devices, and areas from Home Assistant.

```bash
lia inventory                          All entities
lia inventory --short                  Compact (entity_id + state only)
lia inventory --area Hallway           Single room
lia inventory --domain climate         Single domain
lia inventory --search window          Free-text search
lia inventory --json                   JSON output
```

Alias: `lia collect`.

---

*lily-agent · smarthomelily · GPL v3*
