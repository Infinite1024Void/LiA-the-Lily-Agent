# Getting Started — First Steps with LIA

## What is LIA?

lily-agent (LIA) is a Home Assistant add-on. It connects Claude (AI) with your smart home. You describe what you want in natural language — Claude and LIA make it happen.

**You don't type commands.** You write to Claude, for example:
- "What does my system look like?"
- "I want an automation for the hallway light"
- "Check if everything is healthy"
- "Migrate my CCU programs"

Claude uses LIA tools automatically in the background.

---

## After Installation

### 1. Learn About Your System

Claude runs `lia kennen` — analyzes all entities, integrations, areas and gives you an overview.

### 2. Health Check

Claude uses `lia health` — checks if everything is running, finds problems.

### 3. Build Something

Depending on what you want:

**Create an automation:**
> "Make me an automation: hallway light on with motion, off after 3 minutes"

Claude uses `lia fsm scaffold` and creates a matching automation.

**Set up heating dashboard:**
> "Set up my heating dashboard"

Claude uses `lia heating card setup` — scans heating groups, builds dashboard and cards.

**Migrate CCU programs:**
> "I want to migrate my CCU programs to HA"

Claude uses `lia ccu migrate start` — guides you step by step through the migration.

**Clean up system:**
> "Clean up — dead entities, unused helpers"

Claude uses `lia cleanup scan` and shows what can be cleaned up.

---

## Three Paths

| Path | For Whom | Start With |
|---|---|---|
| A — Analysis | Everyone | "What does my system look like?" |
| B — Automation | HA users | "Build me an automation for..." |
| C — CCU Migration | HomeMatic users | "Migrate my CCU programs" |

---

## Tips

- **Natural language:** Write however you want — any language, short or detailed
- **Step by step:** LIA asks when something is unclear
- **Safe:** LIA asks for permission before any write operation
- **Undo:** `lia cleanup trash` has a trash bin

---

## Further Reading

- [Commands](Commands) — Complete command reference
- [FAQ](FAQ-Troubleshooting-EN) — Common questions

---

*lily-agent · smarthomelily · GPL v3*
