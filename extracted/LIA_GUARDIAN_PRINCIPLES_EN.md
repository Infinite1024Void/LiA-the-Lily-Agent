# LIA Guardian Principles — lily-agent Design Guidelines
<!-- Normative reference document | lily-agent Guardian Principles | LLM-optimized -->
<!-- MUST/SHOULD/MAY per RFC 2119 -->

## Purpose

This document defines the non-negotiable design principles of lily-agent.
Every implementation decision MUST be checked against these principles.
Contradictions to these principles are release blockers.

---

## P-01 — Guardian DNA: Fail-Closed

**Rule:** The system MUST deny when uncertain, not let through.

- Missing SHA256SUMS → ABORT, no warn-and-continue
- Unverifiable hash → ABORT
- Backup failure on destructive path → ABORT
- No fallback to "trust anyway"

**Violation example:** `--dangerously-skip-permissions` is architecturally unacceptable.

---

## P-02 — RETIRED

~~Trust Anchor Placement~~

Removed: `/etc/` is a RAM overlay in HAOS — gone after every reboot. Instead: CLAUDE.md drift is detected via SHA256 comparison and blocks install.sh + reinstall.sh fail-closed.

**Known limitation:** The drift check is a consistency check, not an external trust anchor. Both CLAUDE.md and CLAUDE.md.release reside in /config. An attacker with /config write access can replace both together. In HAOS, there is no persistent storage outside /config — an external trust anchor is architecturally impossible. This risk is accepted because an attacker with /config access already controls the entire HA configuration.

---

## P-03 — Manifest Verification (consistency check)

**Manifest-based reinstall verification.**

`reinstall.sh` warns when `manifest.sha256` is missing or verification shows discrepancies, but continues with the restore. The manifest is a consistency check (install.sh creates, reinstall.sh verifies) — it detects corruption and accidental changes but does not block restore. No protection against targeted tampering with /config write access.

---

## P-04 — Path Separation

**Rule:** Writing to `/config/` MUST be secured by `ha core check`.

- No uncontrolled write access to HA configuration
- Cleanup operations with confirmation before destructive paths

---

## P-05 — Human-in-the-Loop

**Rule:** LIA never writes to production HA configuration on its own. Every write requires a user instruction.

- The user instruction IS the human in the loop. No additional confirmation after explicit instruction.
- User says explicitly where to write → backup, write, confirm.
- LIA decides the target itself → short question: "Write to X?" Yes/No.
- Always backup before write.
- No multi-step confirmation loops, no hedging prose.
- Read operations need no approval.

---

## P-06 — Version Consistency

**Rule:** Versioned core artifacts MUST carry the same version.

Checked:
- `lily-agent` binary (`VERSION=`)
- `installed_version` in STATE_DIR

Drift is a release blocker.

---

## P-08 — SHA256 Verification Before Installation

**Rule:** Every downloaded file MUST be verified against SHA256SUMS before execution.

- Purpose: Download integrity (transport protection)
  Detects corrupted downloads and tampered release artifacts
- NOT: Runtime verification (P-03 best-effort, not a security guarantee)
- NOT: Manifest function (P-02 RETIRED)
- Check: `sha256sum -c SHA256SUMS` after download
- Failure → ABORT, no installation

---

## P-09 — RETIRED

~~/etc/ is volatile in HAOS~~

Removed: Was a consequence of the old P-02 trust anchor concept. No longer relevant since P-03 is implemented as fail-closed manifest verification.

---

## P-10 — Security Theater Check

**Rule:** Every security measure MUST be evaluated against the real HAOS threat model.

Real threat model:
- Misguided LLM output that writes uncontrolled
- Faulty automation that overwrites HA configuration
- Accidental LIA action without user approval
- Add-on with /config write access that manipulates policy or CLAUDE.md

Not in the threat model:
- Root compromise of the host system
- External network attacks
- External attacker with shell access (would already have everything)

Measures that only protect against non-real threats: REJECT.

**ADR Bash(*):** The broad Bash permission in settings.json is intentional. LIA must flexibly call HA services, use the Supervisor API, and execute diagnostic commands. The real protection is: CLAUDE.md behavioral rules + settings.json deny blacklist + P-05 human-in-the-loop. `lia can-edit` evaluates effective Allow+Deny policy and communicates Bash surface explicitly.

---

## P-11 — Self-Validating Install

**Rule:** install.sh and reinstall.sh MUST self-check whether the installation works at the end.

- Binary present + executable
- settings.json present + parseable
- CLAUDE.md present + no drift
- All commands + libs present
- No separate diagnostic command needed (optional: `lia health`)

---

## Removed

- **P-07** (No hardcoded version strings in templates) — removed
- **P-02** (Trust Anchor /etc/) — /etc/ volatile, replaced by CLAUDE.md drift check
- **P-09** (/etc/ protection) — consequence of old P-02

---

## Check Matrix for Release Decisions

| Criterion                          | Must be fulfilled |
|------------------------------------|-------------------|
| All SHA256 checks green             | MUST (P-08)      |
| Version matrix consistent           | MUST (P-06)      |
| No `--dangerously-skip-permissions` | MUST (P-01)      |
| Normative docs outside `/config/`   | MUST             |
| Fail-closed on hash error           | MUST (P-01)      |
| Self-validation in install/reinstall | MUST (P-11)     |
| Destructive ops only with SUPERVISOR_TOKEN | MUST      |
| Write commands only in terminal (CLAUDECODE Guard) | MUST |

---

*LIA Guardian Principles · lily-agent · SmarthomeLily · GPL v3*
