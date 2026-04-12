# lia fsm — FSM Toolbox

> **Note:** You don't type these commands yourself. Just tell Claude what you want — Claude uses these tools automatically in the background. This page is the technical reference.

`lia fsm` is the toolbox for Finite State Machine (FSM) automations in Home Assistant. It covers the full lifecycle: analysis, creation, validation, review, and portfolio audit.

---

## Prerequisites

- Home Assistant with template automations
- For `smoke-test`: SSH access to HA system
- For `gather`/`status`/`list`: Python3 + `lia_fsm_gather.py` / `lia_fsm_status.py`

---

## Subcommands Overview

| Subcommand | Purpose | Writes |
|---|---|---|
| `status` | Quick FSM overview (table) | No |
| `gather <room>` | Everything for review in 1 call | No |
| `list` | Active FSMs + live states | No |
| `scan <file>` | Anti-pattern scan | No |
| `classify <file>` | Determine FIL level | No |
| `validate <file>` | Validator + ha core check | No |
| `scaffold --level L` | Create FSM from template | Yes |
| `smoke-test --room R` | Automated API test | No |
| `review <file>` | Full 6-phase analysis | No |
| `kb` | Query knowledge base | No |
| `audit` | Portfolio audit (area/cluster/all) | No |
| `area-model` | Manage area model | Yes |

---

## lia fsm status

Quick overview of all FSMs as a table: name, current state, level, last change.

```bash
lia fsm status
```

---

## lia fsm gather

Collects everything for a room review in one call: automations, input selects, states, template sensors.

```bash
lia fsm gather office
lia fsm gather 01_hallway
```

---

## lia fsm list

Shows active FSMs with their live states from Home Assistant.

```bash
lia fsm list
```

---

## lia fsm scan

Anti-pattern scan on a YAML file. Checks against 31 known anti-patterns (AP-01 to AP-31) and platform limits (D-01 to D-13).

```bash
lia fsm scan /config/automations.yaml
```

---

## lia fsm classify

Determines the FIL level (Finite Integration Level) of an automation:
- **L0**: Simple automation (1 trigger, direct action)
- **L1**: Multi-trigger or conditions
- **L2**: State machine with input_select
- **L3**: Recovery + degraded states
- **L4**: Supervisory (monitors other FSMs)

```bash
lia fsm classify automation_heating.yaml
```

---

## lia fsm validate

Validates YAML syntax and checks against HA Core (when available).

```bash
lia fsm validate /config/automations.yaml
```

---

## lia fsm scaffold

Creates a new FSM from a level template:

```bash
lia fsm scaffold --level L2 --room office --domain light
lia fsm scaffold --level L3 --room kitchen --domain heating
```

---

## lia fsm smoke-test

Automated test of an FSM via the HA API: triggers events, checks state transitions.

```bash
lia fsm smoke-test --room 01_hallway
```

---

## lia fsm review

Full 6-phase analysis of an automation:
1. Syntax + YAML validation
2. Anti-pattern scan
3. Level classification
4. State completeness
5. Trigger analysis
6. Recommendation (upgrade path)

```bash
lia fsm review automation_light_hallway.yaml
```

---

## lia fsm kb

Query the FSM knowledge base (patterns, anti-patterns, best practices).

```bash
lia fsm kb
```

---

## lia fsm audit

Portfolio audit across all FSMs. Three modes:

```bash
lia fsm audit --all                          # All areas + clusters
lia fsm audit --area 01_hallway              # Single area
lia fsm audit --area 01_hallway --cluster light  # Cluster in area
```

---

## lia fsm area-model

Manages the area model (room assignments, cluster definitions).

```bash
lia fsm area-model
```

---

*lily-agent · smarthomelily · GPL v3*
