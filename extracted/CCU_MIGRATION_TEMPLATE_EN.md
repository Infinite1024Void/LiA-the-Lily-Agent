# CCU Migration — <SYSTEM_NAME>
<!-- v1.0 · <DATE> -->
<!-- Workflow reference: CCU_MIGRATION_WORKFLOW.md -->
<!-- Created by: lia ccu scan → report → this document -->

## Installation

| | |
|---|---|
| System | <SYSTEM_NAME> |
| CCU | CCU3 · Firmware <VERSION> |
| CCU IP | <CCU_IP> |
| HA Integration | homematicip_local |
| entry_id | `!secret <s>_entry_id` |

---

## Baseline

<!-- Copy from V-2 scan report -->

| Category | Count | Note |
|----------|-------|------|
| CCU programs | | |
| System variables | | |
| Direct links HmIP-RF | | stay in CCU |
| Heating groups | | stay in CCU (VirtualDevices) |

---

## V-1: HA Inventory

<!-- Before CCU scan: what is ALREADY running in HA? -->
<!-- Tool: bestandsaufnahme.py -->

**Existing automations:** <!-- count + relevant names -->

**Existing utility_meter:** <!-- yes/no, which ones -->

**Existing helpers:** <!-- input_boolean, input_number, timer -->

**configuration.yaml utility_meter: section:** <!-- present / not present -->

---

## V-3: Categorization

### Phase 1 — MIGRATE: User Programs

| # | CCU Prog ID | Program | HA Equivalent | Cat |
|---|-------------|---------|---------------|-----|
| 1 | | | | MIGRATE |
<!-- More rows from scan report -->

### Phase 2 — MIGRATE: Counter Programs

**Energy:**

| CCU Prog ID | Program | Device (HW Address) | Type |
|-------------|---------|---------------------|------|
| | | | |

**Weather:**

| CCU Prog ID | Program | Device (HW Address) | Type |
|-------------|---------|---------------------|------|
| | | | |

### ALREADY_IN_HA

<!-- Programs that HA already covers — just deactivate in CCU -->

| CCU Prog ID | Program | HA Equivalent |
|-------------|---------|---------------|
| | | |

### STAYS_CCU

<!-- Direct links, heating groups, hardware logic -->

| CCU Prog ID | Program | Reason |
|-------------|---------|--------|
| | | |

### OBSOLETE

<!-- Programs without function — deactivate directly -->

| CCU Prog ID | Program | Reason |
|-------------|---------|--------|
| | | |

### REVIEW

<!-- Unclear, manual analysis needed -->

| CCU Prog ID | Program | Question |
|-------------|---------|----------|
| | | |

**Gate V-3:** ⬜ All programs categorized, none unassessed.

---

## V-4: Entity Mapping

### Phase 1

| CCU Device | HW Address | Type | HA Entity ID | Verified |
|-----------|------------|------|-------------|----------|
| | | | | ⬜ |

### Phase 2 — Energy

| CCU Device | HW Address | Type | HA Entity ID | state_class | Verified |
|-----------|------------|------|-------------|-------------|----------|
| | | | `sensor.???_energy` | | ⬜ |

### Phase 2 — Weather

| CCU Device | HW Address | Type | HA Entity ID | state_class | Verified |
|-----------|------------|------|-------------|-------------|----------|
| | | | `sensor.???_rain_counter` | | ⬜ |
| | | | `sensor.???_sunshine_duration` | | ⬜ |

**Gate V-4:** ⬜ All entity IDs verified, no `???` remaining.

---

## I-2: HAHM Marker

<!-- Only sysvars that HA needs to write -->

| SysVar | Type | Phase | Status |
|--------|------|-------|--------|
| | | | ⬜ |

---

## P3-2: Obsolete Sysvars

<!-- Only delete after Phase 2 + 7 days stable -->

| Sysvar Group | Count | Delete After |
|-------------|-------|-------------|
| `svEnergyCounter_*` | | P2 + 7d |
| `svEnergyCounterOldVal_*` | | P2 + 7d |
| `svHmIPRainCounter*` | | P2 + 7d |
| `svHmIPSunshineCounter*` | | P2 + 7d |

---

## Read-Only Sysvars (optional)

<!-- Interesting sysvars as HA sensors, no HAHM needed -->

| SysVar | Interest |
|--------|----------|
| | |

---

## Direct Links

<!-- From scan report, no action needed -->

| Category | Count | Decision |
|----------|-------|----------|
| Button → Shutter | | CCU |
| Window contact → Thermostat | | CCU |
| Wall thermostat ↔ Radiator | | CCU |
| Internal device button → Actuator | | CCU |

---

## Artifacts

| File | Phase | Status |
|------|-------|--------|
| `<s>_migration_phase1_automations.yaml` | P1 | ⬜ |
| `<s>_migration_phase2_utility_meters.yaml` | P2 | ⬜ |
| `<s>_bestandsaufnahme.py` | V-1 | ⬜ |
| `<s>_phase2_entity_check.py` | P2-1 | ⬜ |

---

## Progress Tracker

```
Preparation
  ⬜ V-1  HA inventory
  ⬜ V-2  CCU scan
  ⬜ V-3  Categorization
  ⬜ V-4  Entity mapping verified
  ⬜ V-5  entry_id in secrets.yaml
  ── GATE V ──

Infrastructure
  ⬜ I-1  CCU firewall
  ⬜ I-2  HAHM marker
  ⬜ I-3  clear_cache + ha core restart
  ⬜ I-4  New entities verified
  ── GATE I ──

Phase 1 — User Programs
  ⬜ P1-1  YAML generated
  ⬜ P1-2  Entity IDs verified
  ⬜ P1-3  Backup automations.yaml
  ⬜ P1-4  Deploy + check + reload
  ⬜ P1-5  Functional test
  ⬜ P1-6  48h observation
  ⬜ P1-7  CCU programs deactivated (<IDs>)
  ── GATE P1 ──

Phase 2 — Counter Programs
  ⬜ P2-1  Entity IDs energy/weather verified
  ⬜ P2-2  utility_meter YAML ready
  ⬜ P2-3  Backup configuration.yaml
  ⬜ P2-4  Deploy + check + restart
  ⬜ P2-5  Entities visible
  ⬜ P2-6  Midnight reset checked
  ⬜ P2-7  48h observation
  ⬜ P2-8  CCU programs deactivated (<IDs>)
  ── GATE P2 ──

Phase 3 — Cleanup
  ⬜ P3-1  7 days stable
  ⬜ P3-2  Obsolete sysvars deleted
  ⬜ P3-3  Programs deleted
  ⬜ P3-4  system-info.md updated
  ⬜ P3-5  Scan report archived
  ── GATE P3 ──
```

---

## Specifics of This Installation

<!-- Everything that deviates from the standard workflow -->
<!-- e.g.: no Telegram, different heating logic, additional integrations -->

---

*CCU_MIGRATION_<SYSTEM_NAME>.md v1.0 · <DATE> · SmarthomeLily*
