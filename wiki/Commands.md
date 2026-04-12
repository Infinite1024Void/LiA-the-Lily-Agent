# Commands — Technical Reference

> **Note:** You don't type these commands yourself. Just tell Claude what you want — Claude uses these tools automatically in the background. This page is the complete command reference.

## All Commands

### System & Diagnostics

| Command | Purpose | Details |
|---|---|---|
| `lia health` | System health check | [lia-health](lia-health-EN) |
| `lia diagnose` | Extended diagnostics | [lia-tools-misc](lia-tools-misc-EN) |
| `lia inventory` | Create entity inventory | [lia-tools-misc](lia-tools-misc-EN) |
| `lia dashboard` | Dashboard management | [lia-dashboard](lia-dashboard-EN) |
| `lia battery` | Battery status of all devices | [lia-battery](lia-battery-EN) |
| `lia update-check` | Check for updates | [lia-update-check](lia-update-check-EN) |
| `lia update` | Update LIA | [lia-update-check](lia-update-check-EN) |

### Analysis & Review

| Command | Purpose | Details |
|---|---|---|
| `lia scan` | System scan | [lia-tools-misc](lia-tools-misc-EN) |
| `lia audit` | System audit | [lia-review-audit](lia-review-audit-EN) |
| `lia review` | Code/config review | [lia-review-audit](lia-review-audit-EN) |
| `lia validate` | Validate configuration | [lia-tools-misc](lia-tools-misc-EN) |
| `lia can-edit` | Check writability | [lia-can-edit](lia-can-edit-EN) |
| `lia refcheck` | Reference check | [lia-tools-misc](lia-tools-misc-EN) |
| `lia impact` | Impact analysis | [lia-tools-misc](lia-tools-misc-EN) |

### Knowledge & Learning

| Command | Purpose | Details |
|---|---|---|
| `lia kennen` | Learn about the system | [lia-kennen](lia-kennen-EN) |
| `lia learn` | Learn from analysis | [lia-tools-misc](lia-tools-misc-EN) |
| `lia query` | Query HA API | [lia-tools-misc](lia-tools-misc-EN) |
| `lia memory learn` | Save insight | [lia-memory](lia-memory-EN) |
| `lia memory search` | Search knowledge | [lia-memory](lia-memory-EN) |
| `lia memory export` | Export knowledge | [lia-memory](lia-memory-EN) |
| `lia memory import` | Import knowledge | [lia-memory](lia-memory-EN) |
| `lia memory status` | Memory status | [lia-memory](lia-memory-EN) |
| `lia memory delete` | Delete entry | [lia-memory](lia-memory-EN) |
| `lia sensor-lookup` | Sensor search | [lia-tools-misc](lia-tools-misc-EN) |

### FSM (Automations)

| Command | Purpose | Details |
|---|---|---|
| `lia fsm status` | FSM overview | [lia-fsm](lia-fsm-EN) |
| `lia fsm gather` | Collect room data | [lia-fsm](lia-fsm-EN) |
| `lia fsm list` | Show active FSMs | [lia-fsm](lia-fsm-EN) |
| `lia fsm scan` | Anti-pattern scan | [lia-fsm](lia-fsm-EN) |
| `lia fsm classify` | Determine level | [lia-fsm](lia-fsm-EN) |
| `lia fsm validate` | Validate YAML | [lia-fsm](lia-fsm-EN) |
| `lia fsm scaffold` | FSM from template | [lia-fsm](lia-fsm-EN) |
| `lia fsm smoke-test` | API test | [lia-fsm](lia-fsm-EN) |
| `lia fsm review` | 6-phase analysis | [lia-fsm](lia-fsm-EN) |
| `lia fsm kb` | Knowledge base | [lia-fsm](lia-fsm-EN) |
| `lia fsm kb status` | KB status | [lia-fsm](lia-fsm-EN) |
| `lia fsm kb check` | Check KB against system | [lia-fsm](lia-fsm-EN) |
| `lia fsm kb diff` | Show KB changes | [lia-fsm](lia-fsm-EN) |
| `lia fsm audit` | Portfolio audit | [lia-fsm](lia-fsm-EN) |
| `lia fsm area-model` | Area model | [lia-fsm](lia-fsm-EN) |

### HmIP (HomeMatic IP)

| Command | Purpose | Details |
|---|---|---|
| `lia hmip doctor` | Check integration | [lia-hmip](lia-hmip-EN) |
| `lia hmip buttons` | Button onboarding | [lia-hmip](lia-hmip-EN) |
| `lia hmip rf-health` | RF health | [lia-hmip](lia-hmip-EN) |
| `lia hmip heating` | Heating hints | [lia-hmip](lia-hmip-EN) |
| `lia hmip card` | Schedule card | [lia-hmip](lia-hmip-EN) |

### Heating

| Command | Purpose | Details |
|---|---|---|
| `lia heating card setup` | Complete card setup | [lia-heating](lia-heating-EN) |
| `lia heating card update` | Update card | [lia-heating](lia-heating-EN) |
| `lia heating card scan` | Scan heating groups | [lia-heating](lia-heating-EN) |
| `lia heating control` | *(planned, not yet implemented)* | — |

### CCU Migration

| Command | Purpose | Details |
|---|---|---|
| `lia ccu setup` | Set up integration | [lia-ccu](lia-ccu-EN) |
| `lia ccu teardown` | Remove integration | [lia-ccu](lia-ccu-EN) |
| `lia ccu scan` | Analyze programs | [lia-ccu](lia-ccu-EN) |
| `lia ccu preflight` | Check prerequisites | [lia-ccu](lia-ccu-EN) |
| `lia ccu migrate` | Guided migration | [lia-ccu](lia-ccu-EN) |
| `lia ccu latest` | Latest report | [lia-ccu](lia-ccu-EN) |
| `lia ccu program` | Decompose program | [lia-ccu](lia-ccu-EN) |
| `lia ccu orphans` | Orphaned programs | [lia-ccu](lia-ccu-EN) |

### Cleanup

| Command | Purpose | Details |
|---|---|---|
| `lia cleanup scan` | Find candidates | [lia-cleanup](lia-cleanup-EN) |
| `lia cleanup all` | All checks | [lia-cleanup](lia-cleanup-EN) |
| `lia cleanup apply` | Clean up | [lia-cleanup](lia-cleanup-EN) |
| `lia cleanup trash` | Trash bin | [lia-cleanup](lia-cleanup-EN) |
| `lia cleanup gather` | Collect data | [lia-cleanup](lia-cleanup-EN) |
| `lia cleanup registry` | Clean registry | [lia-cleanup](lia-cleanup-EN) |
| `lia cleanup db` | Clean database | [lia-cleanup](lia-cleanup-EN) |
| `lia cleanup yaml` | Clean YAML | [lia-cleanup](lia-cleanup-EN) |
| `lia cleanup subsystems` | Check subsystems | [lia-cleanup](lia-cleanup-EN) |

### Other

| Command | Purpose | Details |
|---|---|---|
| `lia yaml-write` | Write YAML | [lia-yaml-write](lia-yaml-write-EN) |
| `lia template` | Learn template | [lia-template](lia-template-EN) |
| `lia token` | Token counter | [lia-tools-misc](lia-tools-misc-EN) |
| `lia energy-check` | Energy check | [lia-tools-misc](lia-tools-misc-EN) |
| `lia hacs-audit` | HACS audit | [lia-tools-misc](lia-tools-misc-EN) |
| `lia syntax-upgrade` | Upgrade syntax | [lia-tools-misc](lia-tools-misc-EN) |
| `lia migrate` | Config migration | [lia-tools-misc](lia-tools-misc-EN) |
| `lia setup` | Initial setup | [lia-tools-misc](lia-tools-misc-EN) |

---

## German Aliases

All commands have German aliases:

| German | English |
|---|---|
| `lia status` | `lia health` |
| `lia diagnose` | `lia diagnose` |
| `lia inventar` / `lia sammeln` | `lia inventory` / `lia collect` |
| `lia batterie` | `lia battery` |
| `lia aktualisierung` | `lia update` |
| `lia raumscan` | `lia scan` |
| `lia pruefung` | `lia audit` |
| `lia bewertung` | `lia review` |
| `lia pruefen` | `lia validate` |
| `lia schreibbar` | `lia can-edit` |
| `lia referenzen` | `lia refcheck` |
| `lia auswirkung` | `lia impact` |
| `lia erkunden` | `lia kennen` |
| `lia merken` | `lia learn` |
| `lia abfrage` | `lia query` |
| `lia sensor` | `lia sensor-lookup` |
| `lia zustand` | `lia fsm` |
| `lia homematic` | `lia hmip` |
| `lia heizung` | `lia heating` |
| `lia migration` | `lia ccu` |
| `lia wartung` | `lia cleanup` |
| `lia einrichten` | `lia setup` |
| `lia strukturdiff` | `lia migrate` |
| `lia energie` | `lia energy-check` |
| `lia kosten` | `lia token` |
| `lia hacs-pruefen` | `lia hacs-audit` |
| `lia kontext` | `lia context` |
| `lia hilfe` | `lia help` |
| `lia vorlage` | `lia template` |
| `lia tschuess` | `lia bye` |
| `lia updatecheck` | `lia update-check` |

---

## Breaking Changes v0.7.3

| Old | New |
|---|---|
| `lia heating setup` | `lia heating card setup` |
| No migration workflow | `lia ccu migrate` (NEW) |

---

*lily-agent · smarthomelily · GPL v3*
