# lia health — System Diagnostics

> **Note:** You don't type these commands yourself. Just tell Claude what you need — Claude uses these tools automatically in the background. This page documents the technical reference.


`lia health` is the central entry point for system diagnostics. Three modes for different depth.

---

## lia health (Quick)

Quick test in 2 seconds: critical files present? Versions consistent?

```
lia health
```

## lia health --diff

Compares stored system snapshot against current live state.

```
lia health --diff
```

## lia health --deep

Extended check: runs quick check, then aggregates audit, energy, dashboard, and update-check results.

```
lia health --deep
```

| Phase | What | Tool |
|-------|------|------|
| 1 | Base health | internal |
| 2 | Automation audit summary | `lia audit --json` |
| 3 | Energy dashboard | `lia energy-check --json` |
| 4 | Dashboard integrity | `lia dashboard check --json` |
| 5 | Update risks | `lia update-check` |

---

*lily-agent · smarthomelily · GPL v3*
