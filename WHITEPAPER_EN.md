# lily-agent — Architecture & Deep Dive

> As of: 2026-04-03

---

## What lily-agent Is

A guard wrapper for Claude Code on Home Assistant OS. Thin at the front: integrity check, Telegram, dispatcher. Heavy at the back: FSM toolbox, onboarding engine, memory system and legacy scanner.

Three tasks: controlled writing (backup + `ha core check` + rollback), operational safety (policy, Claude Code Guard, Telegram, CLAUDE.md drift detection), FSM engineering + cleanup.

**Guiding principle:** *Read freely. Write narrowly. Backup locally. Validate before apply.*

---

## Components

| Component | LOC | Task |
|---|---|---|
| `lily-agent` | 180 | Dispatcher (lazy loading), DE aliases, guard, guided onboarding start |
| `lib/core.sh` | 279 | Runtime: logging, Telegram, _find_tool, _load, _ensure_symlink, _update_hint |
| `lib/fsm.sh` + `commands/fsm/*.sh` | ~1,831 | FSM dispatcher + 8 lazy-loaded subcommands |
| `commands/setup.sh` | 150 | Interactive wizard: Telegram + system name + guided onboarding |
| `commands/cleanup.sh` + `commands/cleanup/*.sh` | ~1,627 | Cleanup dispatcher + 8 subcommands incl. common.sh |
| `commands/health.sh` | 512 | System health + `--diff` (Supervisor API snapshot comparison) |
| `commands/can-edit.sh` | 126 | Writability check: real Allow+Deny against settings.json |
| `commands/yaml-write.sh` | ~60 | Comment-preserving YAML modifications (patch/set/merge/check) |
| 22 additional commands | ~2,350 | query, learn, ccu, migrate, update, validate, audit, review, impact, scan, energy-check, token, syntax-upgrade, sensor-lookup, inventory, refcheck, kennen, hmip, diagnose, dashboard, hacs-audit, memory |
| `chronicler.sh` | 197 | System snapshot via Supervisor API → JSON |
| `install.sh` | ~510 | Local installation (no network), PCRE+PyYAML as hard blockers, self-validation (P-11), first_run.pending sentinel |
| `reinstall.sh` | ~270 | Boot restore from STATE_DIR: binary + modules + docs + settings, CLAUDE.md drift check |
| `bootstrap.sh` | 127 | Online entry point: downloads release ZIP from GitLab, SHA256-verified, starts install.sh |
| Python tools (29 files) | ~12,744 | Review, audit, impact, room scan, energy check, sensor lookup, syntax upgrade, CCU migration, onboarding, memory, deadtime, YAML write, etc. |

**Total: ~8,231 LOC Shell + ~12,744 LOC Python ≈ 20,975 LOC code · 248 files**

---

## Filesystem

**Runtime (volatile — restored via reinstall.sh after reboot):**

- `/usr/local/bin/lily-agent` → Dispatcher
- `/usr/local/bin/lily-agent.d/lib/` → core.sh, fsm.sh
- `/usr/local/bin/lily-agent.d/commands/` → all commands
- `/usr/local/bin/lily-agent.d/docs/` → Normative docs (FSM-KB, playbook, quickref, framework)
- `/etc/profile.d/lily-agent.sh` → Alias

**Persistence (survives reboots):**

- `/config/.lily-agent/` → Binary, modules, docs, CLAUDE.md, CLAUDE.md.release, settings.json, reinstall.sh, chronicler.sh, lily-notify.conf, system-snapshot.json, pre-change/, first_run.pending (after first install until guided onboarding)

**Context (in /config, visible to Claude):**

- `CLAUDE.md` (settings.json deny-protected), `system-info.md` (LIA-editable)

---

## Session Flow

1. Load core.sh — missing → exit 1. Rest lazy on-demand.
2. Claude Code Guard: within Claude Code only subcommands (setup/fsm/cleanup) — otherwise exit 1
3. Check `first_run.pending` → Guided onboarding if present
4. Dispatcher: subcommand recognized → execute + exit
5. Check CLAUDE.md + settings.json existence — missing → abort + Telegram
6. Telegram start, `claude "$@"`, Telegram end with duration + exit code

---

## Policy (settings.json)

**Writability via Allow+Deny (F-007):**

`lia can-edit <path>` now evaluates both sides:
- Deny → BLOCKED (deny rule matches)
- Explicit Write/Edit-Allow → OK
- No explicit Write/Edit-Allow, but `Bash(*)` active → CAUTION (bash_surface)
- No Bash surface and no Write/Edit-Allow → BLOCKED (no_write_allow)

Allowed by default: `packages/**`, `automations.yaml`, `scripts.yaml`, `scenes.yaml`, `/tmp/**`

Deny: Credentials, instruction files, STATE_DIR core, destructive commands, Supervisor Auth/Ingress

---

## Security Layers (the current version)

| Layer | Mechanism |
|-------|-----------|
| Install integrity | Release ZIP + SHA256 verification. bootstrap.sh (convenience path) loads from `main` — offline ZIP remains the more robust path |
| CLAUDE.md drift | install.sh + reinstall.sh compare sha256 against CLAUDE.md.release, warn on drift |
| Dependencies | PCRE-grep + PyYAML as hard blockers — install aborts fail-closed if missing |
| Policy | Allow+Deny evaluation in lia_policy_check.py + can-edit.sh |
| Write paths | Backup + ha core check + rollback per command |
| First run | first_run.pending sentinel — independent of system-info.md |

---

## Chronicler

`chronicler.sh` writes `/config/.lily-agent/system-snapshot.json`:

```json
{
  "timestamp": "2026-03-29T10:30:00",
  "system": {
    "hostname": "<local-only>",
    "hardware": "odroid-n2",
    "haos": "14.2",
    "ha_core": "2026.3.0",
    "supervisor": "2026.03.0"
  },
  "disk": { "total_mb": 59801, "free_mb": 47321, "used_pct": 21 },
  "addons": ["..."],
  "lily_agent": "auto"
}
```

> `system-snapshot.json` contains system-specific data. This file is **local and non-public**.

---

## Restore After Reboot

Manual: `bash /config/.lily-agent/reinstall.sh`

reinstall.sh copies all artifacts from STATE_DIR to /usr/local/bin. Manifest verification + CLAUDE.md drift check. HAOS reality: /etc/ is RAM. Works whenever STATE_DIR is intact.

---

## What Was Removed

10 commands, managed-settings.json (101 deny rules), idle watchdog, inotifywait, auto-git-commit, session reports, auto-update, runtime self-heal, LIA_BOOT_CONTEXT.md, session logging, log rotation, shell_command.lily_agent_reinstall.

**Before:** 8,185 LOC, 47 files, 10 public commands.
**After:** 4,274 LOC, 29 files, 3 public commands.
**Current (the current version):** ~20,975 LOC, 248 files, 31 public commands.

---

## Product Scope & Card Policy

### Non-Goals

lily-agent is the lightweight Swiss Army knife for Home Assistant + AI.
What LiA deliberately is **not**:

- No generic dashboard generator
- No thermostat controller (Better Thermostat, Scheduler Component, panhans exist)
- No alarm system (Alarmo)
- No Powercalc clone
- No notification framework (notify.* is HA-core)
- No blueprint library as a product
- No UI builder or drag-and-drop editor

**Targeted core-feature cards are permitted** — when native HA cannot fully cover the function and a real visualization gap exists. Example: HmIP weekly schedule editor (native HA provides no step graph + inline write path).

### Card Policy (the current version+)

| Rule | Content |
|------|---------|
| R-01 Native-first | Before any new card: does a native HA card suffice? Only if not → `lily-*` card |
| R-02 Two classes | (a) YAML output using native HA cards; (b) custom `lily-*` card for real gaps only |
| R-03 Naming | Commands: `lia <domain> card`; Frontend: `frontend/lily-<domain>-<purpose>-card.js`; Tool: `tools/lia_<domain>_card.py` |
| R-04 JSON required | Every card-capable core feature has a stable `--json` output. No JSON = no new card |
| R-05 Preview-first | Card function outputs YAML/JSON preview first; no automatic `--write` |
| R-06 Data contract | Every card depends on a canonical JSON contract from LiA tooling — no raw entity scraping in the frontend |
| R-07 Write guardrail | UI writes only via a verified, technically confirmed service path |
| R-08 Source of truth | Group/virtual entities only; no logic assembled from individual devices |
| R-09 Edit UX | Visualization on top (read-only), structured input below — no drag editor as default |
| R-10 Release gate | New card only with: documentation, JSON contract, example dashboard, install path |

### lily-agency Compatibility

LiA is the **complete solution** — usable without agency. At the same time, LiA defines JSON contracts and write paths so that agency can later build a richer UI without re-implementing domain logic.

**Boundary:** LiA owns schema + JSON + core services. Agency builds the richer UI on top.
No duplicate domain logic on both sides.


---

*lily-agent · SmarthomeLily · GPL v3*
