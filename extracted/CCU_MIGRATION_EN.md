# CCU Migration Tool

The CCU migration tool helps you **gradually** move Homematic logic from the CCU to Home Assistant.

The goal is **not**: "get rid of the CCU".
The goal is: **Relieve ReGa, move logic to HA, keep the CCU's hardware strengths.**

---

## What the Current State Can Do Today

The current state is **usable and documentation-ready** — but as a **guided workflow**, not a "one button converts everything" solution.

Well suited for:

- Inventorying active CCU programs
- Classifying programs as **simple / medium / manual**
- Checking system variables
- Inventorying direct links
- Having LIA explain or port a single program to HA
- Migrating step by step, testing, and only then deactivating old CCU programs

Not the right expectation:

- Blindly migrating an entire installation in one go
- Fully automatically and risk-free rewriting complex ReGa scripts
- Blanket-moving direct links or heating groups to HA

---

## Who Is This For?

For users with:

- a **CCU3** or compatible Homematic central unit
- the HA integration **`homematicip_local`**
- existing CCU programs, system variables or counter logic
- the desire to move logic to HA without "hard" rebuilding the installation

---

## Important: What Should Stay in the CCU

Not everything belongs in Home Assistant.

**Should stay in the CCU:**

- **Direct links**
- **HmIP heating groups / VirtualDevices**
- Hardware-level radio logic
- The CCU as the hardware backbone for Homematic/HmIP

Rule of thumb:

- **Logic and evaluation** → often to HA
- **Radio-level coupling** → usually stays in the CCU

**Button outlook:** Currently, HmIP buttons often need dummy programs in the CCU so HA can see button presses. Planned is direct evaluation via `homematicip_local` events — then these dummy programs become completely obsolete.

---

## What Is Typically Migrated?

Typical candidates:

- Notifications
- Door/window/heating logic
- Status and helper variables
- Daily, rain or energy counters
- Old user programs that are better represented today as HA automations, FSM or `utility_meter`

---

## Prerequisites

Before you start:

1. **lily-agent is installed**
2. **Claude Terminal Pro is running**
3. **`homematicip_local`** is set up in HA
4. The CCU is reachable from HA
5. For the scan, the CCU firewall must allow access from the HA container

---

## Where Is What Executed?

This is important, otherwise the first attempt fails unnecessarily:

- **Advanced SSH & Web Terminal** → Installation, reinstall, basic setup
- **Claude Terminal Pro** → CCU scan, analysis, migration with LIA

The scan needs the HA environment with `SUPERVISOR_TOKEN`. That's why it belongs in **Claude Terminal Pro**.

---

## The Recommended Process

### 1. Run the Scan

In **Claude Terminal Pro**:

```bash
python3 /config/.lily-agent/tools/migration/lia_ccu_migration_scan.py
```

Afterwards a report is located at:

```text
/config/logs/lia-migration-<date>.md
```

The report contains:

- Programs sorted by complexity
- System variables with HAHM status
- Direct link inventory
- Initial priorities for migration

### 2. Discuss the Report with LIA

Then talk to LIA in natural language, for example:

```text
Read /config/logs/lia-migration-2026-03-21_14-30.md and show me
which programs we should migrate first.
```

Or specifically:

```text
Explain CCU program 123 to me.
```

```text
Migrate CCU program 123 to Home Assistant.
```

### 3. Decide Program by Program

For each program the key question is:

- **Graphical HA automation** or **YAML**?
- **Migrate individually** or **group with similar programs**?
- **Adopt directly** or **review manually first**?

Rough orientation:

- **Simple trigger → one action** = often good for graphical HA automation
- **Multiple conditions / choose / FSM / utility_meter** = usually better as YAML
- **Complex ReGa script** = have it explained first, then consciously port

### 4. Test First, Then Deactivate CCU

The safe process is:

1. Have HA version generated
2. `ha core check`
3. Deploy automation
4. Test functionality
5. **Observe for 48 hours**
6. Only then **deactivate** old CCU program
7. Don't delete immediately yet

This is intentionally conservative. Double-firing for a short time is usually better than a hard cutover.

---

## The Three Migration Phases

### Phase 1 — User Programs

These are typical first candidates:

- Telegram/notification logic
- State logic via system variables
- Door/window/heating couplings
- Simple time or event controls

### Phase 2 — Counter Programs

This is usually about old CCU counters like:

- Energy
- Rain
- Weather daily values

These programs usually end up better in HA as:

- `utility_meter`
- Sensor chains
- Clearly documented YAML configuration

### Phase 3 — Cleanup

Only when Phase 1 and 2 are running stable:

- Delete old CCU programs
- Remove obsolete system variables
- Document migration status

---

## HAHM Marker for System Variables

An important point often missing in short docs:

Writable CCU system variables only become cleanly usable in HA when properly prepared.

For this, the marker

```text
HAHM
```

is set in the **description** of the affected system variables in the CCU.

Then in HA:

1. Clear cache (`homematicip_local.clear_cache`)
2. Restart Home Assistant
3. Check new / updated entities

Without this step, variables often appear read-only or not as you need them.

---

## Most Common Pitfall: CCU Firewall

When the scan can't connect, the firewall is very often the reason.

Why? The script runs from the HA/add-on context and accesses the CCU from a Docker network.

Practical solutions:

- In the CCU firewall temporarily set **"ports open"**
- Or allow the Docker range **`172.16.0.0/12`**

If the scan fails at the connection, the rest of the migration isn't worth pursuing yet.

---

## What the Scan Report Means for You

The scanner roughly classifies programs into categories.

Typical:

- **L0** → simple, good migration candidate
- **L1** → well portable with LIA
- **REVIEW** → understand first
- **MANUAL** → complex ReGa script, approach manually with intent
- **SKIP** → deactivated, ignore for now

This is not absolute truth, but a **prioritization aid**.

---

## Good First Candidates

If you want to start small, take first:

- A small notification program
- A simple door/window logic
- A daily counter
- A harmless status sysvar

Not as a first test:

- Large heating logic
- Heavily branched ReGa scripts
- Programs with many side effects
- Anything that runs at night or is safety-relevant

---

## Example Workflow to Follow

In **Claude Terminal Pro**:

```bash
python3 /config/.lily-agent/tools/migration/lia_ccu_migration_scan.py
```

Then to LIA:

```text
Read the latest report under /config/logs and tell me the three best
candidates for a first CCU migration.
```

Then:

```text
Explain CCU program 123 in plain language.
```

And then:

```text
Port CCU program 123 as a Home Assistant automation in YAML.
```

Then you review together with LIA:

- Are the entity IDs correct?
- Is graphical or YAML more sensible?
- Do we need `utility_meter`, helpers or FSM?
- When will the old CCU program be deactivated?

---

## How You Know You're "Far Enough"

Yes — at this point you're far enough for documentation.

But the right framing is:

- **Workflow documentation** instead of marketing claims
- **Step-by-step with limitations** instead of "runs automatically"
- **Clear separation between scan, consultation and migration**

This is exactly how you should present this topic in user documentation.

---

## See Also

- [GETTING_STARTED.md](GETTING_STARTED.md)
- [CCU_MIGRATION_WORKFLOW.md](CCU_MIGRATION_WORKFLOW.md) — Technical deep dive: entity mapping, ReGa analysis, validation steps (for advanced users)
- [Wiki: Commands](__WIKI_URL__/Commands)
- [Wiki: FAQ / Troubleshooting](__WIKI_URL__/FAQ-Troubleshooting-EN)
