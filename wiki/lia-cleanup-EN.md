# lia cleanup — System Cleanup

> **Note:** You don't type these commands yourself. Just tell Claude what you want — Claude uses these tools automatically in the background. This page is the technical reference.

`lia cleanup` finds and cleans up unnecessary entities, configuration remnants, and orphaned entries in Home Assistant.

---

## Prerequisites

- Home Assistant running
- For `apply`: Write access to `/config/`
- For `db`: Access to the HA database

---

## Subcommands Overview

| Subcommand | Purpose | Writes |
|---|---|---|
| `gather` | Collect everything for cleanup analysis | No |
| `scan` | Find cleanup candidates | No |
| `registry` | Check registry entries | No |
| `db` | Database cleanup | Yes |
| `yaml` | Check YAML configuration | No |
| `subsystems` | Subsystem-specific checks | No |
| `all` | Run all checks at once | No |
| `apply` | Execute found cleanups | Yes |
| `trash list` | Show trash bin | No |
| `trash restore` | Restore from trash | Yes |
| `trash empty` | Empty trash bin | Yes |

---

## lia cleanup scan

Scans for cleanup candidates: unused entities, orphaned helpers, dead automations.

```bash
lia cleanup scan
```

---

## lia cleanup gather

Collects all data for a comprehensive cleanup analysis.

```bash
lia cleanup gather
```

---

## lia cleanup registry

Checks entity and device registry for inconsistencies.

```bash
lia cleanup registry
```

---

## lia cleanup db

Database cleanup: old states, events, statistics.

```bash
lia cleanup db
```

---

## lia cleanup yaml

Checks YAML configuration files for orphaned references.

```bash
lia cleanup yaml
```

---

## lia cleanup subsystems

Checks individual subsystems (integrations, scenes, scripts) for cleanup needs.

```bash
lia cleanup subsystems
```

---

## lia cleanup all

Runs all checks (scan, registry, db, yaml, subsystems) sequentially.

```bash
lia cleanup all
```

---

## lia cleanup apply

Executes cleanups found in a previous scan. **Writes files!**

```bash
lia cleanup apply
lia cleanup apply <id>         # Execute single candidate
lia cleanup apply --force      # Without confirmation
```

---

## lia cleanup trash

Trash bin management. Deleted entities land in trash first.

```bash
lia cleanup trash list         # Show contents
lia cleanup trash restore <id> # Restore session
lia cleanup trash empty <id>   # Permanently delete session
lia cleanup trash empty --all  # Permanently delete all
```

---

*lily-agent · smarthomelily · GPL v3*
