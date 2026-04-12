# Getting Started with lily-agent

**The lightweight Swiss Army Knife for Home Assistant + AI.**

lily-agent gives Claude Code the knowledge about your system — so errors are prevented before they happen.

---

## Step 0 — First Start (one-time)

On first start (in **SSH Terminal**, not in Claude Terminal Pro):

```
lia setup
```

**What happens:**
- All integrations are detected (HmIP, Hue, Shelly, ESPHome, Z2M, EVCC, PV...)
- Each room is checked for installed hardware (light, presence, heating, shading, energy)
- LIA gives a prioritized plan: where to start, what to do next
- Starts automatically when no known system is found

Then open **Claude Terminal Pro**, type `lia` once — and from now on just write naturally:

> **Mobile users (Companion App):** Do **not** open Claude Terminal Pro via the sidebar — every page switch destroys the session. Instead: three-dot menu → "Open in new tab". No issue on desktop.

```
Show me my system
What's installed in the hallway?
What's missing in the bathroom?
```

---

## Three Paths — Pick Yours

### Path A: Build a New Automation or FSM

You want to automate lighting, heating control, shading — build something new.

```
1. Check room          →  "What's installed in the hallway? What's missing?"
2. Choose level        →  LIA asks (or you say it directly)
3. Build               →  "Build a motion light for the hallway"
```

**Automation levels — don't worry about FSM:**

| Level | What | How |
|-------|------|-----|
| L0 — simple | Timer, trigger → action | Claude builds directly, no scaffolding |
| L1/L2 — medium | Conditions, override, timer | "Build L2 motion light with override" |
| L3+ — full | State machine, recovery, dashboard | "Build a full FSM for the hallway" |

You don't need FSM knowledge. Just say: *"Motion light in the bathroom"* — LIA picks the right level and builds everything.

---

### Path B: Improve or Fix an Existing Automation

Something stopped working, or you want to check whether your automations are correct.

```
1. Analyze             →  "Why doesn't my kitchen light turn off?"
                          "Check all my automations"
                          "Review Kitchen_Light"
2. Check impact        →  "What breaks if I change the kitchen motion sensor?"
3. Fix                 →  "Fix the Kitchen_Light automation"
```

---

### Path C: Migrate CCU Programs to Home Assistant

You have a CCU3/CCU2 and want to move programs to HA. The CCU itself stays as the radio gateway for Homematic/HmIP — only the logic moves.

**Guided workflow (recommended):**
```
1. Start              →  "Migrate my CCU" or lia ccu migrate
2. Preflight          →  LIA checks connectivity, ports, firewall, CUxD
3. Scan               →  LIA reads all programs and classifies them
4. Plan               →  LIA shows what's migratable, you pick programs
5. Execute            →  LIA builds HA automations, deploys and verifies
6. Cleanup            →  LIA shows what can be deactivated on the CCU
```

The dashboard shows progress with checkboxes. You can pause anytime and resume later (`lia ccu migrate` → Resume).

**Manual (individual programs):**
```
1. Inventory           →  "Scan my CCU programs"
2. Progress            →  "Which CCU programs are still open?"
3. Port                →  "Port CCU program Hallway Light"
4. Test + wait         →  48h observation, then deactivate CCU program
```

Offline (without CCU access): Tell Claude you have a .sbk backup — e.g. *"Scan my CCU, use the backup backup.sbk"*.

---

## Heating Setup

Set up weekly schedule dashboard for HmIP heating groups:

```
lia heating card setup
```

LIA detects your heating groups automatically, builds the custom card and dashboard.

---

## Knowledge That Persists

LIA remembers insights about your system:

```
"Remember: PIR in bathroom has 240s dead-time, set grace timer to 300s"
"What do you know about the PIR?"
"Export your knowledge for my other system"
```

Insights survive sessions and can be synchronized between systems.

---

## What You Can Say — and What LIA Does With It

You write naturally. LIA uses the tools in the background:

| You say | LIA uses internally |
|---------|--------------------|
| "Show me what's installed in the bathroom" | `lia kennen --gaps Bathroom` |
| "What do I have — overview" | `lia kennen --system` |
| "Build me a motion light for the bathroom" | Claude builds directly or uses `lia fsm scaffold` |
| "Why doesn't my kitchen light turn off?" | `lia review` + `lia audit` |
| "Migrate my CCU" | `lia ccu migrate` |
| "Scan my CCU programs" | `lia ccu scan` |
| "What are my orphaned entities?" | `lia cleanup scan` |
| "Remember: PIR in bathroom has 240s dead-time" | `lia memory learn ...` |
| "Any updates?" | `lia update` |

**You don't need to know any commands.** Just write what you need.

---

## Clean Up the System

```
"Check my system for orphaned entities and broken automations."
```

LIA scans and shows what was found. Nothing is changed without your confirmation.

---

## Tips

- **Start small** — First room: hallway or bathroom, not living room with 5 scenes
- **L0 first** — Understand timers, then FSM. LIA guides you.
- **Before every new room:** *"What's missing in the hallway?"* — so LIA shows what's possible
- **Retain knowledge** — After every decision: *"Remember: ..."* so the knowledge persists
- **End session properly** — Type *"lia bye"* or *"tschuess"*, done. The add-on stops automatically after 15 minutes of inactivity. New session: just start Claude Terminal Pro and type `lia`.

---

## Transparency — What LIA Does on Your System

LIA logs every action to `/config/logs/lily-agent/lia-activity.jsonl`:

```json
{"ts":"2026-03-31T14:32:01Z","cmd":"audit","rc":0,"detail":{"p1":0,"p2":3}}
```

No user text, no entity values, no secrets — just which command, when, with what result. You can inspect this file anytime and optionally share it on GitLab to help improve LIA.

Session transcripts (what you typed, what Claude answered) are saved locally in `/config/logs/lily-agent/sessions/`. These contain personal data — review them before sharing.

---

## If Something Doesn't Work

See FAQ in the wiki or INSTALL_EN.md for troubleshooting.

---

*lily-agent — SmarthomeLily — GPL-3.0*
