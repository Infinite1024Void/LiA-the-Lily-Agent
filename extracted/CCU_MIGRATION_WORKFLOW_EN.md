# CCU → HA Migration Workflow
<!-- v2.0 · 2026-03-20 · Generic for all installations with homematicip_local -->
<!-- Replaces: LIA_CCU_MIGRATION_PLAYBOOK.md v1.0 + CCU_MIGRATION_WORKFLOW.md v1.0 -->
<!-- Load on: lia ccu scan / lia ccu migrate -->

## Goal

ReGa relief through gradual migration of CCU programs and system variables to HA.
The CCU remains as the hardware backbone (direct links, heating groups), but loses the logic load.

Installation-specific details (programs, devices, entity IDs, progress) → `CCU_MIGRATION_<INSTALLATION>.md`.

---

## Principles

| ID | Principle | Short Rule |
|----|-----------|------------|
| P-M1 | Scan first, migrate second | Never blindly port from CCU screenshots |
| P-M2 | Deactivate instead of delete | 48h observation → then delete |
| P-M3 | Direct links stay in CCU | Run without CCU processor, migration = degradation |
| P-M4 | Heating groups stay in CCU | VirtualDevices (INT000000x) = best heating control |
| P-M5 | HAHM marker before automations | Order: HAHM → clear_cache → restart → deploy |
| P-M6 | Always verify entity IDs | Never assume — always Developer Tools or query script |

---

## Overview

```
PREPARATION
  V-1  HA inventory
  V-2  CCU scan
  V-3  Comparison + categorization
  V-4  Entity mapping
  V-5  secrets.yaml + entry_id
  ── GATE V ──

INFRASTRUCTURE
  I-1  CCU firewall verified
  I-2  HAHM markers set
  I-3  clear_cache + ha core restart
  I-4  New entities verified
  ── GATE I ──

PHASE 1 — USER PROGRAMS
  P1-1  Generate YAML
  P1-2  Entity IDs verified (no placeholders)
  P1-3  Backup automations.yaml
  P1-4  Deploy + ha core check + reload
  P1-5  Functional test (trace)
  P1-6  48h observation
  P1-7  Deactivate CCU programs
  ── GATE P1 ──

PHASE 2 — COUNTER PROGRAMS
  P2-1  Energy/weather entity IDs verified
  P2-2  utility_meter YAML generated
  P2-3  Backup configuration.yaml
  P2-4  Deploy + ha core check + ha core restart (!)
  P2-5  utility_meter entities visible + value ≠ unknown
  P2-6  Wait for midnight → check daily reset
  P2-7  48h observation
  P2-8  Deactivate CCU counter programs
  ── GATE P2 ──

PHASE 3 — CLEANUP
  P3-1  7 days stable after P2
  P3-2  Delete obsolete sysvars in CCU
  P3-3  Delete deactivated CCU programs
  P3-4  Update system-info.md
  P3-5  Archive scan report
  ── GATE P3 ──
```

---

## Dependencies

```
V-1 ──┐
V-2 ──┼── V-3 ── V-4 ── V-5 ── GATE V
      │
I-1 ──┼── I-2 ── I-3 ── I-4 ── GATE I
      │                            │
      │                     ┌──────┘
      │                     ▼
      │              P1-1 ── P1-2 ── P1-3 ── P1-4 ── P1-5 ── P1-6 ── P1-7 ── GATE P1
      │                                                                           │
      │                                                                    ┌──────┘
      │                                                                    ▼
      │                                                  P2-1 ── ... ── P2-8 ── GATE P2
      │                                                                            │
      │                                                                     ┌──────┘
      │                                                                     ▼
      │                                                       P3-1 ── ... ── GATE P3
```

V-1 and V-2 can run in parallel. Phase 1 and 2 are sequential (Phase 2 requires restart).

---

## PREPARATION

### V-1: HA Inventory

**What:** Understand what is ALREADY running in HA before touching the CCU.

**Check:**
- All existing automations
- Existing utility_meter entities
- Energy sensors (device_class=energy)
- Rain/sunshine sensors
- `configuration.yaml`: does `utility_meter:` already exist?
- Existing input_boolean/input_number helpers

**Tool:** `bestandsaufnahme.py` or Developer Tools → States

**Gate V-1:** List of all existing HA automations and helpers is available.

---

### V-2: CCU Scan

**Prerequisite:** CCU reachable (can pull I-1 forward if scan fails).

```bash
python3 /config/.lily-agent/tools/migration/lia_ccu_migration_scan.py
python3 /tmp/lia_ccu_migration_scan.py
```

**Output:** `/config/logs/lia-migration-<date>.md`

**Gate V-2:** Scan report available: program list, sysvar list, direct link inventory.

---

### V-3: Comparison + Categorization

**What:** Compare CCU report (V-2) against HA inventory (V-1). Decide per program.

**Categories:**

| Category | Meaning | Action |
|----------|---------|--------|
| MIGRATE | Logic belongs in HA | Create YAML |
| ALREADY_IN_HA | HA already has equivalent automation | Just deactivate in CCU |
| STAYS_CCU | Direct link / heating group / hardware logic | Do nothing |
| OBSOLETE | Program does nothing useful anymore | Deactivate directly |
| REVIEW | Unclear, manual analysis needed | Discuss individually |

**Comparison questions per program:**
1. Does HA already have an automation that does the same? → ALREADY_IN_HA
2. Is it a direct link program? → STAYS_CCU
3. Is it a counter (`prgEnergyCounter_*`, `prgRainCounter_*`)? → MIGRATE Phase 2
4. Is it user logic (notification, sysvar, heating-door)? → MIGRATE Phase 1
5. Does anyone still need this? → OBSOLETE / REVIEW

**LIA consultation per MIGRATE program:**

```
Program [ID] "Name"
─────────────────────────────
Trigger:   [what triggers in CCU]
Action:    [what the CCU does]
HA Equiv:  [what LIA suggests]

Format:       Graphical ✅ / YAML ❌
Rationale:    [brief]
Combine with: [IDs] / No
```

**Decision guide for format:**

| Criterion | Recommendation |
|-----------|---------------|
| Simple trigger → one action | ✅ Graphical (HA UI Editor) |
| Multiple triggers, same action | ✅ Graphical |
| Telegram notification | ✅ Graphical (user wants to adjust text) |
| Conditions + choose | ⚠️ YAML |
| Counter, utility_meter | ❌ YAML (no UI support) |
| FSM | ❌ YAML |

**Decision guide for combining:**

Combine when: identical logic, same target entity, user wants to switch together.
Don't combine when: different timers, different escalation, individually deactivatable.

**Gate V-3:** Every CCU program has a category. Result → `CCU_MIGRATION_<INSTALLATION>.md`.

---

### V-4: Entity Mapping

**What:** For every MIGRATE program: resolve CCU device names → HA entity IDs.

**Method:**
1. HW address from scan report
2. Developer Tools → States → filter by HW address
3. OR query script

**Typical pitfalls:**
- Umlauts → HA slugifies differently than expected
- Multi-channel devices → multiple entities per HW address
- `binary_sensor` vs `sensor` — type must match
- Climate entities for heating groups are not named as expected

**Gate V-4:** Entity mapping table: CCU device → HW address → HA entity ID (verified).

---

### V-5: secrets.yaml + entry_id

```bash
cat > /tmp/lia_query.py << 'PYEOF'
import json
with open('/config/.storage/core.config_entries') as f:
    d = json.load(f)
for e in d['data']['entries']:
    if e.get('domain') == 'homematicip_local':
        print(f"entry_id: {e['entry_id']}")
        print(f"host: {e.get('data',{}).get('host','?')}")
PYEOF
python3 /tmp/lia_query.py
```

Add to `/config/secrets.yaml`:
```yaml
<s>_entry_id: "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
```

**Gate V-5:** `!secret <s>_entry_id` is referenceable.

---

### ── GATE V ──

```
✅ HA inventory available (V-1)
✅ CCU scan report available (V-2)
✅ Every program categorized (V-3)
✅ Entity mapping table verified (V-4)
✅ entry_id in secrets.yaml (V-5)
```

---

## INFRASTRUCTURE

### I-1: CCU Firewall

CCU WebUI → Settings → System Control → Firewall:

```
Firewall policy:            Ports open
Homematic XML-RPC API:      Full access
Remote Homematic Script:    Full access
Port release:               2000; 2001; 2010; 42001; 42010; 8181; 49292
IP addresses (optional):    192.168.x.x/24 AND 172.16.0.0/12
```

**Problem "Restricted access":**
The scan script runs in a Docker container (172.x.x.x). Either "ports open" or add 172.16.0.0/12 to IP allowlist.

**Test:**
```bash
cat > /tmp/lia_query.py << 'PYEOF'
import urllib.request, json
req = urllib.request.Request("http://<CCU-IP>/api/homematic.cgi",
    headers={"Content-Type": "application/json"},
    data=json.dumps({"method": "Session.login",
        "params": {"username": "Admin", "password": ""}}).encode())
try:
    r = urllib.request.urlopen(req, timeout=5)
    print("✅ CCU reachable")
except Exception as e:
    print(f"❌ CCU not reachable: {e}")
PYEOF
python3 /tmp/lia_query.py
```

**Gate I-1:** CCU responds to JSON-RPC from the HA container.

---

### I-2: Set HAHM Markers

Only needed for sysvars that HA should WRITE (Phase 1 automations).
Not needed for read-only sysvars or counter sysvars.

CCU WebUI → Status and Operation → System Variables → Variable → Description: `HAHM`

Which sysvars → listed in `CCU_MIGRATION_<INSTALLATION>.md`.

**Gate I-2:** All writable sysvars have HAHM markers.

---

### I-3: clear_cache + ha core restart

```bash
# Clear cache
ha rest post /api/services/homematicip_local/clear_cache '{"entry_id": "<ENTRY_ID>"}'

# Restart (mandatory after HAHM change)
ha core restart
```

**⚠️ ha core restart = ~2 min downtime. Coordinate timing.**

**Gate I-3:** HA is back online.

---

### I-4: New Entities Verified

After restart: HAHM sysvars visible as writable entities?

```bash
cat > /tmp/lia_query.py << 'PYEOF'
import json, os, urllib.request
SUPERVISOR_TOKEN = os.environ.get("SUPERVISOR_TOKEN", "")
req = urllib.request.Request("http://supervisor/core/api/states",
    headers={"Authorization": f"Bearer {SUPERVISOR_TOKEN}"})
with urllib.request.urlopen(req) as r:
    states = json.loads(r.read())
for s in states:
    if "sv_" in s["entity_id"].lower():
        print(f"{s['entity_id']} = {s['state']}")
PYEOF
python3 /tmp/lia_query.py
```

**Gate I-4:** All HAHM sysvars visible and writable.

---

### ── GATE I ──

```
✅ CCU firewall open (I-1)
✅ HAHM markers set (I-2)
✅ clear_cache + restart completed (I-3)
✅ New entities verified (I-4)
```

---

## PHASE 1 — USER PROGRAMS

### P1-1: Generate YAML

Automation YAML for all MIGRATE programs from V-3.

**YAML rules:**
- `mode: single` for notifications, `mode: restart` for door/window logic
- `not_from: [unavailable, unknown]` on state triggers
- `!secret <s>_entry_id` for entry_id
- `description:` with CCU program ID
- `trigger: homeassistant` + `event: start` (never `trigger: homeassistant_started`)
- `"OFF"` in quotes in YAML options (otherwise parsed as boolean false)

**Typical CCU → HA patterns:**

```
CCU: System state on change → set sysvar
HA:  trigger: state → set_variable_value

CCU: Channel state open → delayed N minutes → channel selection (heating)
HA:  trigger: state to: on → delay: Nmin → climate.set_temperature: 12°

CCU: Time: daily 07:00 → action
HA:  trigger: time at: "07:00:00" → ...

CCU: System state on restart
HA:  trigger: homeassistant event: start → delay: 30s → ...
```

**Gate P1-1:** YAML file exists.

---

### P1-2: Entity IDs Verified

```bash
grep -n "PLACEHOLDER\|REPLACE\|CHECK\|adjust" <phase1_yaml>
```

**Gate P1-2:** 0 matches.

---

### P1-3: Backup

```bash
cp /config/automations.yaml /config/.lily-agent/pre-change/automations.yaml.$(date +%s)
```

---

### P1-4: Deploy + Check + Reload

```bash
cat <phase1_yaml> >> /config/automations.yaml
ha core check
ha automation reload
```

**Gate P1-4:** `ha core check` green + new automations visible in Developer Tools.

---

### P1-5: Functional Test

Per automation: manually trigger (Developer Tools → Run Actions) OR wait for natural event → check trace.

**⚠️ Automations that control physical devices (heating, lighting) produce real effects. Only test when the outcome is acceptable.**

**Gate P1-5:** At least one automation successfully triggered, trace correct.

---

### P1-6: 48h Observation

CCU programs run in parallel with HA automations. Double-firing is acceptable (e.g. duplicate Telegram messages).

**Check after 48h:**
- All HA automations: `last_triggered` ≠ never
- No errors: `ha core logs | grep -i error`
- CCU and HA reach the same result

**Gate P1-6:** 48h without errors, behavior identical.

---

### P1-7: Deactivate CCU Programs

CCU WebUI → Programs → uncheck "active". **Do not delete — not until Phase 3.**

**Gate P1-7:** Programs deactivated.

---

### ── GATE P1 ──

```
✅ YAML deployed (P1-1 to P1-4)
✅ Functional test passed (P1-5)
✅ 48h without errors (P1-6)
✅ CCU programs deactivated (P1-7)
```

---

## PHASE 2 — COUNTER PROGRAMS

Counters are the actual ReGa bottleneck — they fire on every sensor update.
Recognizable by: `prgEnergyCounter_*`, `prgRainCounter_*`, `prgSunshineCounter_*`.

HA equivalent: `utility_meter` with `cycle: daily` — midnight reset automatic.
`prgSetEnergyValuesAtMidnight` becomes completely obsolete.

### P2-1: Entity IDs Energy + Weather

Determine real entity IDs for all energy and weather sensors.

**Required entities:**
- HmIP-BSM/FSM/PSM → `sensor.*_energy` (device_class: energy, unit: kWh)
- HmIP-SWO-PL → `sensor.*_rain_counter` + `sensor.*_sunshine_duration`

**Critical:** `state_class` must be `total_increasing` — otherwise utility_meter won't work.

**Tool:** `phase2_entity_check.py`

**Gate P2-1:** Entity mapping for all counters, state_class verified.

---

### P2-2: utility_meter YAML

Goes in `configuration.yaml`, NOT `automations.yaml`. Always YAML, never graphical.

```yaml
utility_meter:
  <s>_energy_<type>_<id>_daily:
    source: sensor.<verified_entity>_energy
    cycle: daily
    name: "<S> Energy <n> daily"

  <s>_energy_<type>_<id>_monthly:
    source: sensor.<verified_entity>_energy  # same entity
    cycle: monthly
    name: "<S> Energy <n> monthly"
```

Per counter device: daily + monthly. Weather: rain + sunshine each daily + monthly.

**Gate P2-2:** YAML without PLACEHOLDERs.

---

### P2-3: Backup

```bash
cp /config/configuration.yaml /config/.lily-agent/pre-change/configuration.yaml.$(date +%s)
```

---

### P2-4: Deploy + Check + Restart

**⚠️ utility_meter = new helper entities → `ha core restart` MANDATORY (not just reload).**

```bash
# Insert utility_meter block into configuration.yaml
ha core check
ha core restart
```

**Gate P2-4:** Restart successful.

---

### P2-5: Entities Visible

Developer Tools → States → new `sensor.*_daily` / `sensor.*_monthly` entities.

Each entity must: state ≠ `unknown`, unit_of_measurement present, source attribute correct.

**Gate P2-5:** All utility_meter entities have a numeric value.

---

### P2-6: Midnight Reset

Wait for next midnight → `sensor.*_daily` must reset to 0.

Check: `last_reset` ~00:00. Monthly has NOT reset.

**Gate P2-6:** At least one daily reset observed.

---

### P2-7 + P2-8: Observation + CCU Deactivation

Identical to P1-6 / P1-7. Deactivate all counter programs.

---

### ── GATE P2 ──

```
✅ utility_meter deployed + values correct
✅ Midnight reset observed
✅ 48h without errors
✅ CCU counter programs deactivated
```

---

## PHASE 3 — CLEANUP

### P3-1: 7-Day Stability Window

7 full days after last CCU deactivation. Covers weekly rhythm (weekly backup, monthly test, edge cases at certain times of day).

---

### P3-2: Delete Obsolete Sysvars

CCU sysvars used only by migrated counter programs:
- `svEnergyCounter_*` / `svEnergyCounterOldVal_*`
- `svHmIPRainCounter*` / `svHmIPSunshineCounter*`

CCU WebUI → System Variables → delete. Do not delete: sysvars used by HA automations or still-active CCU programs.

---

### P3-3: Permanently Delete CCU Programs

All programs deactivated since Phase 1 + 2. Only if no program had to be reactivated.

---

### P3-4 + P3-5: Documentation

- `system-info.md`: migration completed, date, remaining CCU functions
- Archive scan report: `/config/logs/lia-migration-*.md`

---

### ── GATE P3 ──

```
✅ 7 days stable
✅ Obsolete sysvars deleted
✅ CCU programs deleted
✅ Documentation updated
```

**Migration completed.** CCU = direct links + heating groups + hardware proxy.

---

## Direct Link Inventory (no action needed)

Direct links run without the CCU processor — they are NOT migrated.

| Link Type | Description | Decision |
|-----------|-------------|----------|
| `KEY_TRANSCEIVER` → `BLIND_VIRTUAL_RECEIVER` | Button → Shutter | STAYS CCU |
| `SHUTTER_CONTACT` → `HEATING_*` | Window → Thermostat | STAYS CCU |
| `HEATING_*` ↔ `HEATING_*` | Wall thermostat ↔ radiator bidirectional | STAYS CCU |
| Internal device button → own actuator | Factory default | STAYS CCU |

Exception: Expand shutter control with HA logic → direct link stays + HA automation supplements.

---

## Rollback Criteria

| Symptom | Action |
|---------|--------|
| HA automation doesn't fire | Reactivate CCU program, debug YAML |
| utility_meter shows `unknown` | Reactivate CCU counter, fix entity |
| Heating doesn't react to door | Reactivate CCU program, check logic |
| Telegram doesn't arrive | Reactivate CCU program for notifications |

**Rule:** When in doubt, immediately reactivate the CCU program, then debug at leisure.
Deactivating is reversible — that's why never delete before Phase 3.

---

## Error Handling

| Problem | Cause | Fix |
|---------|-------|-----|
| Scan: "CCU not reachable" | Firewall | I-1 |
| Scan: "Login failed" | Wrong password | Integration → Configure |
| XML-RPC 401 | Docker IP not in allowlist | Allow 172.16.0.0/12 |
| `set_variable_value` fails | HAHM marker missing | I-2 |
| `clear_cache` no effect | Restart forgotten | I-3 |
| utility_meter: `unknown` | Entity ID wrong | Repeat P2-1 |
| Automation doesn't fire | Entity ID wrong | V-4 / P1-2 |

---

## Tool Inventory

| Tool | Step | Purpose |
|------|------|---------|
| `lia_ccu_migration_scan.py` | V-2 | Scan CCU completely |
| `bestandsaufnahme.py` | V-1 | Read HA current state |
| `phase2_entity_check.py` | P2-1 | Find energy/weather entity IDs |
| Developer Tools → States | V-4, P2-5 | Manually verify entity IDs |

**Scan script prerequisites:**
- `SUPERVISOR_TOKEN` in environment (Claude Terminal Pro: automatic)
- `homematicip_local` integration active
- CCU firewall: JSON-RPC reachable (port 80)
- XML-RPC optional (port 2001/2010) for direct links

**Report path:** `/config/logs/lia-migration-<date>.md`

---

## Timing Estimate

| Phase | Work | Wait Time |
|-------|------|-----------|
| Preparation (V) | 1-2h | — |
| Infrastructure (I) | 30min | 5min (restart) |
| Phase 1 | 1-2h | 48h |
| Phase 2 | 1h | 48h + 1 midnight |
| Phase 3 | 30min | 7 days |
| **Total** | **~5h** | **~10 days** |

---

*CCU_MIGRATION_WORKFLOW.md v2.0 · 2026-03-20 · SmarthomeLily*
