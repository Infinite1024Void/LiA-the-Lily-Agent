# lia review & lia audit — Automation Analysis

> **Note:** You don't type these commands yourself. Just tell Claude what you need — Claude uses these tools automatically in the background. This page documents the technical reference.

`lia review` and `lia audit` analyze automations for quality, anti-patterns and potential issues. `review` works with Claude (semantic review), `audit` works purely rule-based (fast, no API call).

---

## lia audit — Rule-Based Quick Check

Scans all automations against a fixed catalog of anti-patterns and best-practice rules. Runs entirely locally.

### Usage

```bash
lia audit                          Full audit
lia audit --json                   JSON for Claude
lia audit --fix                    Deterministic patches
lia audit --scope hmip             HmIP-specific checks only
lia audit --scope orphans          Orphan checks only
lia audit --scope live             Live-state checks
lia audit --scope syntax           Syntax + complexity only
```

Exit codes: 0 = clean, 1 = P1 findings, 2 = P2/P3 only.

---

## lia review — Semantic Claude Review

Deep review of a single automation with system context.

```bash
lia review "Hallway Light Evening"              Search by alias
lia review automation.hallway_light --json      JSON for Claude
lia review --file /config/automations.yaml      From file
lia review --list                               List all automations
lia review "Hallway Light" --fix               Review + patches
```

---

## Combining audit and review

```
Daily / on every build:       lia audit          → fast, rule-based
Before FSM deployment:        lia fsm validate   → FSM-specific
For complex issues:           lia review         → deep, Claude-assisted
After syntax upgrade:         lia audit --fix    → auto-fix + re-audit
```

---

*lily-agent · smarthomelily · GPL v3*
