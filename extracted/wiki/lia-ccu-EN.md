# lia ccu — CCU3 Migration

> **Note:** You don't type these commands yourself. Just tell Claude what you want — Claude uses these tools automatically in the background. This page is the technical reference.

`lia ccu` supports migration of HomeMatic CCU3 programs to Home Assistant. It analyzes programs online (via JSON-RPC) or offline (from a `.sbk` backup), guides through the complete migration workflow, and detects orphaned programs.

---

## Prerequisites

**Online mode:** Active `homematicip_local` integration in HA (v2.5.0+). CCU3 credentials are read automatically from the integration.

**Offline mode:** `.sbk` backup file (HomeMatic backup) available on the system.

---

## Subcommands Overview

| Subcommand | Purpose | Writes |
|---|---|---|
| `scan` | Analyze all CCU3 programs → report | No |
| `scan --backup FILE` | Offline scan from .sbk backup | No |
| `preflight` | Pre-migration check | No |
| `migrate` | Guided migration workflow (NEW v0.7.3) | Yes |
| `latest` | Show latest migration report | No |
| `program NAME --backup FILE` | Decompose single program (offline only) | No |
| `orphans --backup FILE` | Detect orphaned programs (offline only) | No |
| `setup` | Set up homematicip_local integration | Yes |
| `teardown` | Remove homematicip_local integration | Yes |

---

## lia ccu preflight

Checks if all prerequisites for migration are met:
- Ports reachable (JSON-RPC, ReGa)
- Firewall rules OK
- CUxD status
- ReGa connection

```bash
lia ccu preflight
```

---

## lia ccu scan

Analyzes all CCU3 programs and creates a structured migration report.

**Online flow:**
1. Read CCU credentials from HA (`homematicip_local` config entry)
2. Establish JSON-RPC connection to CCU3
3. Load all programs via `Program.getAll()`
4. Parse triggers, conditions, actions
5. Calculate complexity score
6. Suggest HA equivalent
7. Save report as Markdown in `/config/logs/`

**Offline flow:**
1. Open `.sbk` file (tar archive)
2. Extract `homematic.regadom`
3. `lia_regadom_parser.py` parses the XML structure
4. Same analysis path as online

```bash
lia ccu scan
lia ccu scan --backup /config/homematic-backup-2026.sbk
```

---

## lia ccu migrate (NEW v0.7.3)

Guided migration workflow with state machine. Walks through all steps:

1. **Preflight** — Check prerequisites
2. **Scan** — Analyze programs
3. **Plan** — Create migration plan
4. **Execute** — Generate YAML automations
5. **Deploy** — Deploy automations to HA
6. **Verify** — Check if everything works

The workflow is state-based — can be interrupted and resumed at any time.

```bash
lia ccu migrate start       # Start new migration
lia ccu migrate resume      # Resume interrupted migration
lia ccu migrate status      # Show current status
lia ccu migrate choice N    # Choose option N (numbered selection)
lia ccu migrate system N    # Choose CCU N (multi-CCU)
```

**Dashboard:** Migration progress is also visible in the sidebar (`ccu-migration`). Programs can be selected via checkboxes.

**Multi-CCU:** Multiple CCUs show a numbered list. Select by number.

**Rollback:** On deploy errors, automatic rollback is triggered.

---

## lia ccu latest

Shows the latest migration report without running a new scan.

```bash
lia ccu latest
```

---

## lia ccu program --backup FILE

Decomposes a single CCU3 program into a structured representation with trigger mapping, condition mapping, and suggested HA automations.

```bash
lia ccu program "Flur Licht Abend" --backup backup.sbk
```

---

## lia ccu orphans --backup FILE

Compares CCU3 programs with HA automations:
- **Migrated**: Programs that exist as HA automations
- **Open**: Programs not yet migrated
- **Orphaned**: HA automations without a corresponding CCU program

```bash
lia ccu orphans --backup /config/backup.sbk
```

---

## Recommended Workflow

```
1. lia ccu preflight           → Check prerequisites
2. lia ccu scan                → Overview of all programs
3. lia ccu migrate start       → Start guided migration
   (or manual: program by program with Claude)
4. lia ccu orphans --backup F  → Track progress
```

---

## Offline Mode (.sbk)

The `.sbk` format is a tar archive with `homematic.regadom` as the central XML file. Suitable for migration planning when the CCU3 is not reachable.

```bash
scp backup.sbk root@homeassistant:/config/
lia ccu scan --backup /config/backup.sbk
```

---

## Technical Details

- 14 Python modules in `tools/migration/`
- Custom card: `lily-ccu-migration-card.js`
- Custom integration: `custom_components/ccu_migration/`
- State machine: `lia_ccu_fsm.py` + `lia_ccu_runner.py`
- Dashboard builder: `lia_ccu_dashboard.py` (WebSocket)
- Dependency: `homematicip_local` v2.5.0+

---

*lily-agent · smarthomelily · GPL v3*
